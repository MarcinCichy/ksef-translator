from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .classification import normalize_invoice_classification
from .db_enricher import OracleInvoiceEnricher
from .enricher import RecipientMappingEnricher
from .fa3_generator import Fa3Generator
from .models import InvoiceData, SourceDocument, SourceInvoiceRecord, ValidationIssue
from .parser_source import SourceInvoiceParser
from .source_xml_writer import SourceXmlWriter
from .validator import InvoiceValidator


@dataclass
class TranslationResult:
    invoice: InvoiceData
    issues: list[ValidationIssue]
    fa3_xml: str
    enrichment_messages: list[str]


@dataclass
class TranslationBatchItem:
    record: SourceInvoiceRecord
    result: TranslationResult


@dataclass
class TranslationBatchResult:
    source_document: SourceDocument
    items: list[TranslationBatchItem]


class TranslationService:
    def __init__(
        self,
        recipient_mapping_file: str | Path | None = None,
        oracle_enrichment_config_file: str | Path | None = None,
        db_enricher=None,
    ) -> None:
        self.parser = SourceInvoiceParser()
        self.validator = InvoiceValidator()
        self.generator = Fa3Generator()
        self.source_xml_writer = SourceXmlWriter()
        self.enrichers = []
        if db_enricher is not None:
            self.enrichers.append(db_enricher)
        elif oracle_enrichment_config_file is not None:
            self.enrichers.append(OracleInvoiceEnricher(oracle_enrichment_config_file))
        self.enrichers.append(RecipientMappingEnricher(recipient_mapping_file))

    def translate_file(self, file_path: str | Path) -> TranslationResult:
        batch_result = self.translate_document(file_path)
        if not batch_result.items:
            raise ValueError("Nie znaleziono zadnych faktur do przetworzenia.")
        return batch_result.items[0].result

    def translate_document(self, file_path: str | Path) -> TranslationBatchResult:
        source_document = self.parser.parse_document(file_path)
        items = [self.translate_record(record) for record in source_document.records]
        return TranslationBatchResult(source_document=source_document, items=items)

    def translate_record(self, record: SourceInvoiceRecord) -> TranslationBatchItem:
        invoice = normalize_invoice_classification(record.invoice)
        enrichment_messages: list[str] = []
        for enricher in self.enrichers:
            enrichment = enricher.enrich(invoice)
            invoice = normalize_invoice_classification(enrichment.invoice)
            enrichment_messages.extend(enrichment.messages)
        issues = self.validator.validate(invoice)
        fa3_xml = self.generator.generate_xml(invoice)
        return TranslationBatchItem(
            record=record,
            result=TranslationResult(
                invoice=invoice,
                issues=issues,
                fa3_xml=fa3_xml,
                enrichment_messages=enrichment_messages,
            ),
        )

    def generate_source_like_xml(self, batch_result: TranslationBatchResult) -> str:
        return self.source_xml_writer.write_document(batch_result)
