from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

from .models import InvoiceData, InvoiceLine, Party, PaymentData, SourceDocument, SourceInvoiceRecord, VatSummary
from .models import DOCUMENT_KIND_JST_UNIT, DOCUMENT_KIND_STANDARD
from .normalization import (
    extract_date_range_from_text,
    normalize_date,
    normalize_date_range,
    normalize_decimal,
    normalize_nip,
    normalize_vat_rate,
)


class SourceInvoiceParser:
    """Parses source XML exported by the accounting system."""

    def parse_file(self, file_path: str | Path) -> InvoiceData:
        document = self.parse_document(file_path)
        if not document.records:
            raise ValueError("Nie znaleziono zadnych faktur w pliku zrodlowym.")
        return document.records[0].invoice

    def parse_document(self, file_path: str | Path) -> SourceDocument:
        path = Path(file_path)
        tree = ET.parse(path)
        root = tree.getroot()
        records = self.parse_records(root, source_file_path=str(path))
        source_mode = "batch" if len(records) > 1 else "single"
        for record in records:
            record.source_mode = source_mode
        return SourceDocument(source_file_path=str(path), source_mode=source_mode, records=records)

    def parse_records(self, root: ET.Element, *, source_file_path: str = "") -> list[SourceInvoiceRecord]:
        seller_address_node = root.find("./SPRZEDAWCY/ADRES/SPRZEDAWCA")
        seller_data_node = root.find("./SPRZEDAWCY/DANE_OSOBOWE/SPRZEDAWCA")
        client_nodes = root.findall("./KLIENT")

        if seller_address_node is None or seller_data_node is None or not client_nodes:
            raise ValueError("Nie znaleziono wymaganych wezlow w pliku zrodlowym.")

        records: list[SourceInvoiceRecord] = []
        for customer_index, client_node in enumerate(client_nodes):
            client_address_node = client_node.find("./ADRES")
            recipient_node = client_node.find("./ADRES_KORESPONDENCYJNY")
            invoice_nodes = client_node.findall("./FAKTURA")

            if client_address_node is None or not invoice_nodes:
                raise ValueError("Nie znaleziono wymaganych wezlow klienta lub faktury w pliku zrodlowym.")

            for invoice_index, invoice_node in enumerate(invoice_nodes):
                invoice = self.parse_invoice_context(
                    seller_address_node=seller_address_node,
                    seller_data_node=seller_data_node,
                    client_node=client_node,
                    client_address_node=client_address_node,
                    recipient_node=recipient_node,
                    invoice_node=invoice_node,
                )
                customer_number = client_node.attrib.get("NUMER_KLIENTA") or ""
                invoice_number = invoice.invoice_number or f"invoice_{customer_index + 1}_{invoice_index + 1}"
                records.append(
                    SourceInvoiceRecord(
                        record_id=f"{customer_index}:{invoice_index}:{customer_number}:{invoice_number}",
                        source_file_path=source_file_path,
                        source_mode="single",
                        customer_index=customer_index,
                        invoice_index=invoice_index,
                        customer_number=customer_number,
                        invoice_number=invoice_number,
                        buyer_name=invoice.buyer.name or "",
                        recipient_name=invoice.recipient.name if invoice.recipient else "",
                        invoice=invoice,
                    )
                )
        return records

    def parse_invoice_context(
        self,
        *,
        seller_address_node: ET.Element,
        seller_data_node: ET.Element,
        client_node: ET.Element,
        client_address_node: ET.Element,
        recipient_node: ET.Element | None,
        invoice_node: ET.Element,
    ) -> InvoiceData:
        seller = Party(
            nip=normalize_nip(seller_data_node.attrib.get("NIP")),
            name=seller_data_node.attrib.get("NAZWA_KLIENTA"),
            street_prefix=seller_address_node.attrib.get("UL"),
            street_name=seller_address_node.attrib.get("NAZWA_ULICY"),
            building_number=self._combine_building_and_local(
                seller_address_node.attrib.get("NUMER_DOMU"),
                seller_address_node.attrib.get("NUMER_LOKALU"),
            ),
            postal_code=seller_address_node.attrib.get("KOD_POCZTOWY"),
            city=seller_address_node.attrib.get("MIEJSCOWOSC"),
        )

        buyer = Party(
            nip=normalize_nip(client_node.attrib.get("NIP")),
            name=client_address_node.attrib.get("NAZWA_KLIENTA"),
            street_prefix=client_address_node.attrib.get("UL"),
            street_name=client_address_node.attrib.get("NAZWA_ULICY"),
            building_number=self._combine_building_and_local(
                client_address_node.attrib.get("NUMER_DOMU"),
                client_address_node.attrib.get("NUMER_LOKALU"),
            ),
            postal_code=client_address_node.attrib.get("KOD_POCZTOWY"),
            city=client_address_node.attrib.get("MIEJSCOWOSC"),
            customer_number=client_node.attrib.get("NUMER_KLIENTA"),
        )

        recipient = None
        if recipient_node is not None:
            recipient = Party(
                nip=normalize_nip(recipient_node.attrib.get("NIP")),
                name=recipient_node.attrib.get("NAZWA_KLIENTA"),
                street_prefix=recipient_node.attrib.get("UL"),
                street_name=recipient_node.attrib.get("NAZWA_ULICY"),
                building_number=self._combine_building_and_local(
                    recipient_node.attrib.get("NUMER_DOMU"),
                    recipient_node.attrib.get("NUMER_LOKALU"),
                ),
                postal_code=recipient_node.attrib.get("KOD_POCZTOWY"),
                city=recipient_node.attrib.get("MIEJSCOWOSC"),
            )

        lines = []
        for line_node in invoice_node.findall("./POZYCJA_FAKTURY"):
            lines.append(
                InvoiceLine(
                    line_number=int(line_node.attrib.get("LP", "0")),
                    name=(line_node.attrib.get("NAZWA") or "").replace(" - ", " ").strip(),
                    unit=line_node.attrib.get("JM") or "szt.",
                    quantity=normalize_decimal(line_node.attrib.get("ILOSC")),
                    unit_price=normalize_decimal(line_node.attrib.get("CENA_JEDNOSTKOWA")),
                    net_amount=normalize_decimal(line_node.attrib.get("NETTO")),
                    vat_rate=normalize_vat_rate(line_node.attrib.get("VAT")),
                )
            )

        vat_summaries = []
        for summary_node in invoice_node.findall("./PODSUMOWANIE_VAT"):
            vat_summaries.append(
                VatSummary(
                    vat_rate=normalize_vat_rate(summary_node.attrib.get("VAT")),
                    net_amount=normalize_decimal(summary_node.attrib.get("NETTO")),
                    vat_amount=normalize_decimal(summary_node.attrib.get("KWOTAVAT")),
                    gross_amount=normalize_decimal(summary_node.attrib.get("BRUTTO")),
                )
            )

        period_from, period_to = normalize_date_range(invoice_node.attrib.get("OKRES_OPLATY_STALYCH"))
        if not period_from and not period_to:
            for line in lines:
                period_from, period_to = extract_date_range_from_text(line.name)
                if period_from or period_to:
                    break
        payment = PaymentData(
            due_date=normalize_date(invoice_node.attrib.get("TERMIN_PLATNOSCI")),
            method_code=self.map_payment_method(invoice_node.attrib.get("SPOSOB_ZAPLATY")),
            bank_account=client_node.attrib.get("NR_KONTA"),
        )

        return InvoiceData(
            issue_date=normalize_date(invoice_node.attrib.get("DATA_WYSTAWIENIA")) or "",
            issue_city=seller.city,
            invoice_number=invoice_node.attrib.get("NR_FAKTURY") or "",
            correspondence_note=invoice_node.attrib.get("KORESPONDENCJA"),
            phone_numbers=invoice_node.attrib.get("NUMERY_TEL"),
            period_from=period_from,
            period_to=period_to,
            net_total=normalize_decimal(invoice_node.attrib.get("NETTO")),
            vat_total=normalize_decimal(invoice_node.attrib.get("VAT")),
            gross_total=normalize_decimal(invoice_node.attrib.get("BRUTTO")),
            seller=seller,
            buyer=buyer,
            recipient=recipient,
            payment=payment,
            lines=lines,
            vat_summaries=vat_summaries,
            document_kind=DOCUMENT_KIND_JST_UNIT if recipient is not None else DOCUMENT_KIND_STANDARD,
        )

    @staticmethod
    def map_payment_method(value: str | None) -> str | None:
        mapping = {
            "przelew": "6",
        }
        if value is None:
            return None
        return mapping.get(value.strip().lower())

    @staticmethod
    def source_payment_method(value: str | None) -> str:
        mapping = {
            "6": "przelew",
        }
        if value is None:
            return ""
        return mapping.get(value, value)

    @staticmethod
    def _combine_building_and_local(building_number: str | None, local_number: str | None) -> str | None:
        if building_number and local_number:
            return f"{building_number}/{local_number}"
        return building_number or local_number
