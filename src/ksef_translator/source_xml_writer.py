from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING
import xml.etree.ElementTree as ET

from .models import SourceInvoiceRecord
from .parser_source import SourceInvoiceParser

if TYPE_CHECKING:
    from .service import TranslationBatchResult


class SourceXmlWriter:
    """Writes a source-like XML document using translated invoice data."""

    def write_document(self, batch_result: TranslationBatchResult) -> str:
        source_path = Path(batch_result.source_document.source_file_path)
        tree = ET.parse(source_path)
        root = tree.getroot()
        records_by_customer: dict[int, dict[int, SourceInvoiceRecord]] = defaultdict(dict)
        translated_by_record_id = {
            item.record.record_id: item.result.invoice for item in batch_result.items
        }
        original_by_record_id = {
            record.record_id: record for record in batch_result.source_document.records
        }

        for record in batch_result.source_document.records:
            records_by_customer[record.customer_index][record.invoice_index] = record

        customer_nodes = root.findall("./KLIENT")
        for customer_index, client_node in enumerate(customer_nodes):
            invoice_nodes = list(client_node.findall("./FAKTURA"))
            if customer_index not in records_by_customer:
                continue
            for invoice_index, invoice_node in enumerate(invoice_nodes):
                record = records_by_customer[customer_index].get(invoice_index)
                if record is None:
                    continue
                translated_invoice = translated_by_record_id.get(record.record_id)
                if translated_invoice is None:
                    continue
                self._apply_invoice_to_client_node(client_node, invoice_node, translated_invoice, original_by_record_id[record.record_id])

        self._register_known_namespaces(root)
        return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")

    def _apply_invoice_to_client_node(self, client_node: ET.Element, invoice_node: ET.Element, invoice, record: SourceInvoiceRecord) -> None:
        client_node.attrib["NIP"] = invoice.buyer.nip or ""
        client_node.attrib["NR_KONTA"] = invoice.payment.bank_account or ""

        buyer_address_node = client_node.find("./ADRES")
        if buyer_address_node is not None:
            self._apply_party_to_address_node(buyer_address_node, invoice.buyer)

        recipient_address_node = client_node.find("./ADRES_KORESPONDENCYJNY")
        if invoice.recipient is not None:
            if recipient_address_node is None:
                recipient_address_node = ET.SubElement(client_node, "ADRES_KORESPONDENCYJNY")
            self._apply_party_to_address_node(recipient_address_node, invoice.recipient)
        elif recipient_address_node is not None:
            client_node.remove(recipient_address_node)

        invoice_node.attrib["NR_FAKTURY"] = invoice.invoice_number or ""
        invoice_node.attrib["DATA_WYSTAWIENIA"] = self._to_source_date(invoice.issue_date)
        invoice_node.attrib["TERMIN_PLATNOSCI"] = self._to_source_date(invoice.payment.due_date)
        invoice_node.attrib["OKRES_OPLATY_STALYCH"] = self._to_source_period(invoice.period_from, invoice.period_to)
        invoice_node.attrib["SPOSOB_ZAPLATY"] = SourceInvoiceParser.source_payment_method(invoice.payment.method_code)
        invoice_node.attrib["NETTO"] = self._to_source_decimal(invoice.net_total)
        invoice_node.attrib["VAT"] = self._to_source_decimal(invoice.vat_total)
        invoice_node.attrib["BRUTTO"] = self._to_source_decimal(invoice.gross_total)
        invoice_node.attrib["KWOTA_DO_ZAPLATY"] = self._to_source_decimal(invoice.gross_total)
        invoice_node.attrib["KORESPONDENCJA"] = invoice.correspondence_note or ""

        preserved_codes = [deepcopy(node) for node in invoice_node.findall("./KOD")]
        for child in list(invoice_node):
            invoice_node.remove(child)
        for code_node in preserved_codes:
            invoice_node.append(code_node)

        for line in invoice.lines:
            line_node = ET.SubElement(invoice_node, "POZYCJA_FAKTURY")
            line_node.attrib.update(
                {
                    "LP": str(line.line_number),
                    "CENA_JEDNOSTKOWA": self._to_source_decimal(line.unit_price),
                    "BRUTTO": self._to_source_decimal(self._line_gross(line)),
                    "KWOTAVAT": self._to_source_decimal(self._line_vat(line)),
                    "NETTO": self._to_source_decimal(line.net_amount),
                    "VAT": line.vat_rate,
                    "ILOSC": self._to_source_decimal(line.quantity),
                    "JM": line.unit,
                    "PKWIU": "",
                    "NAZWA": line.name,
                    "CZAS_TRWANIA": "",
                    "ILOSC_POL": "",
                    "KONTO_ANALITYCZNE": "",
                }
            )

        for summary in invoice.vat_summaries:
            summary_node = ET.SubElement(invoice_node, "PODSUMOWANIE_VAT")
            summary_node.attrib.update(
                {
                    "BRUTTO": self._to_source_decimal(summary.gross_amount),
                    "KWOTAVAT": self._to_source_decimal(summary.vat_amount),
                    "VAT": summary.vat_rate,
                    "NETTO": self._to_source_decimal(summary.net_amount),
                }
            )

    @staticmethod
    def _apply_party_to_address_node(address_node: ET.Element, party) -> None:
        address_node.attrib["NAZWA_KLIENTA"] = party.name or ""
        address_node.attrib["UL"] = party.street_prefix or ""
        address_node.attrib["NAZWA_ULICY"] = party.street_name or ""
        building_number, local_number = SourceXmlWriter._split_building_number(party.building_number)
        address_node.attrib["NUMER_DOMU"] = building_number
        if local_number:
            address_node.attrib["NUMER_LOKALU"] = local_number
        elif "NUMER_LOKALU" in address_node.attrib:
            del address_node.attrib["NUMER_LOKALU"]
        address_node.attrib["KOD_POCZTOWY"] = party.postal_code or ""
        address_node.attrib["POCZTA"] = party.city or address_node.attrib.get("POCZTA", "")
        address_node.attrib["MIEJSCOWOSC"] = party.city or ""
        if "CZESC_MIEJSCOWOSCI" in address_node.attrib:
            address_node.attrib["CZESC_MIEJSCOWOSCI"] = party.city or address_node.attrib.get("CZESC_MIEJSCOWOSCI", "")

    @staticmethod
    def _split_building_number(value: str | None) -> tuple[str, str]:
        if not value:
            return "", ""
        if "/" not in value:
            return value, ""
        building, local = value.split("/", 1)
        return building, local

    @staticmethod
    def _to_source_date(value: str | None) -> str:
        if not value:
            return ""
        year, month, day = value.split("-")
        return f"{day}.{month}.{year}"

    @staticmethod
    def _to_source_period(period_from: str | None, period_to: str | None) -> str:
        if period_from and period_to:
            return f"{period_from} - {period_to}"
        return period_from or period_to or ""

    @staticmethod
    def _to_source_decimal(value: Decimal) -> str:
        return format(value.quantize(Decimal("0.01")), "f").replace(".", ",")

    @staticmethod
    def _line_vat(line) -> Decimal:
        rate = Decimal(line.vat_rate.replace("%", "")) / Decimal("100")
        return (line.net_amount * rate).quantize(Decimal("0.01"))

    @staticmethod
    def _line_gross(line) -> Decimal:
        return (line.net_amount + SourceXmlWriter._line_vat(line)).quantize(Decimal("0.01"))

    @staticmethod
    def _register_known_namespaces(root: ET.Element) -> None:
        if root.tag.startswith("{"):
            return
        for attr_name in root.attrib:
            if attr_name.startswith("{http://www.w3.org/2001/XMLSchema-instance}"):
                ET.register_namespace("xsi", "http://www.w3.org/2001/XMLSchema-instance")
                break
