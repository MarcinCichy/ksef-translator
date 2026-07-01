from __future__ import annotations

import configparser
from dataclasses import dataclass, replace
from pathlib import Path
import re

from .db_discovery_oracle import connect_oracle
from .models import DOCUMENT_KIND_JST_UNIT
from .enrichment_common import apply_mapping_to_invoice
from .enricher import EnrichmentResult
from .models import InvoiceData


SUPPORTED_MAPPING_KEYS = {
    "buyer_nip",
    "buyer_name",
    "buyer_street_prefix",
    "buyer_street_name",
    "buyer_building_number",
    "buyer_postal_code",
    "buyer_city",
    "buyer_jst_code",
    "buyer_gv_code",
    "recipient_nip",
    "recipient_internal_id",
    "recipient_name",
    "recipient_street_prefix",
    "recipient_street_name",
    "recipient_building_number",
    "recipient_postal_code",
    "recipient_city",
    "recipient_role_code",
    "issue_city",
    "bank_account",
    "oracle_recipient_override",
    "recipient_use_internal_id_only",
    "recipient_omit_address",
}


@dataclass(frozen=True)
class OracleEnrichmentConfig:
    enabled: bool
    user: str
    password: str
    dsn: str
    thick_mode: str
    client_lib_dir: str
    sql: str
    sql_file: Path | None


@dataclass(frozen=True)
class OracleCustomerPartyPreview:
    id_dane_osobowe: str
    customer_number: str | None
    name: str
    nip: str | None


@dataclass(frozen=True)
class OracleCustomerAddressPreview:
    source_slot: str
    id_adr_lokal: str
    id_adr_dom: str | None
    street_prefix: str | None
    street_name: str | None
    building_number: str | None
    postal_code: str | None
    city: str | None


@dataclass(frozen=True)
class OracleCustomerPreview:
    customer_number: str
    id_klienci: str | None
    bank_account: str | None
    id_adr_lokal: str | None
    id_adr_lokal_kores: str | None
    parties: list[OracleCustomerPartyPreview]
    addresses: list[OracleCustomerAddressPreview]


class OracleInvoiceEnricher:
    def __init__(
        self,
        env_file: str | Path | None = None,
        *,
        connection_factory=None,
    ) -> None:
        self.env_file = Path(env_file) if env_file is not None else None
        self.connection_factory = connection_factory or connect_oracle
        self.config = self._load_config()

    def enrich(self, invoice: InvoiceData) -> EnrichmentResult:
        if self.config is None or not self.config.enabled:
            return EnrichmentResult(invoice=invoice, messages=[])

        mapping = self._fetch_mapping(invoice)
        if not mapping:
            return EnrichmentResult(invoice=invoice, messages=[])

        recipient_override = self._is_enabled(mapping.pop("oracle_recipient_override", None))
        recipient_use_internal_id_only = self._is_enabled(mapping.pop("recipient_use_internal_id_only", None))
        recipient_omit_address = self._is_enabled(mapping.pop("recipient_omit_address", None))
        jst_recipient_override = (
            (invoice.document_kind == DOCUMENT_KIND_JST_UNIT or mapping.get("buyer_jst_code") == "1")
            and bool(mapping.get("recipient_nip"))
        )

        enriched_invoice = apply_mapping_to_invoice(
            invoice,
            mapping,
            prefer_existing=not recipient_override,
            buyer_prefer_existing=not recipient_override,
            recipient_prefer_existing=not (recipient_override or jst_recipient_override),
            payment_prefer_existing=True,
            issue_city_prefer_existing=True,
        )
        if enriched_invoice.recipient is not None:
            recipient = enriched_invoice.recipient
            if recipient_use_internal_id_only:
                recipient = replace(recipient, nip=None)
            if recipient_omit_address:
                recipient = replace(
                    recipient,
                    street_prefix=None,
                    street_name=None,
                    building_number=None,
                    postal_code=None,
                    city=None,
                )
            enriched_invoice = replace(enriched_invoice, recipient=recipient)
        source_name = self.config.sql_file.name if self.config.sql_file is not None else "SQL from env"
        message = f"Uzupelniono dane z bazy Oracle na podstawie zapytania {source_name}."
        return EnrichmentResult(invoice=enriched_invoice, messages=[message])

    def preview_customer(self, customer_number: str) -> OracleCustomerPreview | None:
        normalized_number = customer_number.strip()
        if not normalized_number or self.config is None or not self.config.enabled:
            return None

        connection = self._connect()
        with connection:
            cursor = connection.cursor()
            summary = self._fetch_customer_summary(cursor, normalized_number)
            parties = self._fetch_customer_parties(cursor, normalized_number)
            if summary is None and not parties:
                return None

            addresses = self._fetch_customer_addresses(
                cursor,
                summary["id_adr_lokal"] if summary is not None else None,
                summary["id_adr_lokal_kores"] if summary is not None else None,
            )
            return OracleCustomerPreview(
                customer_number=normalized_number,
                id_klienci=summary["id_klienci"] if summary is not None else None,
                bank_account=summary["bank_account"] if summary is not None else None,
                id_adr_lokal=summary["id_adr_lokal"] if summary is not None else None,
                id_adr_lokal_kores=summary["id_adr_lokal_kores"] if summary is not None else None,
                parties=parties,
                addresses=addresses,
            )

    def _load_config(self) -> OracleEnrichmentConfig | None:
        if self.env_file is None or not self.env_file.exists():
            return None

        ini = self._load_ini_file(self.env_file)
        enabled = (ini.get("enabled", "0").strip().lower() in {"1", "true", "yes", "on"})
        sql_file_value = ini.get("sql_file", "").strip()
        sql_text = ini.get("sql", "").strip()
        sql_file = None
        if sql_file_value:
            sql_file = (self.env_file.parent / sql_file_value).resolve()
            sql_text = sql_file.read_text(encoding="utf-8")

        sql_text = self._normalize_sql(sql_text)

        client_lib_dir = self._resolve_env_path(ini.get("client_lib_dir", "").strip())

        return OracleEnrichmentConfig(
            enabled=enabled,
            user=ini.get("user", "").strip(),
            password=ini.get("password", "").strip(),
            dsn=self._build_dsn(ini),
            thick_mode=ini.get("thick_mode", "0").strip(),
            client_lib_dir=client_lib_dir,
            sql=sql_text,
            sql_file=sql_file,
        )

    @staticmethod
    def _load_ini_file(path: Path) -> dict[str, str]:
        parser = configparser.ConfigParser()
        try:
            parser.read(path, encoding="utf-8")
        except configparser.MissingSectionHeaderError:
            values: dict[str, str] = {}
            for raw_line in path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                values[key.strip().lower().removeprefix("oracle_enrich_").removeprefix("oracle_")] = value.strip()
            return values
        if parser.has_section("oracle"):
            return {key: value for key, value in parser.items("oracle")}
        return {key: value for key, value in parser.defaults().items()}

    def _resolve_env_path(self, value: str) -> str:
        if not value:
            return ""
        path = Path(value)
        if path.is_absolute() or self.env_file is None:
            return str(path)
        return str((self.env_file.parent / path).resolve())

    @staticmethod
    def _normalize_sql(sql_text: str) -> str:
        lines: list[str] = []
        for raw_line in sql_text.splitlines():
            stripped = raw_line.strip()
            if stripped.startswith("--"):
                continue
            lines.append(raw_line)

        normalized = "\n".join(lines).strip()
        while normalized.endswith(";"):
            normalized = normalized[:-1].rstrip()
        return normalized

    @staticmethod
    def _build_dsn(env: dict[str, str]) -> str:
        dsn = env.get("dsn", "").strip()
        if dsn:
            return dsn

        host = env.get("host", "").strip()
        port = env.get("port", "1521").strip()
        service_name = env.get("service_name", "").strip()
        if not (host and service_name):
            return ""
        return f"{host}:{port}/{service_name}"

    def _fetch_mapping(self, invoice: InvoiceData) -> dict[str, str]:
        if self.config is None:
            return {}
        if not self.config.sql.strip():
            raise RuntimeError("Brak ORACLE_ENRICH_SQL albo ORACLE_ENRICH_SQL_FILE w konfiguracji enrichmentu Oracle.")
        connection = self._connect()
        with connection:
            cursor = connection.cursor()
            bind_params = self._build_bind_params(invoice)
            cursor.execute(
                self.config.sql,
                bind_params,
            )
            row = cursor.fetchone()
            if row is None:
                return {}

            columns = [str(item[0]).lower() for item in cursor.description]
            raw_mapping = {name: value for name, value in zip(columns, row) if name in SUPPORTED_MAPPING_KEYS}
            cleaned_mapping: dict[str, str] = {}
            for key, value in raw_mapping.items():
                if value is None:
                    continue
                text = str(value).strip()
                if not text:
                    continue
                if key in {"buyer_name", "recipient_name"}:
                    text = self._normalize_name_value(text)
                cleaned_mapping[key] = text
            return cleaned_mapping

    def _build_bind_params(self, invoice: InvoiceData) -> dict[str, str | None]:
        recipient_name = invoice.recipient.name if invoice.recipient is not None else invoice.source_recipient_name
        available = {
            "customer_number": invoice.buyer.customer_number,
            "buyer_nip": invoice.buyer.nip,
            "recipient_name": recipient_name,
            "invoice_number": invoice.invoice_number,
        }
        bind_names = set(re.findall(r":([A-Za-z_][A-Za-z0-9_]*)", self.config.sql))
        return {name: value for name, value in available.items() if name in bind_names}

    def _connect(self):
        if self.config is None or not (self.config.user and self.config.password and self.config.dsn):
            raise RuntimeError("Niepelna konfiguracja polaczenia Oracle dla enrichmentu.")
        return self.connection_factory(
            {
                "user": self.config.user,
                "password": self.config.password,
                "dsn": self.config.dsn,
                "thick_mode": self.config.thick_mode,
                "client_lib_dir": self.config.client_lib_dir,
            }
        )

    @staticmethod
    def _safe_customer_number_as_int(customer_number: str) -> int | None:
        digits = customer_number.strip().lstrip("0")
        if not digits:
            digits = "0"
        return int(digits) if digits.isdigit() else None

    def _fetch_customer_summary(self, cursor, customer_number: str) -> dict[str, str | None] | None:
        numeric_customer_number = self._safe_customer_number_as_int(customer_number)
        cursor.execute(
            """
            SELECT
                k.id_klienci,
                k.konto_platnika,
                k.id_adr_lokal,
                k.id_adr_lokal_kores
            FROM usort4.klienci k
            JOIN usort4.dane_osobowe d
                ON d.id_dane_osobowe = k.id_dane_osobowe
            WHERE d.nr_klienta_padded = :customer_number
               OR (:customer_number_int IS NOT NULL AND d.nr_klienta = :customer_number_int)
            ORDER BY k.id_klienci
            """,
            {
                "customer_number": customer_number,
                "customer_number_int": numeric_customer_number,
            },
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return {
            "id_klienci": self._clean_value(row[0]),
            "bank_account": self._clean_value(row[1]),
            "id_adr_lokal": self._clean_value(row[2]),
            "id_adr_lokal_kores": self._clean_value(row[3]),
        }

    def _fetch_customer_parties(self, cursor, customer_number: str) -> list[OracleCustomerPartyPreview]:
        numeric_customer_number = self._safe_customer_number_as_int(customer_number)
        cursor.execute(
            """
            SELECT
                d.id_dane_osobowe,
                d.nr_klienta_padded,
                COALESCE(d.nazwa_klienta, TRIM(d.imie || ' ' || d.nazwisko)) AS full_name,
                REPLACE(REPLACE(d.nip, '-', ''), ' ', '') AS nip
            FROM usort4.dane_osobowe d
            WHERE d.nr_klienta_padded = :customer_number
               OR (:customer_number_int IS NOT NULL AND d.nr_klienta = :customer_number_int)
            ORDER BY
                CASE WHEN d.nip IS NULL THEN 1 ELSE 0 END,
                full_name,
                d.id_dane_osobowe
            """,
            {
                "customer_number": customer_number,
                "customer_number_int": numeric_customer_number,
            },
        )
        rows = cursor.fetchall()
        return [
            OracleCustomerPartyPreview(
                id_dane_osobowe=self._clean_value(row[0]) or "",
                customer_number=self._clean_value(row[1]),
                name=self._clean_value(row[2]) or "(brak nazwy)",
                nip=self._clean_value(row[3]),
            )
            for row in rows
        ]

    def _fetch_customer_addresses(
        self,
        cursor,
        id_adr_lokal: str | None,
        id_adr_lokal_kores: str | None,
    ) -> list[OracleCustomerAddressPreview]:
        addresses: list[OracleCustomerAddressPreview] = []
        for source_slot, local_id in (
            ("ID_ADR_LOKAL", id_adr_lokal),
            ("ID_ADR_LOKAL_KORES", id_adr_lokal_kores),
        ):
            if not local_id:
                continue
            cursor.execute(
                """
                SELECT
                    al.id_adr_lokal,
                    ad.id_adr_dom,
                    au.typ,
                    COALESCE(au.nazwa_ulicy, TRIM(au.nazwa_ulicy_1 || ' ' || au.nazwa_ulicy_2), au.nazwa_ulicy_1),
                    CASE
                        WHEN TRIM(al.numer_lokalu) IS NOT NULL
                            THEN ad.numer_domu || '/' || TRIM(al.numer_lokalu)
                        ELSE ad.numer_domu
                    END,
                    kp.kod,
                    m.nazwa_miejscowosci
                FROM usort4.adr_lokal al
                JOIN usort4.adr_dom ad
                    ON ad.id_adr_dom = al.id_adr_dom
                LEFT JOIN usort4.adr_ulica au
                    ON au.id_adr_ulica = ad.id_adr_ulica
                LEFT JOIN usort4.adr_kod_pocztowy kp
                    ON kp.id_adr_kod_pocztowy = ad.id_adr_kod_pocztowy
                LEFT JOIN usort4.adr_miejscowosc m
                    ON m.id_adr_miejscowosc = kp.id_adr_miejscowosc
                WHERE al.id_adr_lokal = :id_adr_lokal
                """,
                {"id_adr_lokal": local_id},
            )
            row = cursor.fetchone()
            if row is None:
                continue
            addresses.append(
                OracleCustomerAddressPreview(
                    source_slot=source_slot,
                    id_adr_lokal=self._clean_value(row[0]) or "",
                    id_adr_dom=self._clean_value(row[1]),
                    street_prefix=self._clean_value(row[2]),
                    street_name=self._clean_value(row[3]),
                    building_number=self._clean_value(row[4]),
                    postal_code=self._clean_value(row[5]),
                    city=self._clean_value(row[6]),
                )
            )
        return addresses

    @staticmethod
    def _clean_value(value) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @staticmethod
    def _normalize_name_value(value: str) -> str:
        lines = [line.strip() for line in value.splitlines() if line.strip()]
        if not lines:
            return value.strip()
        return lines[0]

    @staticmethod
    def _is_enabled(value: str | None) -> bool:
        return str(value or "").strip().lower() in {"1", "true", "yes", "on", "t"}
