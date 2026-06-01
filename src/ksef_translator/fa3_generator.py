from __future__ import annotations

from decimal import Decimal
import xml.etree.ElementTree as ET

from .models import InvoiceData, Party, VatSummary
from .normalization import build_address_line, current_utc_timestamp, format_decimal


FA3_NS = "http://crd.gov.pl/wzor/2025/06/25/13775/"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
XSD_NS = "http://www.w3.org/2001/XMLSchema"
VAT_FIELD_MAP = {
    "23": ("P_13_1", "P_14_1"),
    "8": ("P_13_2", "P_14_2"),
    "5": ("P_13_3", "P_14_3"),
    "0": ("P_13_4", "P_14_4"),
}


class Fa3Generator:
    def generate_xml(self, invoice: InvoiceData, system_info: str = "KSeF Translator MVP") -> str:
        ET.register_namespace("", FA3_NS)
        ET.register_namespace("xsi", XSI_NS)
        ET.register_namespace("xsd", XSD_NS)

        root = ET.Element(self._q("Faktura"))
        self._append_header(root, system_info)
        self._append_party(root, "Podmiot1", invoice.seller, include_prefix=True)
        self._append_party(root, "Podmiot2", invoice.buyer, include_prefix=False, buyer_city=invoice.buyer.city)
        if invoice.recipient is not None:
            self._append_party(root, "Podmiot3", invoice.recipient, include_prefix=False, buyer_city=invoice.buyer.city)

        fa = ET.SubElement(root, self._q("Fa"))
        self._add_text(fa, "KodWaluty", invoice.currency_code)
        self._add_text(fa, "P_1", invoice.issue_date)
        self._add_text(fa, "P_1M", invoice.issue_city)
        self._add_text(fa, "P_2", invoice.invoice_number)

        if invoice.period_from or invoice.period_to:
            okres = ET.SubElement(fa, self._q("OkresFa"))
            self._add_text(okres, "P_6_Od", invoice.period_from)
            self._add_text(okres, "P_6_Do", invoice.period_to)

        self._append_vat_totals(fa, invoice)
        self._add_text(fa, "P_15", format_decimal(invoice.gross_total))
        self._append_default_annotations(fa)
        self._add_text(fa, "RodzajFaktury", invoice.invoice_type)

        for line in invoice.lines:
            wiersz = ET.SubElement(fa, self._q("FaWiersz"))
            self._add_text(wiersz, "NrWierszaFa", str(line.line_number))
            self._add_text(wiersz, "P_7", line.name)
            self._add_text(wiersz, "P_8A", line.unit)
            self._add_text(wiersz, "P_8B", format_decimal(line.quantity))
            self._add_text(wiersz, "P_9A", format_decimal(line.unit_price))
            self._add_text(wiersz, "P_11", format_decimal(line.net_amount))
            self._add_text(wiersz, "P_12", line.vat_rate)

        self._append_payment(fa, invoice)
        self._append_footer(root, invoice)
        return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")

    def _append_header(self, root: ET.Element, system_info: str) -> None:
        naglowek = ET.SubElement(root, self._q("Naglowek"))
        kod = ET.SubElement(naglowek, self._q("KodFormularza"), {"kodSystemowy": "FA (3)", "wersjaSchemy": "1-0E"})
        kod.text = "FA"
        self._add_text(naglowek, "WariantFormularza", "3")
        self._add_text(naglowek, "DataWytworzeniaFa", current_utc_timestamp())
        self._add_text(naglowek, "SystemInfo", system_info)

    def _append_party(
        self,
        root: ET.Element,
        node_name: str,
        party: Party,
        include_prefix: bool,
        *,
        buyer_city: str | None = None,
    ) -> None:
        node = ET.SubElement(root, self._q(node_name))
        if include_prefix:
            self._add_text(node, "PrefiksPodatnika", "PL")

        dane = ET.SubElement(node, self._q("DaneIdentyfikacyjne"))
        self._add_text(dane, "NIP", party.nip)
        self._add_text(dane, "IDWew", party.internal_id)
        self._add_text(dane, "Nazwa", party.name)

        address_line = build_address_line(
            party.street_prefix,
            party.street_name,
            party.building_number,
            party.postal_code,
            party.city,
            include_city_in_street=self._include_city_in_street(node_name, party),
            separator=self._address_separator(node_name, party),
            locality_city=self._locality_city(node_name, party, buyer_city),
        )
        if node_name != "Podmiot3" or address_line:
            adres = ET.SubElement(node, self._q("Adres"))
            self._add_text(adres, "KodKraju", party.country_code)
            self._add_text(adres, "AdresL1", address_line)

        if party.customer_number:
            self._add_text(node, "NrKlienta", party.customer_number)
        if party.jst_code:
            self._add_text(node, "JST", party.jst_code)
        if party.gv_code:
            self._add_text(node, "GV", party.gv_code)
        if party.role_code:
            self._add_text(node, "Rola", party.role_code)

    def _append_default_annotations(self, fa: ET.Element) -> None:
        adnotacje = ET.SubElement(fa, self._q("Adnotacje"))
        for tag in ("P_16", "P_17", "P_18", "P_18A", "P_23"):
            self._add_text(adnotacje, tag, "2")

        zwolnienie = ET.SubElement(adnotacje, self._q("Zwolnienie"))
        self._add_text(zwolnienie, "P_19N", "1")

        nowe_srodki = ET.SubElement(adnotacje, self._q("NoweSrodkiTransportu"))
        self._add_text(nowe_srodki, "P_22N", "1")

        pmarzy = ET.SubElement(adnotacje, self._q("PMarzy"))
        self._add_text(pmarzy, "P_PMarzyN", "1")

    def _append_payment(self, fa: ET.Element, invoice: InvoiceData) -> None:
        if not invoice.payment.due_date and not invoice.payment.method_code and not invoice.payment.bank_account:
            return

        payment = ET.SubElement(fa, self._q("Platnosc"))
        if invoice.payment.due_date:
            termin = ET.SubElement(payment, self._q("TerminPlatnosci"))
            self._add_text(termin, "Termin", invoice.payment.due_date)
        if invoice.payment.method_code:
            self._add_text(payment, "FormaPlatnosci", invoice.payment.method_code)
        if invoice.payment.bank_account:
            account = ET.SubElement(payment, self._q("RachunekBankowy"))
            self._add_text(account, "NrRB", invoice.payment.bank_account)

    def _append_footer(self, root: ET.Element, invoice: InvoiceData) -> None:
        note = " ".join((invoice.correspondence_note or "").split())
        if not note:
            return

        stopka = ET.SubElement(root, self._q("Stopka"))
        informacje = ET.SubElement(stopka, self._q("Informacje"))
        self._add_text(informacje, "StopkaFaktury", note)

    def _append_vat_totals(self, fa: ET.Element, invoice: InvoiceData) -> None:
        summaries = self._normalized_vat_summaries(invoice)
        if not summaries:
            self._add_text(fa, "P_13_1", format_decimal(invoice.net_total))
            self._add_text(fa, "P_14_1", format_decimal(invoice.vat_total))
            return

        for summary in summaries:
            field_names = VAT_FIELD_MAP.get(summary.vat_rate)
            if field_names is None:
                continue
            net_field, vat_field = field_names
            self._add_text(fa, net_field, format_decimal(summary.net_amount))
            self._add_text(fa, vat_field, format_decimal(summary.vat_amount))

        if not any(VAT_FIELD_MAP.get(summary.vat_rate) for summary in summaries):
            self._add_text(fa, "P_13_1", format_decimal(invoice.net_total))
            self._add_text(fa, "P_14_1", format_decimal(invoice.vat_total))

    def _add_text(self, parent: ET.Element, tag: str, value: str | None) -> ET.Element | None:
        if value is None or value == "":
            return None
        node = ET.SubElement(parent, self._q(tag))
        node.text = value
        return node

    @staticmethod
    def _q(tag: str) -> str:
        return f"{{{FA3_NS}}}{tag}"

    @staticmethod
    def _include_city_in_street(node_name: str, party: Party) -> bool:
        if node_name == "Podmiot1":
            return False
        if node_name == "Podmiot2" and party.customer_number == "006470":
            return False
        if node_name == "Podmiot3" and party.role_code == "2":
            return False
        return True

    @staticmethod
    def _address_separator(node_name: str, party: Party) -> str:
        if node_name == "Podmiot3" and party.role_code == "2":
            return ", "
        return "\n"

    @staticmethod
    def _locality_city(node_name: str, party: Party, buyer_city: str | None) -> str | None:
        if (
            node_name == "Podmiot3"
            and party.role_code == "8"
            and (not party.street_name or party.street_name.strip().casefold() == "brak")
            and buyer_city
        ):
            return buyer_city
        return party.city

    @staticmethod
    def _normalized_vat_summaries(invoice: InvoiceData) -> list[VatSummary]:
        if invoice.vat_summaries:
            return invoice.vat_summaries

        grouped: dict[str, tuple[Decimal, Decimal]] = {}
        for line in invoice.lines:
            net_amount, vat_amount = grouped.get(line.vat_rate, (Decimal("0"), Decimal("0")))
            net_amount += line.net_amount
            vat_amount += line.net_amount * Decimal(line.vat_rate) / Decimal("100")
            grouped[line.vat_rate] = (net_amount, vat_amount)

        ordered_rates = ["23", "8", "5", "0"]
        summaries: list[VatSummary] = []
        for rate in ordered_rates:
            if rate not in grouped:
                continue
            net_amount, vat_amount = grouped[rate]
            summaries.append(
                VatSummary(
                    vat_rate=rate,
                    net_amount=net_amount,
                    vat_amount=vat_amount,
                    gross_amount=net_amount + vat_amount,
                )
            )
        return summaries
