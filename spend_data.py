from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from csv import DictReader
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from data_loader import DATA_DIR, format_inr, require_claims


@dataclass(frozen=True)
class ClaimFlag:
    title: str
    reason: str
    related_claim_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class PolicyRule:
    category: str
    rule: str
    limit_inr: int | None

    @property
    def description(self) -> str:
        if self.limit_inr is None:
            return self.rule
        return f"{self.rule} · {format_inr(self.limit_inr)}"


@dataclass(frozen=True)
class Claim:
    claim_id: str
    employee_id: str
    employee_name: str
    department: str
    claim_date: date
    category: str | None
    merchant: str
    description: str
    amount_inr: int
    payment_mode: str
    flags: tuple[ClaimFlag, ...] | None = None
    duplicate_of: str = ""

    @property
    def month(self) -> str:
        return self.claim_date.strftime("%Y-%m")

    @property
    def display_category(self) -> str:
        return (self.category or "").strip() or "Uncategorised"


@dataclass(frozen=True)
class ClaimFilters:
    department: str | None = None
    month: str | None = None


def load_screen_data(
    *, flags_by_claim: Mapping[str, Sequence[ClaimFlag]] | None = None,
) -> tuple[list[Claim], list[PolicyRule]]:
    """Read the shared claims and attach evaluated policy results by claim ID when supplied."""
    supplied_flags = flags_by_claim if flags_by_claim is not None else {}
    claims = [
        Claim(
            claim_id=row.claim_id, employee_id=row.employee_id, employee_name=row.employee_name,
            department=row.department, claim_date=date.fromisoformat(row.claim_date), category=row.category,
            merchant=row.merchant, description=row.description, amount_inr=row.amount_inr,
            payment_mode=row.payment_mode, duplicate_of=row.duplicate_of,
            flags=tuple(supplied_flags[row.claim_id]) if row.claim_id in supplied_flags else None,
        )
        for row in require_claims().itertuples(index=False)
    ]

    with (Path(DATA_DIR) / "expense_policy.csv").open(encoding="utf-8-sig", newline="") as csv:
        policy = [
            PolicyRule(row["category"], row["rule"], int(row["limit_inr"]) if row["limit_inr"] else None)
            for row in DictReader(csv)
        ]
    return claims, policy


def filter_claims(claims: Iterable[Claim], filters: ClaimFilters) -> list[Claim]:
    return [
        claim for claim in claims
        if (filters.department is None or claim.department == filters.department)
        and (filters.month is None or claim.month == filters.month)
    ]


def sum_by(claims: Iterable[Claim], group: Callable[[Claim], str]) -> Counter[str]:
    totals: Counter[str] = Counter()
    for claim in claims:
        totals[group(claim)] += claim.amount_inr
    return totals


def finance_review_limit(policy: Iterable[PolicyRule]) -> int | None:
    return next(
        (rule.limit_inr for rule in policy
         if rule.category == "Any" and rule.limit_inr is not None and "finance review" in rule.rule.lower()),
        None,
    )


def month_label(month: str) -> str:
    return date.fromisoformat(f"{month}-01").strftime("%b %Y")
