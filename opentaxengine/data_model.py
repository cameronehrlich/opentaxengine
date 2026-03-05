"""
Canonical data model for tax return inputs.

This is the universal schema that all importers produce and all forms consume.
It's designed to be:
  - Entity-type agnostic (works for S-Corp, Partnership, C-Corp, Individual)
  - Accounting-software agnostic (Xero, QBO, CSV all map to this)
  - Year agnostic (same structure, different values)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


@dataclass
class Address:
    street: str = ""
    city: str = ""
    state: str = ""
    zip_code: str = ""
    country: str = "US"


@dataclass
class Person:
    name: str = ""
    ssn: str = ""  # stored encrypted at rest
    title: str = ""
    ownership_pct: Decimal = Decimal("0")
    address: Address | None = None


@dataclass
class LineItem:
    description: str = ""
    amount: Decimal = Decimal("0")
    account_code: str = ""  # source accounting system code
    category: str = ""


@dataclass
class AssetEntry:
    description: str = ""
    date_placed: str = ""  # YYYY-MM-DD
    cost: Decimal = Decimal("0")
    method: str = ""  # "200DB", "SL", etc.
    life: int = 0
    prior_depreciation: Decimal = Decimal("0")
    current_depreciation: Decimal = Decimal("0")


@dataclass
class BalanceSheetLine:
    """Beginning and end of year values."""
    boy: Decimal = Decimal("0")
    eoy: Decimal = Decimal("0")


@dataclass
class TaxEntity:
    """
    The universal input for any tax return.
    Not every field applies to every entity type — that's fine.
    The form definitions pull what they need.
    """
    # Identity
    name: str = ""
    entity_type: str = ""  # "s_corp", "partnership", "c_corp", "individual", "sole_prop"
    ein: str = ""
    ssn: str = ""  # for individuals
    address: Address = field(default_factory=Address)
    phone: str = ""
    state_of_incorporation: str = ""
    date_incorporated: str = ""
    s_election_date: str = ""
    business_activity_code: str = ""
    fiscal_year_start: str = ""
    fiscal_year_end: str = ""

    # Filing status (individuals)
    filing_status: str = ""  # "single", "mfj", "mfs", "hoh", "qw"

    # People
    officers: list[Person] = field(default_factory=list)
    shareholders: list[Person] = field(default_factory=list)
    partners: list[Person] = field(default_factory=list)
    dependents: list[Person] = field(default_factory=list)

    # Income
    revenue: list[LineItem] = field(default_factory=list)
    other_income: list[LineItem] = field(default_factory=list)

    # Individual income sources
    w2_income: list[dict] = field(default_factory=list)
    interest_income: list[LineItem] = field(default_factory=list)
    dividend_income: list[LineItem] = field(default_factory=list)
    capital_gains: list[LineItem] = field(default_factory=list)
    rental_income: list[LineItem] = field(default_factory=list)
    k1_income: list[dict] = field(default_factory=list)  # from pass-throughs

    # Cost of goods sold
    cogs: list[LineItem] = field(default_factory=list)

    # Expenses (business)
    compensation_of_officers: Decimal = Decimal("0")
    salaries_and_wages: Decimal = Decimal("0")
    repairs_and_maintenance: Decimal = Decimal("0")
    bad_debts: Decimal = Decimal("0")
    rents: Decimal = Decimal("0")
    taxes_and_licenses: list[LineItem] = field(default_factory=list)
    interest_expense: Decimal = Decimal("0")
    depreciation: Decimal = Decimal("0")
    advertising: Decimal = Decimal("0")
    pension_plans: Decimal = Decimal("0")
    employee_benefits: Decimal = Decimal("0")
    other_deductions: list[LineItem] = field(default_factory=list)

    # Individual deductions
    mortgage_interest: Decimal = Decimal("0")
    state_local_taxes_paid: Decimal = Decimal("0")
    charitable_contributions: list[LineItem] = field(default_factory=list)
    medical_expenses: Decimal = Decimal("0")
    student_loan_interest: Decimal = Decimal("0")
    educator_expenses: Decimal = Decimal("0")
    ira_contributions: Decimal = Decimal("0")
    hsa_contributions: Decimal = Decimal("0")

    # Individual credits
    child_tax_credit_dependents: int = 0
    education_credits: Decimal = Decimal("0")
    estimated_tax_payments: list[LineItem] = field(default_factory=list)
    withholding: Decimal = Decimal("0")

    # Assets
    depreciable_assets: list[AssetEntry] = field(default_factory=list)

    # Balance sheet
    balance_sheet: dict[str, BalanceSheetLine] = field(default_factory=dict)

    # Prior year
    prior_year_overpayment: Decimal = Decimal("0")
    prior_year_tax: Decimal = Decimal("0")

    # Raw extra data — for anything that doesn't fit above
    extra: dict[str, Any] = field(default_factory=dict)

    def total_revenue(self) -> Decimal:
        return sum((item.amount for item in self.revenue), Decimal("0"))

    def total_cogs(self) -> Decimal:
        return sum((item.amount for item in self.cogs), Decimal("0"))

    def total_taxes_and_licenses(self) -> Decimal:
        return sum((item.amount for item in self.taxes_and_licenses), Decimal("0"))

    def total_other_deductions(self) -> Decimal:
        return sum((item.amount for item in self.other_deductions), Decimal("0"))

    def total_charitable(self) -> Decimal:
        return sum((item.amount for item in self.charitable_contributions), Decimal("0"))

    def to_flat_inputs(self, form_id: str = "") -> dict[str, Decimal]:
        """
        Flatten the entity data into the key-value pairs the engine expects.
        The form definition's `maps_to` fields reference these keys.
        """
        flat = {}

        # Revenue
        flat["revenue.gross_receipts"] = self.total_revenue()
        flat["revenue.returns_and_allowances"] = Decimal("0")  # TODO

        # COGS
        flat["cogs.total"] = self.total_cogs()

        # Business expenses
        flat["expenses.compensation_of_officers"] = self.compensation_of_officers
        flat["expenses.salaries_and_wages"] = self.salaries_and_wages
        flat["expenses.repairs"] = self.repairs_and_maintenance
        flat["expenses.bad_debts"] = self.bad_debts
        flat["expenses.rents"] = self.rents
        flat["expenses.taxes_and_licenses"] = self.total_taxes_and_licenses()
        flat["expenses.interest"] = self.interest_expense
        flat["expenses.depreciation"] = self.depreciation
        flat["expenses.advertising"] = self.advertising
        flat["expenses.pension"] = self.pension_plans
        flat["expenses.employee_benefits"] = self.employee_benefits
        flat["expenses.other_deductions"] = self.total_other_deductions()

        # Individual income
        flat["income.wages"] = sum(
            (Decimal(str(w.get("wages", 0))) for w in self.w2_income), Decimal("0")
        )
        flat["income.interest"] = sum(
            (i.amount for i in self.interest_income), Decimal("0")
        )
        flat["income.dividends"] = sum(
            (i.amount for i in self.dividend_income), Decimal("0")
        )
        flat["income.capital_gains"] = sum(
            (i.amount for i in self.capital_gains), Decimal("0")
        )

        # Individual deductions
        flat["deductions.mortgage_interest"] = self.mortgage_interest
        flat["deductions.state_local_taxes"] = self.state_local_taxes_paid
        flat["deductions.charitable"] = self.total_charitable()
        flat["deductions.medical"] = self.medical_expenses
        flat["deductions.student_loan_interest"] = self.student_loan_interest
        flat["deductions.educator_expenses"] = self.educator_expenses
        flat["deductions.ira"] = self.ira_contributions
        flat["deductions.hsa"] = self.hsa_contributions

        # Withholding and payments
        flat["payments.withholding"] = self.withholding
        flat["payments.estimated_tax"] = sum(
            (p.amount for p in self.estimated_tax_payments), Decimal("0")
        )

        # Credits
        flat["credits.child_tax_credit_dependents"] = Decimal(
            str(self.child_tax_credit_dependents)
        )

        return flat
