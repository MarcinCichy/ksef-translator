from __future__ import annotations

from dataclasses import replace

from .models import (
    DOCUMENT_KIND_BRANCH_INTERNAL,
    DOCUMENT_KIND_JST_UNIT,
    DOCUMENT_KIND_STANDARD,
    InvoiceData,
)


def classify_invoice(invoice: InvoiceData) -> str:
    recipient = invoice.recipient
    if recipient is not None:
        if recipient.internal_id or recipient.role_code == "2":
            return DOCUMENT_KIND_BRANCH_INTERNAL
        if invoice.buyer.jst_code == "1" or recipient.role_code == "8" or invoice.document_kind == DOCUMENT_KIND_JST_UNIT:
            return DOCUMENT_KIND_JST_UNIT
    return DOCUMENT_KIND_STANDARD


def normalize_invoice_classification(invoice: InvoiceData) -> InvoiceData:
    document_kind = classify_invoice(invoice)
    buyer = invoice.buyer
    recipient = invoice.recipient

    if document_kind == DOCUMENT_KIND_STANDARD:
        buyer = replace(buyer, jst_code=buyer.jst_code or "2", gv_code=buyer.gv_code or "2")
    elif document_kind == DOCUMENT_KIND_JST_UNIT:
        buyer = replace(buyer, jst_code="1", gv_code=buyer.gv_code or "2")
        if recipient is not None:
            recipient = replace(recipient, role_code="8")
    elif document_kind == DOCUMENT_KIND_BRANCH_INTERNAL:
        buyer = replace(buyer, jst_code="2", gv_code=buyer.gv_code or "2")
        if recipient is not None:
            recipient = replace(recipient, role_code="2")

    return replace(invoice, buyer=buyer, recipient=recipient, document_kind=document_kind)
