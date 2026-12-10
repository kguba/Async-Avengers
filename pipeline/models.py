"""Shared shapes: extract.py writes Programme and Rule, the form fills Answers, knockout.py
returns Verdict. Change them only in their own pull request."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, model_validator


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
    # From the hand-made rule table; extracted rules have none of these until a person adds them.
    fails_if: str | None = None  # plain words
    # hard_stop: Skip. unclear: Ask first, never Skip. fixable: Fix first.
    # partial: Apply, but expect less. warn: shown only, never changes the verdict.
    level: Literal["hard_stop", "unclear", "fixable", "partial", "warn"] | None = None
    reach: Literal["programme", "project"] | None = None  # what a failed rule stops
    action: str | None = None  # what the founder should do
    source: str | None = None  # e.g. "KfW leaflet", "Start?Zuschuss! FAQ 11"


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
    # Anything else the founder wants considered, in their own words: what they plan, past
    # funding details, team, numbers. The agents read it as the founder's statement, never as a rule.
    context: str = ""


class Check(BaseModel):
    rule: Rule
    outcome: Literal["passes", "fails", "unknown"]  # unknown: the answer is missing
    reason: str  # plain words, written by Claude after the table decided


class Verdict(BaseModel):
    programme_id: str
    # Worst first: when rules disagree, the earliest verdict here wins.
    verdict: Literal["skip", "ask_first", "fix_first", "apply_reduced", "apply"]
    deciding_rules: list[Rule] = []
    checks: list[Check] = []
    fix: str | None = None
    amount: str | None = None

    @model_validator(mode="after")
    def only_apply_without_a_rule(self) -> "Verdict":
        # A "no" or a "not yet" the rule table cannot point to is one Claude made up.
        if self.verdict != "apply" and not self.deciding_rules:
            raise ValueError(f"{self.verdict} needs at least one deciding rule")
        return self
