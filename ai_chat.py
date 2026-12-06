"""Screen: Ask SpendSense (Member 3).

Interactive AI chatbot for SpendSense expense claims:
1. Interprets plain-English questions via LLM (Gemini primary, Groq fallback) into a
   strict JSON query plan (no arbitrary code generation or execution).
2. Validates the query plan against a strict whitelist of columns, operators, and metrics.
3. Executes numerical calculations strictly in Pandas on the shared dataset.
4. Produces answers grounded strictly in the computed Pandas values, alongside the
   underlying result table and validated query details.
"""
from __future__ import annotations

import json
import re
from typing import Any

import pandas as pd
import streamlit as st

from data_loader import format_inr, require_claims
from llm_client import (
    LLMConfigurationError,
    LLMRequestError,
    ask_llm_chat,
    is_llm_configured,
)

ALLOWED_INTENTS = {"query", "out_of_scope", "clarify"}
ALLOWED_METRICS = {"sum", "mean", "count", "min", "max", "list_claims"}
ALLOWED_FILTER_OPS = {"eq", "neq", "in", "contains", "gt", "gte", "lt", "lte"}
ALLOWED_FILTER_COLUMNS = {
    "claim_id",
    "employee_id",
    "employee_name",
    "department",
    "claim_date",
    "month",
    "category",
    "merchant",
    "description",
    "amount_inr",
    "payment_mode",
    "is_duplicate",
}
ALLOWED_GROUP_COLUMNS = {
    "department",
    "employee_name",
    "employee_id",
    "category",
    "month",
    "payment_mode",
    "merchant",
    "is_duplicate",
}
ALLOWED_SORT_BY = {"value", "count", "group", "amount_inr", "claim_date"}
ALLOWED_SORT_ORDER = {"asc", "desc"}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
_MAX_LIMIT = 100
_MAX_FILTERS = 10

_SAMPLE_QUESTIONS = [
    "What is the total spending by department?",
    "Who are the top 5 employees by total spend?",
    "How much was spent on Meals vs Hotel?",
    "Show monthly spending from September to November 2026",
]


class QueryValidationError(ValueError):
    """Raised when an LLM-produced query plan fails schema validation."""


def prepare_query_df(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize claims DataFrame for consistent Pandas querying."""
    work = df.copy()
    if work.empty:
        work["display_category"] = pd.Series(dtype="object")
        return work
    work["amount_inr"] = work["amount_inr"].astype(int)
    work["month"] = work["claim_date"].astype(str).str[:7]
    work["display_category"] = (
        work["category"].fillna("").astype(str).str.strip().replace("", "Uncategorised")
    )
    if "is_duplicate" not in work.columns:
        work["is_duplicate"] = False
    work["is_duplicate"] = work["is_duplicate"].astype(bool)
    return work


def _dataset_context_summary(df: pd.DataFrame) -> dict[str, Any]:
    """Build compact schema + canonical value context for the LLM interpreter."""
    work = prepare_query_df(df)
    employees = (
        work[["employee_id", "employee_name"]]
        .drop_duplicates()
        .sort_values("employee_name")
        .head(60)
        .to_dict(orient="records")
    )
    return {
        "total_claims": int(len(work)),
        "date_range": (
            f"{work['claim_date'].min()} to {work['claim_date'].max()}" if not work.empty else "empty"
        ),
        "departments": sorted(work["department"].dropna().unique().tolist()),
        "categories": sorted(work["display_category"].dropna().unique().tolist()),
        "months": sorted(work["month"].dropna().unique().tolist()),
        "payment_modes": sorted(work["payment_mode"].dropna().unique().tolist()),
        "employees": [f"{e['employee_name']} ({e['employee_id']})" for e in employees],
        "note": "Totals include all submitted claims (including duplicates) unless filtered.",
    }


def build_interpreter_messages(
    df: pd.DataFrame,
    history: list[dict[str, Any]],
    question: str,
) -> list[dict[str, str]]:
    """Build messages asking the LLM to interpret the user question as a JSON plan."""
    ctx = _dataset_context_summary(df)
    system_prompt = (
        "You are a query interpreter for SpendSense, an expense claim analyser.\n"
        "Convert the user's question into a single JSON instruction object.\n"
        "NEVER output Python code, SQL, or markdown prose outside the JSON object.\n\n"
        "Dataset context:\n"
        f"{json.dumps(ctx, ensure_ascii=False)}\n\n"
        "Allowed JSON schema:\n"
        "{\n"
        '  "intent": "query" | "out_of_scope" | "clarify",\n'
        '  "reason": "short message if intent is out_of_scope or clarify",\n'
        '  "metric": "sum" | "mean" | "count" | "min" | "max" | "list_claims",\n'
        '  "filters": [{"column": "<col>", "op": "<op>", "value": <val>}],\n'
        '  "group_by": ["<col>"],\n'
        '  "sort_by": "value" | "count" | "group" | "amount_inr" | "claim_date",\n'
        '  "sort_order": "desc" | "asc",\n'
        '  "limit": <int 1..100 or null>\n'
        "}\n\n"
        f"Allowed filter columns: {sorted(ALLOWED_FILTER_COLUMNS)}\n"
        f"Allowed filter ops: {sorted(ALLOWED_FILTER_OPS)}\n"
        f"Allowed group_by columns (0 to 2): {sorted(ALLOWED_GROUP_COLUMNS)}\n\n"
        "Rules:\n"
        "- Use exact canonical values from dataset context when possible.\n"
        "- For partial employee name or merchant/description match, use op 'contains'.\n"
        "- For month queries like 'October 2026' or 'Oct', map to 'YYYY-MM' (e.g. '2026-10').\n"
        "- For 'by month' trends, set group_by=['month'], sort_by='group', sort_order='asc'.\n"
        "- If the question is unrelated to the expense claims dataset, set intent='out_of_scope'.\n"
        "- If the question is genuinely ambiguous, set intent='clarify' with a short question.\n"
        "- Reply with ONLY valid JSON."
    )

    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    # Include up to last 6 conversation turns for follow-up context
    for turn in history[-6:]:
        role = turn.get("role")
        content = str(turn.get("content", "")).strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": question.strip()})
    return messages


def parse_json_plan(raw_reply: str) -> dict[str, Any]:
    """Extract and parse a JSON object from an LLM reply."""
    text = (raw_reply or "").strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise QueryValidationError("The AI reply did not contain a valid JSON instruction.")
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise QueryValidationError(f"Could not parse AI query plan JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise QueryValidationError("AI query plan must be a JSON object.")
    return parsed


def _normalize_category_token(val: Any) -> str:
    s = str(val or "").strip()
    if s.lower() in {"", "missing", "uncategorised", "uncategorized", "none", "empty"}:
        return "Uncategorised"
    return s


def _coerce_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low in {"true", "1", "yes"}:
            return True
        if low in {"false", "0", "no"}:
            return False
    raise QueryValidationError(f"Invalid boolean filter value: {val!r}")


def _coerce_number(val: Any) -> float:
    if isinstance(val, bool):
        raise QueryValidationError(f"Invalid numeric filter value: {val!r}")
    try:
        return float(val)
    except (TypeError, ValueError) as exc:
        raise QueryValidationError(f"Invalid numeric filter value: {val!r}") from exc


def validate_query_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize an LLM-generated query plan against strict whitelists."""
    if not isinstance(plan, dict):
        raise QueryValidationError("Query plan must be a dictionary.")

    intent = str(plan.get("intent", "query")).strip()
    if intent not in ALLOWED_INTENTS:
        raise QueryValidationError(f"Unsupported intent: {intent!r}")

    reason = str(plan.get("reason", "") or "").strip()
    if intent in ("out_of_scope", "clarify"):
        return {
            "intent": intent,
            "reason": reason or "Could you clarify what expense metric or filter you want to check?",
            "metric": "sum",
            "filters": [],
            "group_by": [],
            "sort_by": "value",
            "sort_order": "desc",
            "limit": None,
        }

    metric = str(plan.get("metric", "sum")).strip()
    if metric not in ALLOWED_METRICS:
        raise QueryValidationError(f"Unsupported metric: {metric!r}")

    raw_filters = plan.get("filters") or []
    if not isinstance(raw_filters, list):
        raise QueryValidationError("'filters' must be a list.")
    if len(raw_filters) > _MAX_FILTERS:
        raise QueryValidationError(f"Too many filters (max {_MAX_FILTERS}).")

    validated_filters: list[dict[str, Any]] = []
    for item in raw_filters:
        if not isinstance(item, dict):
            raise QueryValidationError("Each filter must be an object.")
        col = str(item.get("column", "")).strip()
        op = str(item.get("op", "eq")).strip()
        val = item.get("value")

        if col not in ALLOWED_FILTER_COLUMNS:
            raise QueryValidationError(f"Unsupported filter column: {col!r}")
        if op not in ALLOWED_FILTER_OPS:
            raise QueryValidationError(f"Unsupported filter operator: {op!r}")

        if col == "amount_inr":
            if op == "contains":
                raise QueryValidationError("Operator 'contains' is not valid for amount_inr.")
            if op == "in":
                if not isinstance(val, list) or not val:
                    raise QueryValidationError("Operator 'in' requires a non-empty list.")
                val = [_coerce_number(v) for v in val]
            else:
                val = _coerce_number(val)
        elif col == "is_duplicate":
            if op not in {"eq", "neq"}:
                raise QueryValidationError("Only 'eq'/'neq' is valid for is_duplicate.")
            val = _coerce_bool(val)
        elif col == "claim_date":
            if op == "in":
                if not isinstance(val, list) or not val:
                    raise QueryValidationError("Operator 'in' requires a non-empty list.")
                for v in val:
                    if not _DATE_RE.match(str(v).strip()):
                        raise QueryValidationError(f"Invalid claim_date filter: {v!r}")
                val = [str(v).strip() for v in val]
            elif op == "contains":
                val = str(val or "").strip()
                if not val:
                    raise QueryValidationError("Empty 'contains' value.")
            else:
                s = str(val or "").strip()
                if not _DATE_RE.match(s):
                    raise QueryValidationError(f"Invalid claim_date filter: {val!r}")
                val = s
        elif col == "month":
            if op == "in":
                if not isinstance(val, list) or not val:
                    raise QueryValidationError("Operator 'in' requires a non-empty list.")
                for v in val:
                    if not _MONTH_RE.match(str(v).strip()):
                        raise QueryValidationError(f"Invalid month filter: {v!r}")
                val = [str(v).strip() for v in val]
            elif op == "contains":
                val = str(val or "").strip()
                if not val:
                    raise QueryValidationError("Empty 'contains' value.")
            else:
                s = str(val or "").strip()
                if not _MONTH_RE.match(s):
                    raise QueryValidationError(f"Invalid month filter (expected YYYY-MM): {val!r}")
                val = s
        else:
            if op in {"gt", "gte", "lt", "lte"}:
                raise QueryValidationError(f"Operator {op!r} is only valid for numeric/date columns.")
            if op == "in":
                if not isinstance(val, list) or not val:
                    raise QueryValidationError("Operator 'in' requires a non-empty list.")
                val = [
                    _normalize_category_token(v) if col == "category" else str(v).strip()
                    for v in val
                ]
            elif op == "contains":
                s = str(val or "").strip()
                if not s:
                    raise QueryValidationError("Empty 'contains' filter value.")
                val = s
            else:
                val = _normalize_category_token(val) if col == "category" else str(val or "").strip()

        validated_filters.append({"column": col, "op": op, "value": val})

    raw_group = plan.get("group_by") or []
    if not isinstance(raw_group, list):
        raise QueryValidationError("'group_by' must be a list.")
    if len(raw_group) > 2:
        raise QueryValidationError("At most 2 group_by columns are allowed.")
    group_by: list[str] = []
    for col in raw_group:
        c = str(col).strip()
        if c not in ALLOWED_GROUP_COLUMNS:
            raise QueryValidationError(f"Unsupported group_by column: {c!r}")
        if c not in group_by:
            group_by.append(c)

    sort_by = str(plan.get("sort_by", "value") or "value").strip()
    if sort_by not in ALLOWED_SORT_BY:
        sort_by = "value"

    sort_order = str(plan.get("sort_order", "desc") or "desc").strip().lower()
    if sort_order not in ALLOWED_SORT_ORDER:
        sort_order = "desc"

    raw_limit = plan.get("limit")
    limit: int | None
    if raw_limit is None or raw_limit == "":
        limit = 20 if metric == "list_claims" else None
    else:
        if isinstance(raw_limit, bool):
            raise QueryValidationError("Invalid limit value.")
        try:
            limit_int = int(raw_limit)
        except (TypeError, ValueError) as exc:
            raise QueryValidationError(f"Invalid limit value: {raw_limit!r}") from exc
        if limit_int <= 0:
            raise QueryValidationError("Limit must be positive.")
        limit = min(limit_int, _MAX_LIMIT)

    return {
        "intent": "query",
        "reason": "",
        "metric": metric,
        "filters": validated_filters,
        "group_by": group_by,
        "sort_by": sort_by,
        "sort_order": sort_order,
        "limit": limit,
    }


def _apply_filters(df: pd.DataFrame, filters: list[dict[str, Any]]) -> pd.DataFrame:
    if df.empty or not filters:
        return df
    mask = pd.Series(True, index=df.index)
    for f in filters:
        col = "display_category" if f["column"] == "category" else f["column"]
        op = f["op"]
        val = f["value"]
        series = df[col]

        if col == "amount_inr":
            if op == "eq":
                mask &= series == val
            elif op == "neq":
                mask &= series != val
            elif op == "in":
                mask &= series.isin(val)
            elif op == "gt":
                mask &= series > val
            elif op == "gte":
                mask &= series >= val
            elif op == "lt":
                mask &= series < val
            elif op == "lte":
                mask &= series <= val
        elif col == "is_duplicate":
            mask &= (series == val) if op == "eq" else (series != val)
        else:
            s_str = series.astype(str)
            s_low = s_str.str.lower()
            if op == "eq":
                mask &= s_low == str(val).lower()
            elif op == "neq":
                mask &= s_low != str(val).lower()
            elif op == "in":
                targets = {str(v).lower() for v in val}
                mask &= s_low.isin(targets)
            elif op == "contains":
                mask &= s_low.str.contains(str(val).lower(), regex=False, na=False)
            elif op == "gt":
                mask &= s_str > str(val)
            elif op == "gte":
                mask &= s_str >= str(val)
            elif op == "lt":
                mask &= s_str < str(val)
            elif op == "lte":
                mask &= s_str <= str(val)

    return df.loc[mask].copy()


def execute_query_plan(df: pd.DataFrame, validated_plan: dict[str, Any]) -> dict[str, Any]:
    """Execute a validated query plan using Pandas and return exact structured results."""
    work = prepare_query_df(df)
    if validated_plan["intent"] != "query":
        return {
            "intent": validated_plan["intent"],
            "reason": validated_plan["reason"],
            "matched_claims": 0,
            "total_amount_inr": 0,
            "table": pd.DataFrame(),
            "summary": {},
        }

    filtered = _apply_filters(work, validated_plan["filters"])
    matched_claims = int(len(filtered))

    if matched_claims == 0:
        return {
            "intent": "query",
            "metric": validated_plan["metric"],
            "matched_claims": 0,
            "total_amount_inr": 0,
            "table": pd.DataFrame(),
            "summary": {
                "matched_claims": 0,
                "total_amount_inr": 0,
                "total_amount_formatted": format_inr(0),
            },
        }

    metric = validated_plan["metric"]
    group_by = validated_plan["group_by"]
    sort_by = validated_plan["sort_by"]
    ascending = validated_plan["sort_order"] == "asc"
    limit = validated_plan["limit"]

    overall_total = int(filtered["amount_inr"].sum())
    overall_avg = round(float(filtered["amount_inr"].mean()), 2)
    overall_min = int(filtered["amount_inr"].min())
    overall_max = int(filtered["amount_inr"].max())
    unique_employees = int(filtered["employee_id"].nunique())

    if metric == "list_claims":
        sort_col = "claim_date" if sort_by == "claim_date" else "amount_inr"
        ordered = filtered.sort_values([sort_col, "claim_id"], ascending=[ascending, True])
        if limit is not None:
            ordered = ordered.head(limit)
        cols = [
            "claim_id", "employee_name", "department", "claim_date",
            "display_category", "merchant", "description", "amount_inr", "payment_mode",
        ]
        table = ordered[cols].rename(columns={"display_category": "category"}).reset_index(drop=True)
        return {
            "intent": "query",
            "metric": metric,
            "matched_claims": matched_claims,
            "total_amount_inr": overall_total,
            "table": table,
            "summary": {
                "matched_claims": matched_claims,
                "returned_rows": int(len(table)),
                "total_amount_inr": overall_total,
                "total_amount_formatted": format_inr(overall_total),
                "avg_amount_formatted": format_inr(overall_avg),
                "unique_employees": unique_employees,
            },
        }

    if not group_by:
        summary: dict[str, Any] = {
            "matched_claims": matched_claims,
            "unique_employees": unique_employees,
            "total_amount_inr": overall_total,
            "total_amount_formatted": format_inr(overall_total),
            "avg_amount_inr": overall_avg,
            "avg_amount_formatted": format_inr(overall_avg),
            "min_amount_inr": overall_min,
            "min_amount_formatted": format_inr(overall_min),
            "max_amount_inr": overall_max,
            "max_amount_formatted": format_inr(overall_max),
        }
        if metric == "max":
            top_row = filtered.sort_values(["amount_inr", "claim_id"], ascending=[False, True]).iloc[0]
            summary["extreme_claim"] = {
                "claim_id": top_row["claim_id"],
                "employee_name": top_row["employee_name"],
                "department": top_row["department"],
                "category": top_row["display_category"],
                "merchant": top_row["merchant"],
                "claim_date": top_row["claim_date"],
                "amount_inr": int(top_row["amount_inr"]),
                "amount_formatted": format_inr(top_row["amount_inr"]),
            }
        elif metric == "min":
            bot_row = filtered.sort_values(["amount_inr", "claim_id"], ascending=[True, True]).iloc[0]
            summary["extreme_claim"] = {
                "claim_id": bot_row["claim_id"],
                "employee_name": bot_row["employee_name"],
                "department": bot_row["department"],
                "category": bot_row["display_category"],
                "merchant": bot_row["merchant"],
                "claim_date": bot_row["claim_date"],
                "amount_inr": int(bot_row["amount_inr"]),
                "amount_formatted": format_inr(bot_row["amount_inr"]),
            }

        summary_table = pd.DataFrame([{
            "claims": matched_claims,
            "employees": unique_employees,
            "total_amount_inr": overall_total,
            "avg_amount_inr": round(overall_avg),
            "min_amount_inr": overall_min,
            "max_amount_inr": overall_max,
        }])
        return {
            "intent": "query",
            "metric": metric,
            "matched_claims": matched_claims,
            "total_amount_inr": overall_total,
            "table": summary_table,
            "summary": summary,
        }

    # Grouped aggregation
    actual_group_cols = ["display_category" if c == "category" else c for c in group_by]
    grouped = (
        filtered.groupby(actual_group_cols, dropna=False)["amount_inr"]
        .agg(
            claim_count="count",
            total_amount_inr="sum",
            avg_amount_inr="mean",
            min_amount_inr="min",
            max_amount_inr="max",
        )
        .reset_index()
    )
    if "display_category" in grouped.columns:
        grouped = grouped.rename(columns={"display_category": "category"})

    grouped["total_amount_inr"] = grouped["total_amount_inr"].astype(int)
    grouped["avg_amount_inr"] = grouped["avg_amount_inr"].round().astype(int)
    grouped["min_amount_inr"] = grouped["min_amount_inr"].astype(int)
    grouped["max_amount_inr"] = grouped["max_amount_inr"].astype(int)

    metric_col_map = {
        "sum": "total_amount_inr",
        "mean": "avg_amount_inr",
        "count": "claim_count",
        "min": "min_amount_inr",
        "max": "max_amount_inr",
    }
    if sort_by == "group":
        sort_cols = group_by
        sort_dirs = [ascending] * len(group_by)
    elif sort_by == "count":
        sort_cols = ["claim_count", *group_by]
        sort_dirs = [ascending, *([True] * len(group_by))]
    else:
        primary_col = metric_col_map.get(metric, "total_amount_inr")
        sort_cols = [primary_col, *group_by]
        sort_dirs = [ascending, *([True] * len(group_by))]

    grouped = grouped.sort_values(sort_cols, ascending=sort_dirs).reset_index(drop=True)
    if limit is not None:
        grouped = grouped.head(limit).reset_index(drop=True)

    return {
        "intent": "query",
        "metric": metric,
        "matched_claims": matched_claims,
        "total_amount_inr": overall_total,
        "table": grouped,
        "summary": {
            "matched_claims": matched_claims,
            "group_count": int(len(grouped)),
            "total_amount_inr": overall_total,
            "total_amount_formatted": format_inr(overall_total),
            "avg_amount_formatted": format_inr(overall_avg),
            "unique_employees": unique_employees,
        },
    }


def format_deterministic_answer(result: dict[str, Any], plan: dict[str, Any]) -> str:
    """Create a strictly dataset-grounded answer directly from Pandas output."""
    if result["intent"] in ("out_of_scope", "clarify"):
        return result["reason"]

    if result["matched_claims"] == 0:
        return "No matching claims were found in the dataset for those criteria."

    summary = result["summary"]
    table: pd.DataFrame = result["table"]
    metric = plan["metric"]
    group_by = plan["group_by"]

    if metric == "list_claims":
        return (
            f"Found **{summary['matched_claims']}** matching claims totaling "
            f"**{summary['total_amount_formatted']}** "
            f"(showing {summary['returned_rows']} row(s) below)."
        )

    if not group_by:
        if metric in ("max", "min") and "extreme_claim" in summary:
            ex = summary["extreme_claim"]
            label = "Highest" if metric == "max" else "Lowest"
            return (
                f"{label} matching claim is **{ex['claim_id']}** ({ex['employee_name']}, "
                f"{ex['department']}, {ex['category']} at {ex['merchant']} on {ex['claim_date']}) "
                f"for **{ex['amount_formatted']}**. Across {summary['matched_claims']} matching "
                f"claim(s), total spend is **{summary['total_amount_formatted']}**."
            )
        return (
            f"Across **{summary['matched_claims']}** matching claim(s) "
            f"({summary['unique_employees']} employee(s)), total spend is "
            f"**{summary['total_amount_formatted']}** "
            f"(average **{summary['avg_amount_formatted']}**, "
            f"range {summary['min_amount_formatted']} to {summary['max_amount_formatted']})."
        )

    lines = [
        f"Across **{summary['matched_claims']}** matching claim(s) totaling "
        f"**{summary['total_amount_formatted']}**:"
    ]
    for row in table.head(10).to_dict(orient="records"):
        label = " · ".join(str(row[c]) for c in group_by)
        lines.append(
            f"- **{label}**: {format_inr(row['total_amount_inr'])} "
            f"({row['claim_count']} claim(s), avg {format_inr(row['avg_amount_inr'])})"
        )
    if len(table) > 10:
        lines.append(f"- …and {len(table) - 10} more group(s) shown in the table below.")
    return "\n".join(lines)


def _compose_grounded_answer(
    question: str,
    plan: dict[str, Any],
    result: dict[str, Any],
) -> tuple[str, dict | None]:
    """Use the LLM to phrase Pandas results concisely, falling back to deterministic text."""
    if result["intent"] in ("out_of_scope", "clarify") or result["matched_claims"] == 0:
        return format_deterministic_answer(result, plan), None

    table: pd.DataFrame = result["table"]
    preview_records = []
    for row in table.head(20).to_dict(orient="records"):
        formatted_row = dict(row)
        for col in ("amount_inr", "total_amount_inr", "avg_amount_inr", "min_amount_inr", "max_amount_inr"):
            if col in formatted_row and formatted_row[col] is not None:
                formatted_row[col.replace("_inr", "_formatted")] = format_inr(formatted_row[col])
        preview_records.append(formatted_row)

    payload = {
        "question": question,
        "summary": result["summary"],
        "rows_shown": preview_records,
        "total_rows_in_table": int(len(table)),
    }
    messages = [
        {
            "role": "system",
            "content": (
                "You are SpendSense AI, a Finance assistant. Write a concise, clear answer "
                "using ONLY the exact values inside CALCULATION_RESULT. "
                "Do NOT invent, extrapolate, or alter any number, name, or date. "
                "Use the provided INR formatted strings (₹...) verbatim."
            ),
        },
        {
            "role": "user",
            "content": f"CALCULATION_RESULT:\n{json.dumps(payload, ensure_ascii=False)}",
        },
    ]
    try:
        answer, meta = ask_llm_chat(messages, temperature=0)
        return answer, meta
    except Exception:
        return format_deterministic_answer(result, plan), None


def answer_question(
    df: pd.DataFrame,
    question: str,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """End-to-end Ask SpendSense pipeline: interpret -> validate -> compute -> answer."""
    history = history or []
    messages = build_interpreter_messages(df, history, question)
    raw_plan, meta = ask_llm_chat(messages, temperature=0)
    parsed = parse_json_plan(raw_plan)
    validated = validate_query_plan(parsed)
    result = execute_query_plan(df, validated)
    answer_text, answer_meta = _compose_grounded_answer(question, validated, result)

    used_fallback = bool(meta.get("used_fallback")) or bool(
        answer_meta and answer_meta.get("used_fallback")
    )
    provider_label = (answer_meta or meta).get("provider", meta.get("provider", ""))
    return {
        "answer": answer_text,
        "plan": validated,
        "result": result,
        "provider": provider_label,
        "used_fallback": used_fallback,
    }


def _render_result_table(table: pd.DataFrame) -> None:
    if table.empty:
        return
    col_cfg = {}
    for col in ("amount_inr", "total_amount_inr", "avg_amount_inr", "min_amount_inr", "max_amount_inr"):
        if col in table.columns:
            label = {
                "amount_inr": "Amount (₹)",
                "total_amount_inr": "Total (₹)",
                "avg_amount_inr": "Average (₹)",
                "min_amount_inr": "Min (₹)",
                "max_amount_inr": "Max (₹)",
            }[col]
            col_cfg[col] = st.column_config.NumberColumn(label, format="%d")
    if "claim_count" in table.columns:
        col_cfg["claim_count"] = st.column_config.NumberColumn("Claims", format="%d")
    st.dataframe(table, hide_index=True, width="stretch", column_config=col_cfg)


def render_page() -> None:
    st.title("Ask SpendSense")
    st.markdown(
        "Ask plain-English questions about department, employee, category, or monthly spending. "
        "Questions are translated into validated calculation instructions and computed directly "
        "in Pandas from the loaded claims."
    )

    df = require_claims()
    st.caption(
        f"Loaded {len(df)} claims ({format_inr(df['amount_inr'].sum())} total, including duplicates, "
        "matching Overview & Spend Dashboard)."
    )

    if not is_llm_configured():
        st.warning(
            "No LLM API key is configured. Add `LLM_API_KEY` (and optional `GROQ_API_KEY` fallback) "
            "to `.env` to enable Ask SpendSense."
        )

    if "spendsense_chat_history" not in st.session_state:
        st.session_state["spendsense_chat_history"] = []
    history: list[dict[str, Any]] = st.session_state["spendsense_chat_history"]

    top_left, top_right = st.columns([4, 1])
    with top_left:
        st.caption("Try a sample question:")
    with top_right:
        if st.button("Clear chat", disabled=not history, width="stretch"):
            st.session_state["spendsense_chat_history"] = []
            st.rerun()

    sample_cols = st.columns(len(_SAMPLE_QUESTIONS))
    queued_prompt: str | None = None
    for idx, sample in enumerate(_SAMPLE_QUESTIONS):
        with sample_cols[idx]:
            if st.button(sample, key=f"sample_q_{idx}", width="stretch"):
                queued_prompt = sample

    for msg in history:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("table") is not None and not msg["table"].empty:
                _render_result_table(msg["table"])
            if msg.get("plan"):
                with st.expander("Validated query details"):
                    st.json(msg["plan"])
            if msg.get("provider"):
                fb_note = " (fallback)" if msg.get("used_fallback") else ""
                st.caption(f"Model: {msg['provider']}{fb_note}")

    user_input = st.chat_input("Ask a question about expenses (e.g., Engineering spend in Oct 2026)")
    prompt = queued_prompt or user_input
    if not prompt:
        return

    with st.chat_message("user"):
        st.markdown(prompt)

    prior_history = list(history)
    history.append({"role": "user", "content": prompt})

    with st.chat_message("assistant"):
        with st.spinner("Interpreting question and calculating from dataset..."):
            try:
                response = answer_question(df, prompt, history=prior_history)
                st.markdown(response["answer"])
                table = response["result"]["table"]
                if table is not None and not table.empty and response["result"]["intent"] == "query":
                    _render_result_table(table)
                with st.expander("Validated query details"):
                    st.json(response["plan"])
                fb_note = " (fallback)" if response["used_fallback"] else ""
                st.caption(f"Model: {response['provider']}{fb_note}")

                history.append({
                    "role": "assistant",
                    "content": response["answer"],
                    "table": table if response["result"]["intent"] == "query" else None,
                    "plan": response["plan"],
                    "provider": response["provider"],
                    "used_fallback": response["used_fallback"],
                })
            except LLMConfigurationError as exc:
                err_msg = f"LLM is not configured: {exc}"
                st.error(err_msg)
                history.append({"role": "assistant", "content": err_msg})
            except LLMRequestError as exc:
                err_msg = (
                    "Could not reach the AI service right now. Check your API key/quota in `.env` "
                    f"and try again. Details: {exc}"
                )
                st.error(err_msg)
                history.append({"role": "assistant", "content": err_msg})
            except QueryValidationError as exc:
                err_msg = (
                    f"Could not safely interpret that question into a validated calculation ({exc}). "
                    "Please rephrase with department, employee, category, or month."
                )
                st.warning(err_msg)
                history.append({"role": "assistant", "content": err_msg})
            except Exception as exc:
                err_msg = f"Unexpected error while answering your question: {exc}"
                st.error(err_msg)
                history.append({"role": "assistant", "content": err_msg})


# Render only when Streamlit runs this file as a page, not when another page imports it
# (claims_explorer.py imports build_flags_by_claim from policy_review.py).
if __name__ == "__main__":
    render_page()

