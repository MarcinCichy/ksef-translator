from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

DOCUMENT_KIND_STANDARD = "standard"
DOCUMENT_KIND_JST_UNIT = "jst_unit"
DOCUMENT_KIND_BRANCH_INTERNAL = "branch_internal"


@dataclass
class Party:
    nip: str | None = None
    internal_id: str | None = None
    name: str | None = None
    country_code: str = "PL"
    street_prefix: str | None = None
    street_name: str | None = None
    building_number: str | None = None
    postal_code: str | None = None
    city: str | None = None
    customer_number: str | None = None
    jst_code: str | None = None
    gv_code: str | None = None
    role_code: str | None = None


@dataclass
class InvoiceLine:
    line_number: int
    name: str
    unit: str
    quantity: Decimal
    unit_price: Decimal
    net_amount: Decimal
    vat_rate: str


@dataclass
class VatSummary:
    vat_rate: str
    net_amount: Decimal
    vat_amount: Decimal
    gross_amount: Decimal


@dataclass
class PaymentData:
    due_date: str | None = None
    method_code: str | None = None
    bank_account: str | None = None


@dataclass
class InvoiceData:
    issue_date: str
    issue_city: str | None
    invoice_number: str
    correspondence_note: str | None = None
    phone_numbers: str | None = None
    source_recipient_name: str | None = None
    period_from: str | None = None
    period_to: str | None = None
    currency_code: str = "PLN"
    net_total: Decimal = Decimal("0")
    vat_total: Decimal = Decimal("0")
    gross_total: Decimal = Decimal("0")
    invoice_type: str = "VAT"
    seller: Party = field(default_factory=Party)
    buyer: Party = field(default_factory=Party)
    recipient: Party | None = None
    payment: PaymentData = field(default_factory=PaymentData)
    lines: list[InvoiceLine] = field(default_factory=list)
    vat_summaries: list[VatSummary] = field(default_factory=list)
    document_kind: str = DOCUMENT_KIND_STANDARD


@dataclass
class ValidationIssue:
    level: str
    code: str
    message: str


@dataclass
class SourceInvoiceRecord:
    record_id: str
    source_file_path: str
    source_mode: str
    customer_index: int
    invoice_index: int
    customer_number: str
    invoice_number: str
    buyer_name: str
    recipient_name: str
    invoice: InvoiceData


@dataclass
class SourceDocument:
    source_file_path: str
    source_mode: str
    records: list[SourceInvoiceRecord] = field(default_factory=list)
