from datetime import date

import pytest

from pipeline.models import Answers, Founder, Order


@pytest.fixture
def lena() -> Answers:
    """Lena from the demo story in INTENT.md: invented, so safe to use anywhere."""
    return Answers(
        city="Munich",
        legal_form="GmbH",
        first_registered=date(2025, 3, 1),
        founders=[
            Founder(share_percent=40, role="CEO", full_time=True),
            Founder(share_percent=30, role="CTO", full_time=True),
            Founder(share_percent=30, role="COO", full_time=True),
        ],
        product="Software that helps small companies keep employees who care for a parent",
        customers="Small companies",
        in_use="Works and is sold to four small companies",
        own_technology="None: built on existing AI",
        benefit="Carers keep their jobs",
        costs_12_months_eur=20_000,
        salaries_eur=0,
        cash_after_orders_eur=None,
        orders=[Order(description="Order for €20,000", date=date(2026, 12, 11), signed=False)],
        funding_approved=[],
    )
