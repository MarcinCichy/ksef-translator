from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
import xml.etree.ElementTree as ET


FA3_NS = {"fa": "http://crd.gov.pl/wzor/2025/06/25/13775/"}


@dataclass
class ComparisonDifference:
    path: str
    generated: str | None
    reference: str | None


@dataclass
class ComparisonReport:
    matches: list[str]
    differences: list[ComparisonDifference]
    generated_invoice_number: str | None = None
    reference_invoice_number: str | None = None
    generated_source_path: str | None = None
    reference_source_path: str | None = None
    created_at: datetime | None = None

    def to_text(self) -> str:
        lines: list[str] = []
        metadata_lines = self._metadata_lines()
        if metadata_lines:
            lines.extend(metadata_lines)
            lines.append("")
        lines.append(f"Zgodne pola: {len(self.matches)}")
        lines.append(f"Roznice: {len(self.differences)}")
        lines.append("")

        if self.differences:
            lines.append("Roznice:")
            for diff in self.differences:
                lines.append(f"- {diff.path}")
                lines.append(f"  nasz wynik: {diff.generated or '<brak>'}")
                lines.append(f"  KSeF: {diff.reference or '<brak>'}")
        else:
            lines.append("Brak roznic na porownywanych polach.")

        if self.matches:
            lines.append("")
            lines.append("Zgodne pola:")
            for path in self.matches:
                lines.append(f"- {path}")

        return "\n".join(lines)

    def to_markdown(self) -> str:
        lines: list[str] = []
        lines.append("# Raport porownania FA(3)")
        lines.append("")
        metadata_lines = self._metadata_lines(markdown=True)
        if metadata_lines:
            lines.extend(metadata_lines)
            lines.append("")
        lines.append(f"- Zgodne pola: {len(self.matches)}")
        lines.append(f"- Roznice: {len(self.differences)}")
        lines.append("")

        lines.append("## Roznice")
        lines.append("")
        if self.differences:
            for diff in self.differences:
                lines.append(f"### {diff.path}")
                lines.append("")
                lines.append(f"- Nasz wynik: `{diff.generated or '<brak>'}`")
                lines.append(f"- KSeF: `{diff.reference or '<brak>'}`")
                lines.append("")
        else:
            lines.append("Brak roznic na porownywanych polach.")
            lines.append("")

        lines.append("## Zgodne pola")
        lines.append("")
        if self.matches:
            for path in self.matches:
                lines.append(f"- `{path}`")
        else:
            lines.append("Brak zgodnych pol w zakresie raportu.")

        return "\n".join(lines)

    def _metadata_lines(self, *, markdown: bool = False) -> list[str]:
        lines: list[str] = []
        if self.created_at is not None:
            timestamp = self.created_at.strftime("%Y-%m-%d %H:%M:%S")
            lines.append(f"- Czas raportu: `{timestamp}`" if markdown else f"Czas raportu: {timestamp}")
        if self.generated_invoice_number:
            lines.append(
                f"- Numer naszej faktury: `{self.generated_invoice_number}`"
                if markdown
                else f"Numer naszej faktury: {self.generated_invoice_number}"
            )
        if self.reference_invoice_number:
            lines.append(
                f"- Numer referencji KSeF: `{self.reference_invoice_number}`"
                if markdown
                else f"Numer referencji KSeF: {self.reference_invoice_number}"
            )
        if self.generated_source_path:
            lines.append(
                f"- Zrodlo naszego XML: `{self.generated_source_path}`"
                if markdown
                else f"Zrodlo naszego XML: {self.generated_source_path}"
            )
        if self.reference_source_path:
            lines.append(
                f"- Plik referencyjny KSeF: `{self.reference_source_path}`"
                if markdown
                else f"Plik referencyjny KSeF: {self.reference_source_path}"
            )
        return lines


class Fa3Comparator:
    FIELD_MAP: tuple[tuple[str, str], ...] = (
        ("Naglowek/KodFormularza", "./fa:Naglowek/fa:KodFormularza"),
        ("Naglowek/WariantFormularza", "./fa:Naglowek/fa:WariantFormularza"),
        ("Podmiot1/DaneIdentyfikacyjne/NIP", "./fa:Podmiot1/fa:DaneIdentyfikacyjne/fa:NIP"),
        ("Podmiot1/DaneIdentyfikacyjne/Nazwa", "./fa:Podmiot1/fa:DaneIdentyfikacyjne/fa:Nazwa"),
        ("Podmiot1/Adres/AdresL1", "./fa:Podmiot1/fa:Adres/fa:AdresL1"),
        ("Podmiot2/DaneIdentyfikacyjne/NIP", "./fa:Podmiot2/fa:DaneIdentyfikacyjne/fa:NIP"),
        ("Podmiot2/DaneIdentyfikacyjne/Nazwa", "./fa:Podmiot2/fa:DaneIdentyfikacyjne/fa:Nazwa"),
        ("Podmiot2/Adres/AdresL1", "./fa:Podmiot2/fa:Adres/fa:AdresL1"),
        ("Podmiot2/NrKlienta", "./fa:Podmiot2/fa:NrKlienta"),
        ("Podmiot2/JST", "./fa:Podmiot2/fa:JST"),
        ("Podmiot2/GV", "./fa:Podmiot2/fa:GV"),
        ("Podmiot3/DaneIdentyfikacyjne/NIP", "./fa:Podmiot3/fa:DaneIdentyfikacyjne/fa:NIP"),
        ("Podmiot3/DaneIdentyfikacyjne/IDWew", "./fa:Podmiot3/fa:DaneIdentyfikacyjne/fa:IDWew"),
        ("Podmiot3/DaneIdentyfikacyjne/Nazwa", "./fa:Podmiot3/fa:DaneIdentyfikacyjne/fa:Nazwa"),
        ("Podmiot3/Adres/AdresL1", "./fa:Podmiot3/fa:Adres/fa:AdresL1"),
        ("Podmiot3/Rola", "./fa:Podmiot3/fa:Rola"),
        ("Fa/KodWaluty", "./fa:Fa/fa:KodWaluty"),
        ("Fa/P_1", "./fa:Fa/fa:P_1"),
        ("Fa/P_1M", "./fa:Fa/fa:P_1M"),
        ("Fa/P_2", "./fa:Fa/fa:P_2"),
        ("Fa/OkresFa/P_6_Od", "./fa:Fa/fa:OkresFa/fa:P_6_Od"),
        ("Fa/OkresFa/P_6_Do", "./fa:Fa/fa:OkresFa/fa:P_6_Do"),
        ("Fa/P_13_1", "./fa:Fa/fa:P_13_1"),
        ("Fa/P_14_1", "./fa:Fa/fa:P_14_1"),
        ("Fa/P_13_2", "./fa:Fa/fa:P_13_2"),
        ("Fa/P_14_2", "./fa:Fa/fa:P_14_2"),
        ("Fa/P_13_3", "./fa:Fa/fa:P_13_3"),
        ("Fa/P_14_3", "./fa:Fa/fa:P_14_3"),
        ("Fa/P_13_4", "./fa:Fa/fa:P_13_4"),
        ("Fa/P_14_4", "./fa:Fa/fa:P_14_4"),
        ("Fa/P_15", "./fa:Fa/fa:P_15"),
        ("Fa/RodzajFaktury", "./fa:Fa/fa:RodzajFaktury"),
        ("Fa/Platnosc/FormaPlatnosci", "./fa:Fa/fa:Platnosc/fa:FormaPlatnosci"),
        ("Fa/Platnosc/RachunekBankowy/NrRB", "./fa:Fa/fa:Platnosc/fa:RachunekBankowy/fa:NrRB"),
    )

    def compare_xml_strings(self, generated_xml: str, reference_xml: str) -> ComparisonReport:
        generated_root = ET.fromstring(generated_xml)
        reference_root = ET.fromstring(reference_xml)

        matches: list[str] = []
        differences: list[ComparisonDifference] = []

        for label, xpath in self.FIELD_MAP:
            generated_value = self._extract_text(generated_root, xpath)
            reference_value = self._extract_text(reference_root, xpath)
            if self._normalize_for_compare(generated_value) == self._normalize_for_compare(reference_value):
                matches.append(label)
            else:
                differences.append(
                    ComparisonDifference(
                        path=label,
                        generated=generated_value,
                        reference=reference_value,
                    )
                )

        return ComparisonReport(matches=matches, differences=differences)

    def extract_invoice_number(self, xml_text: str) -> str | None:
        root = ET.fromstring(xml_text)
        return self._extract_text(root, "./fa:Fa/fa:P_2")

    @staticmethod
    def _extract_text(root: ET.Element, xpath: str) -> str | None:
        node = root.find(xpath, FA3_NS)
        if node is None or node.text is None:
            return None
        return " ".join(part.strip() for part in node.text.splitlines() if part.strip())

    @staticmethod
    def _normalize_for_compare(value: str | None) -> str | None:
        if value is None:
            return None

        normalized = " ".join(value.split())
        normalized = Fa3Comparator._normalize_wrapping_quotes(normalized)
        normalized = Fa3Comparator._normalize_unicode_dashes(normalized)
        normalized = re.sub(r"(?<=\d)-\s+(?=\d)", "-", normalized)
        normalized = re.sub(r"\s+-\s+", "-", normalized)
        normalized = Fa3Comparator._normalize_name_hyphen_spacing(normalized)
        normalized = Fa3Comparator._normalize_common_abbreviations(normalized)
        normalized = Fa3Comparator._normalize_postal_code_spacing(normalized)
        normalized = Fa3Comparator._normalize_bank_account_spacing(normalized)
        normalized = Fa3Comparator._normalize_street_spacing(normalized)
        normalized = Fa3Comparator._normalize_building_number_spacing(normalized)
        return normalized.casefold()

    @staticmethod
    def _normalize_common_abbreviations(value: str) -> str:
        normalized = value
        normalized = re.sub(r"\bUL\s*\.", "ul.", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"\bAL\s*\.", "al.", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"\bPL\s*\.", "pl.", normalized, flags=re.IGNORECASE)
        normalized = re.sub(r"\bOS\s*\.", "os.", normalized, flags=re.IGNORECASE)
        return normalized

    @staticmethod
    def _normalize_postal_code_spacing(value: str) -> str:
        return re.sub(r"(\d{2})-\s*(\d{3})", r"\1-\2", value)

    @staticmethod
    def _normalize_bank_account_spacing(value: str) -> str:
        digits_only = re.sub(r"\s+", "", value)
        if digits_only.isdigit() and len(digits_only) >= 26:
            return digits_only
        return value

    @staticmethod
    def _normalize_street_spacing(value: str) -> str:
        normalized = re.sub(r"\s*,\s*", ", ", value)
        normalized = re.sub(r"\s*\.\s*", ".", normalized)
        normalized = re.sub(r"\s{2,}", " ", normalized)
        return normalized.strip()

    @staticmethod
    def _normalize_building_number_spacing(value: str) -> str:
        return re.sub(r"(?<=\d)\s*(?=[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż]\b)", " ", value)

    @staticmethod
    def _normalize_wrapping_quotes(value: str) -> str:
        return value.strip().strip('"').strip("'")

    @staticmethod
    def _normalize_unicode_dashes(value: str) -> str:
        return re.sub(r"[‐‑‒–—−]", "-", value)

    @staticmethod
    def _normalize_name_hyphen_spacing(value: str) -> str:
        return re.sub(
            r"(?<=[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż])\s*-\s*(?=[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż])",
            " ",
            value,
        )
