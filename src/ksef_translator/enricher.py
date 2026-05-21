from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .enrichment_common import apply_mapping_to_invoice
from .models import InvoiceData


@dataclass
class EnrichmentResult:
    invoice: InvoiceData
    messages: list[str]


class RecipientMappingEnricher:
    def __init__(self, mapping_file: str | Path | None = None) -> None:
        self.mapping_file = Path(mapping_file) if mapping_file is not None else None

    def enrich(self, invoice: InvoiceData) -> EnrichmentResult:
        mapping = self._find_mapping(invoice)
        if mapping is None:
            return EnrichmentResult(invoice=invoice, messages=[])

        enriched_invoice = apply_mapping_to_invoice(invoice, mapping)
        mapping_name = self.mapping_file.name if self.mapping_file is not None else "mapping"
        messages = [f"Zastosowano mapowanie danych kontrahenta z pliku {mapping_name}."]
        return EnrichmentResult(invoice=enriched_invoice, messages=messages)

    def _find_mapping(self, invoice: InvoiceData) -> dict[str, str] | None:
        for item in self._load_mappings():
            if self._matches(item, invoice):
                return item
        return None

    def _load_mappings(self) -> list[dict[str, str]]:
        if self.mapping_file is None or not self.mapping_file.exists():
            return []

        raw = json.loads(self.mapping_file.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []

        return [item for item in raw if isinstance(item, dict)]

    @staticmethod
    def _matches(item: dict[str, str], invoice: InvoiceData) -> bool:
        customer_number = (item.get("customer_number") or "").strip()
        buyer_nip = (item.get("source_buyer_nip") or item.get("buyer_nip") or "").strip()
        recipient_name = (item.get("source_recipient_name") or "").strip()

        if customer_number and customer_number != (invoice.buyer.customer_number or "").strip():
            return False
        if buyer_nip and buyer_nip != (invoice.buyer.nip or "").strip():
            return False
        if recipient_name and recipient_name != (invoice.recipient.name or "").strip():
            return False
        return bool(customer_number or buyer_nip or recipient_name)
