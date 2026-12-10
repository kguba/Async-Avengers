"""Shared shapes: extract.py writes Programme and Rule, the form fills Answers, knockout.py
returns Verdict. Change them only in their own pull request."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class Programme(BaseModel):
    id: str  # slug, also the file name in data/rules/
    name: str
    kind: Literal["grant", "loan"]
    source_url: HttpUrl
    open_until: date | None  # None: no deadline
    amount: str  # as the source states it, e.g. "50% of costs, up to €25,000"


class Rule(BaseModel):
    id: str
    programme_id: str
    requirement: str  # plain language
    quote: str  # word for word from the source, in its language
    place: str  # page or section
    question: int = Field(ge=1, le=6)  # which of the six questions decides it


class Founder(BaseModel):
    share_percent: float = Field(ge=0, le=100)
    role: str
    full_time: bool


class Order(BaseModel):
    description: str
    date: date
    signed: bool


class Answers(BaseModel):
    """The six questions from INTENT.md. None means not answered yet: ask, never guess."""

    # 1. Place and legal form
    city: str
    legal_form: Literal["GmbH", "UG", "gGmbH", "GbR", "not founded"]
    # 2. First registration, including as a GbR
    first_registered: date | None
    # 3. Owners and full-time
    founders: list[Founder]
    # 4. Product and technology
    product: str
    customers: str
    in_use: str  # whether it works and who uses it
    own_technology: str
    benefit: str  # for people or the environment
    # 5. Costs and cash over the next 12 months
    costs_12_months_eur: int
    salaries_eur: int  # part of costs_12_months_eur
    cash_after_orders_eur: int | None
    # 6. Signed and funded
    orders: list[Order]
    funding_approved: list[str]


class Verdict(BaseModel):
    programme_id: str
    verdict: Literal["apply", "fix_first", "skip"]
    # Every verdict must quote at least one rule.
    deciding_rules: list[Rule] = Field(min_length=1)
    fix: str | None = None
    amount: str | None = None
