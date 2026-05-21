from __future__ import annotations

from decimal import Decimal

from .models import DOCUMENT_KIND_JST_UNIT, InvoiceData, ValidationIssue


class InvoiceValidator:
    def validate(self, invoice: InvoiceData) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []

        if not invoice.issue_date:
            issues.append(ValidationIssue("error", "issue_date_missing", "Brak daty wystawienia faktury."))
        if not invoice.invoice_number:
            issues.append(ValidationIssue("error", "invoice_number_missing", "Brak numeru faktury."))
        if not invoice.issue_city:
            issues.append(ValidationIssue("warning", "issue_city_missing", "Brak miejscowosci dla pola P_1M."))

        self._validate_party(invoice.seller, "seller", "Sprzedawca", issues)
        self._validate_party(invoice.buyer, "buyer", "Nabywca", issues)

        if invoice.document_kind == DOCUMENT_KIND_JST_UNIT and invoice.recipient is None:
            issues.append(
                ValidationIssue(
                    "warning",
                    "recipient_missing",
                    "Brak danych odbiorcy dla przypadku JST. Podmiot3 moze wymagac recznego uzupelnienia.",
                )
            )
        elif invoice.recipient is not None:
            self._validate_party(invoice.recipient, "recipient", "Odbiorca", issues)
            if invoice.document_kind == DOCUMENT_KIND_JST_UNIT and not invoice.recipient.nip:
                issues.append(
                    ValidationIssue(
                        "warning",
                        "recipient_nip_required_for_jst",
                        "Dla przypadku JST brakuje NIP odbiorcy. Moze byc potrzebne uzupelnienie z mapowania lub bazy.",
                    )
                )

        if invoice.payment.method_code is None:
            issues.append(
                ValidationIssue(
                    "warning",
                    "payment_method_unknown",
                    "Nieznana forma platnosci. Wymaga potwierdzenia mapowania do kodu FA(3).",
                )
            )

        if not invoice.payment.bank_account:
            issues.append(
                ValidationIssue(
                    "warning",
                    "bank_account_missing",
                    "Brak rachunku bankowego do sekcji Platnosc/RachunekBankowy.",
                )
            )

        if not invoice.lines:
            issues.append(ValidationIssue("error", "invoice_lines_missing", "Faktura nie zawiera zadnych pozycji."))

        for line in invoice.lines:
            if not line.name:
                issues.append(
                    ValidationIssue(
                        "error",
                        f"invoice_line_{line.line_number}_name_missing",
                        f"Pozycja {line.line_number} nie ma nazwy.",
                    )
                )

        self._validate_totals(invoice, issues)
        return issues

    @staticmethod
    def _validate_party(party, prefix: str, label: str, issues: list[ValidationIssue]) -> None:
        if not party.name:
            issues.append(ValidationIssue("error", f"{prefix}_name_missing", f"Brak nazwy: {label}."))
        if prefix == "recipient":
            if not party.nip and not party.internal_id:
                issues.append(ValidationIssue("warning", "recipient_nip_missing", f"Brak NIP: {label}."))
                issues.append(
                    ValidationIssue(
                        "warning",
                        "recipient_identifier_missing",
                        "Brak identyfikatora odbiorcy/oddzialu: NIP albo IDWew.",
                    )
                )
        elif not party.nip:
            issues.append(ValidationIssue("warning", f"{prefix}_nip_missing", f"Brak NIP: {label}."))
        if prefix != "recipient" and (not party.postal_code or not party.city):
            issues.append(ValidationIssue("warning", f"{prefix}_address_partial", f"Niepelny adres: {label}."))

    @staticmethod
    def _validate_totals(invoice: InvoiceData, issues: list[ValidationIssue]) -> None:
        lines_net_total = sum((line.net_amount for line in invoice.lines), Decimal("0"))
        if lines_net_total != invoice.net_total:
            issues.append(
                ValidationIssue(
                    "warning",
                    "net_total_mismatch",
                    f"Suma netto pozycji ({lines_net_total}) rozni sie od naglowka faktury ({invoice.net_total}).",
                )
            )

        computed_gross = invoice.net_total + invoice.vat_total
        if computed_gross != invoice.gross_total:
            issues.append(
                ValidationIssue(
                    "warning",
                    "gross_total_mismatch",
                    f"Suma netto + VAT ({computed_gross}) rozni sie od kwoty brutto ({invoice.gross_total}).",
                )
            )
