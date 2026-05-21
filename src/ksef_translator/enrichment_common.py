from __future__ import annotations

from dataclasses import replace

from .models import InvoiceData, Party


def apply_mapping_to_invoice(
    invoice: InvoiceData,
    mapping: dict[str, str],
    *,
    prefer_existing: bool = False,
    buyer_prefer_existing: bool | None = None,
    recipient_prefer_existing: bool | None = None,
    payment_prefer_existing: bool | None = None,
    issue_city_prefer_existing: bool | None = None,
) -> InvoiceData:
    buyer_prefer_existing = prefer_existing if buyer_prefer_existing is None else buyer_prefer_existing
    recipient_prefer_existing = prefer_existing if recipient_prefer_existing is None else recipient_prefer_existing
    payment_prefer_existing = prefer_existing if payment_prefer_existing is None else payment_prefer_existing
    issue_city_prefer_existing = prefer_existing if issue_city_prefer_existing is None else issue_city_prefer_existing

    buyer = apply_party_mapping(invoice.buyer, mapping, prefix="buyer", prefer_existing=buyer_prefer_existing)
    recipient = invoice.recipient
    if recipient is None and has_party_mapping(mapping, "recipient"):
        recipient = Party()
    if recipient is not None:
        recipient = apply_party_mapping(
            recipient,
            mapping,
            prefix="recipient",
            prefer_existing=recipient_prefer_existing,
        )

    payment = replace(
        invoice.payment,
        bank_account=_pick_value(
            invoice.payment.bank_account,
            mapping.get("bank_account"),
            prefer_existing=payment_prefer_existing,
        ),
    )
    return replace(
        invoice,
        buyer=buyer,
        recipient=recipient,
        issue_city=_pick_value(
            invoice.issue_city,
            mapping.get("issue_city"),
            prefer_existing=issue_city_prefer_existing,
        ),
        payment=payment,
    )


def apply_party_mapping(party: Party, mapping: dict[str, str], prefix: str, *, prefer_existing: bool = False) -> Party:
    return replace(
        party,
        nip=_pick_value(party.nip, mapping.get(f"{prefix}_nip"), prefer_existing=prefer_existing),
        internal_id=_pick_value(party.internal_id, mapping.get(f"{prefix}_internal_id"), prefer_existing=prefer_existing),
        name=_pick_value(party.name, mapping.get(f"{prefix}_name"), prefer_existing=prefer_existing),
        street_prefix=_pick_value(party.street_prefix, mapping.get(f"{prefix}_street_prefix"), prefer_existing=prefer_existing),
        street_name=_pick_value(party.street_name, mapping.get(f"{prefix}_street_name"), prefer_existing=prefer_existing),
        building_number=_pick_value(
            party.building_number,
            mapping.get(f"{prefix}_building_number"),
            prefer_existing=prefer_existing,
        ),
        postal_code=_pick_value(party.postal_code, mapping.get(f"{prefix}_postal_code"), prefer_existing=prefer_existing),
        city=_pick_value(party.city, mapping.get(f"{prefix}_city"), prefer_existing=prefer_existing),
        jst_code=_pick_value(party.jst_code, mapping.get(f"{prefix}_jst_code"), prefer_existing=prefer_existing),
        gv_code=_pick_value(party.gv_code, mapping.get(f"{prefix}_gv_code"), prefer_existing=prefer_existing),
        role_code=_pick_value(party.role_code, mapping.get(f"{prefix}_role_code"), prefer_existing=prefer_existing),
    )


def has_party_mapping(mapping: dict[str, str], prefix: str) -> bool:
    return any(key.startswith(f"{prefix}_") for key in mapping)


def _pick_value(current: str | None, mapped: str | None, *, prefer_existing: bool) -> str | None:
    if prefer_existing and current not in (None, ""):
        return current
    return mapped or current
