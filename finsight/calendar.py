"""Business-day calendar (Python mirror of analytics.dim_date; used by the generator and tests).

Policy (documented in docs/policy_assumptions.md):
- Business days are Monday-Friday excluding the illustrative holiday list.
- Settlement is due T+N business days. A transaction whose business date is not a
  business day is treated as captured on the next business day before adding N.
"""
from __future__ import annotations

from datetime import date, timedelta


class BusinessCalendar:
    def __init__(self, holidays: set[date]):
        self.holidays = set(holidays)

    def is_business_day(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.holidays

    def next_or_same_business_day(self, d: date) -> date:
        while not self.is_business_day(d):
            d += timedelta(days=1)
        return d

    def add_business_days(self, d: date, n: int) -> date:
        d = self.next_or_same_business_day(d)
        while n > 0:
            d += timedelta(days=1)
            if self.is_business_day(d):
                n -= 1
        return d

    def expected_settlement_date(self, business_date: date, lag_bd: int) -> date:
        return self.add_business_days(business_date, lag_bd)
