from __future__ import annotations

import argparse
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


DEFAULT_SEARCH_TERMS = (
    "faktura",
    "invoice",
    "kontrah",
    "customer",
    "adres",
    "address",
    "nip",
    "vat",
    "pozycja",
    "item",
    "payment",
    "bank",
)


@dataclass(frozen=True)
class TableCandidate:
    owner: str
    table_name: str
    object_type: str
    score: int
    matched_terms: tuple[str, ...]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Oracle schema discovery for finding invoice and contractor data used by KSeF translation."
    )
    parser.add_argument("--env-file", default=".env.oracle", help="Local env file with Oracle credentials.")
    parser.add_argument("--report", default="oracle_discovery_report.md", help="Path to private markdown report.")
    parser.add_argument(
        "--search-terms",
        help="Comma-separated terms used to rank schemas, tables, views and columns.",
    )
    parser.add_argument("--owner", action="append", help="Schema owner to inspect. Can be used multiple times.")
    parser.add_argument("--sample-limit", type=int, help="How many sample rows to fetch from matching objects.")
    parser.add_argument("--top", type=int, default=25, help="How many top candidates to include in the report.")
    return parser.parse_args()


def load_env_file(path: str | os.PathLike[str]) -> dict[str, str]:
    env_path = Path(path)
    if not env_path.exists():
        return {}

    loaded: dict[str, str] = {}
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        loaded[key.strip()] = value.strip().strip("\"'")
    return loaded


def parse_csv(value: str | None, default: Iterable[str] = ()) -> list[str]:
    if value is None:
        return [item for item in default]
    parts = [item.strip() for item in value.split(",")]
    return [item for item in parts if item]


def resolve_config(args: argparse.Namespace) -> dict[str, str | int | list[str]]:
    file_env = load_env_file(args.env_file)
    env_path = Path(args.env_file)

    def get(name: str, default: str | None = None) -> str | None:
        return os.environ.get(name) or file_env.get(name) or default

    owners = args.owner or parse_csv(get("ORACLE_OWNER"))
    search_terms = parse_csv(args.search_terms or get("ORACLE_SEARCH_TERMS"), DEFAULT_SEARCH_TERMS)
    sample_limit = args.sample_limit or int(get("ORACLE_SAMPLE_LIMIT", "3"))

    config: dict[str, str | int | list[str]] = {
        "user": require_value(get("ORACLE_USER"), "ORACLE_USER"),
        "password": require_value(get("ORACLE_PASSWORD"), "ORACLE_PASSWORD"),
        "host": get("ORACLE_HOST", ""),
        "port": get("ORACLE_PORT", "1521"),
        "service_name": get("ORACLE_SERVICE_NAME", ""),
        "dsn": get("ORACLE_DSN", ""),
        "thick_mode": get("ORACLE_THICK_MODE", "0"),
        "client_lib_dir": resolve_env_path(get("ORACLE_CLIENT_LIB_DIR", ""), env_path),
        "owners": [owner.upper() for owner in owners],
        "search_terms": [term.lower() for term in search_terms],
        "sample_limit": sample_limit,
    }
    return config


def resolve_env_path(value: str | None, env_path: Path) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    path = Path(raw)
    if path.is_absolute():
        return str(path)
    return str((env_path.parent / path).resolve())


def require_value(value: str | None, name: str) -> str:
    if value:
        return value
    raise SystemExit(f"Missing required configuration: {name}")


def build_dsn(config: dict[str, str | int | list[str]]) -> str:
    dsn = str(config["dsn"])
    if dsn:
        return dsn

    host = str(config["host"])
    port = str(config["port"])
    service_name = str(config["service_name"])
    if not (host and service_name):
        raise SystemExit("Provide ORACLE_DSN or ORACLE_HOST together with ORACLE_SERVICE_NAME.")
    return f"{host}:{port}/{service_name}"


def connect_oracle(config: dict[str, str | int | list[str]]):
    try:
        import oracledb
    except ImportError as exc:
        raise RuntimeError(
            "Nie udalo sie zaimportowac pakietu 'oracledb'. "
            f"Szczegoly: {exc}"
        ) from exc

    if _is_enabled(config.get("thick_mode")):
        client_lib_dir = str(config.get("client_lib_dir", "")).strip() or None
        try:
            if client_lib_dir:
                oracledb.init_oracle_client(lib_dir=client_lib_dir)
            else:
                oracledb.init_oracle_client()
        except Exception as exc:
            location = client_lib_dir or "PATH"
            raise RuntimeError(
                "Nie udalo sie uruchomic Oracle thick mode. "
                f"Sprawdz Instant Client i ORACLE_CLIENT_LIB_DIR ({location}). Oryginalny blad: {exc}"
            ) from exc

    try:
        return oracledb.connect(
            user=str(config["user"]),
            password=str(config["password"]),
            dsn=build_dsn(config),
        )
    except Exception as exc:
        message = str(exc)
        if "DPY-3010" in message:
            raise RuntimeError(
                "Ta wersja serwera Oracle wymaga thick mode. "
                "Ustaw w pliku env: ORACLE_THICK_MODE=1 oraz opcjonalnie ORACLE_CLIENT_LIB_DIR="
                "C:\\sciezka\\do\\instantclient. "
                "Nastepnie zainstaluj Oracle Instant Client i uruchom skrypt ponownie."
            ) from exc
        raise


def _is_enabled(value: object) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def make_owner_clause(owners: list[str], params: dict[str, object], field_name: str = "owner") -> str:
    if not owners:
        return ""
    placeholders: list[str] = []
    for index, owner in enumerate(owners):
        key = f"owner_{index}"
        params[key] = owner
        placeholders.append(f":{key}")
    return f" AND {field_name} IN ({', '.join(placeholders)})"


def score_name(name: str, terms: list[str]) -> tuple[int, tuple[str, ...]]:
    lowered = name.lower()
    matched = tuple(term for term in terms if term in lowered)
    score = 0
    for term in matched:
        score += 5 if lowered == term else 3
    return score, matched


def safe_identifier(name: str) -> str:
    if not re.fullmatch(r"[A-Z0-9_$#]+", name):
        raise ValueError(f"Unsupported Oracle identifier: {name}")
    return name


def fetch_catalog(cursor, owners: list[str]) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    params: dict[str, object] = {}
    owner_clause = make_owner_clause(owners, params)

    cursor.execute(
        f"""
        SELECT owner, table_name AS object_name, 'TABLE' AS object_type
        FROM all_tables
        WHERE 1 = 1 {owner_clause}
        UNION ALL
        SELECT owner, view_name AS object_name, 'VIEW' AS object_type
        FROM all_views
        WHERE 1 = 1 {owner_clause}
        ORDER BY owner, object_name
        """,
        params,
    )
    objects = [
        {"owner": row[0], "object_name": row[1], "object_type": row[2]}
        for row in cursor.fetchall()
    ]

    columns = _fetch_columns(cursor, owner_clause, params)
    return objects, columns


def _fetch_columns(cursor, owner_clause: str, params: dict[str, object]) -> list[dict[str, object]]:
    queries = [
        f"""
        SELECT owner, table_name, column_name, data_type, data_length, data_precision, data_scale, nullable
        FROM all_tab_columns
        WHERE hidden_column = 'NO' {owner_clause}
        ORDER BY owner, table_name, column_id
        """,
        f"""
        SELECT owner, table_name, column_name, data_type, data_length, data_precision, data_scale, nullable
        FROM all_tab_columns
        WHERE 1 = 1 {owner_clause}
        ORDER BY owner, table_name, column_id
        """,
    ]

    last_error = None
    for query in queries:
        try:
            cursor.execute(query, params)
            return [
                {
                    "owner": row[0],
                    "table_name": row[1],
                    "column_name": row[2],
                    "data_type": row[3],
                    "data_length": row[4],
                    "data_precision": row[5],
                    "data_scale": row[6],
                    "nullable": row[7],
                }
                for row in cursor.fetchall()
            ]
        except Exception as exc:
            if "ORA-00904" not in str(exc) or "HIDDEN_COLUMN" not in str(exc).upper():
                raise
            last_error = exc

    if last_error is not None:
        raise last_error
    return []


def rank_candidates(
    objects: list[dict[str, object]],
    columns: list[dict[str, object]],
    search_terms: list[str],
) -> list[TableCandidate]:
    grouped_columns: dict[tuple[str, str], list[dict[str, object]]] = {}
    for column in columns:
        key = (str(column["owner"]), str(column["table_name"]))
        grouped_columns.setdefault(key, []).append(column)

    candidates: list[TableCandidate] = []
    for obj in objects:
        owner = str(obj["owner"])
        object_name = str(obj["object_name"])
        object_type = str(obj["object_type"])
        score, matched = score_name(f"{owner}.{object_name}", search_terms)
        column_terms: set[str] = set(matched)

        for column in grouped_columns.get((owner, object_name), []):
            column_score, column_matched = score_name(str(column["column_name"]), search_terms)
            score += column_score
            column_terms.update(column_matched)

        if score == 0:
            continue

        candidates.append(
            TableCandidate(
                owner=owner,
                table_name=object_name,
                object_type=object_type,
                score=score,
                matched_terms=tuple(sorted(column_terms)),
            )
        )

    return sorted(candidates, key=lambda item: (-item.score, item.owner, item.table_name))


def fetch_sample_rows(cursor, candidate: TableCandidate, sample_limit: int) -> tuple[list[str], list[tuple[object, ...]]]:
    owner = safe_identifier(candidate.owner)
    object_name = safe_identifier(candidate.table_name)
    queries = [
        f'SELECT * FROM "{owner}"."{object_name}" FETCH FIRST {sample_limit} ROWS ONLY',
        f'SELECT * FROM (SELECT * FROM "{owner}"."{object_name}") WHERE ROWNUM <= {sample_limit}',
    ]

    last_error = None
    for query in queries:
        try:
            cursor.execute(query)
            columns = [column[0] for column in cursor.description]
            rows = [_materialize_row(row) for row in cursor.fetchall()]
            return columns, rows
        except Exception as exc:
            message = str(exc)
            if "ORA-00933" not in message and "ORA-00923" not in message:
                raise
            last_error = exc

    if last_error is not None:
        raise last_error
    return [], []


def _materialize_row(row: tuple[object, ...]) -> tuple[object, ...]:
    return tuple(_materialize_value(value) for value in row)


def _materialize_value(value: object) -> object:
    read_method = getattr(value, "read", None)
    if callable(read_method):
        try:
            return read_method()
        except Exception:
            return "<LOB_READ_FAILED>"
    return value


def render_value(value: object) -> str:
    if value is None:
        return "<NULL>"
    text = str(value).replace("\n", " ").replace("\r", " ")
    if len(text) > 120:
        return text[:117] + "..."
    return text


def build_report(
    config: dict[str, str | int | list[str]],
    objects: list[dict[str, object]],
    columns: list[dict[str, object]],
    candidates: list[TableCandidate],
    samples: dict[tuple[str, str], tuple[list[str], list[tuple[object, ...]]] | str],
    top: int,
) -> str:
    owners = list(config["owners"])
    search_terms = list(config["search_terms"])
    sample_limit = int(config["sample_limit"])

    unique_objects = {(str(obj["owner"]), str(obj["object_name"]), str(obj["object_type"])) for obj in objects}
    unique_owners = sorted({str(obj["owner"]) for obj in objects})

    lines = [
        "# Oracle Discovery Report",
        "",
        "This file may contain private database metadata and sample rows. Keep it local.",
        "",
        "## Scope",
        "",
        f"- owners filter: `{', '.join(owners) if owners else 'all visible owners'}`",
        f"- search terms: `{', '.join(search_terms)}`",
        f"- visible objects: `{len(unique_objects)}`",
        f"- visible owners: `{len(unique_owners)}`",
        f"- visible columns: `{len(columns)}`",
        f"- sample rows per candidate: `{sample_limit}`",
        "",
        "## Top candidates",
        "",
    ]

    if not candidates:
        lines.append("No candidates matched the search terms.")
        return "\n".join(lines) + "\n"

    for index, candidate in enumerate(candidates[:top], start=1):
        key = (candidate.owner, candidate.table_name)
        lines.append(f"### {index}. {candidate.owner}.{candidate.table_name} ({candidate.object_type})")
        lines.append("")
        lines.append(f"- score: `{candidate.score}`")
        lines.append(f"- matched terms: `{', '.join(candidate.matched_terms)}`")

        object_columns = [
            column
            for column in columns
            if str(column["owner"]) == candidate.owner and str(column["table_name"]) == candidate.table_name
        ]
        if object_columns:
            lines.append("- columns:")
            for column in object_columns:
                lines.append(
                    "  - "
                    f"{column['column_name']} "
                    f"({column['data_type']}, nullable={column['nullable']})"
                )

        sample = samples.get(key)
        if isinstance(sample, str):
            lines.append(f"- sample status: `{sample}`")
        elif sample:
            sample_columns, sample_rows = sample
            lines.append("- sample rows:")
            if sample_rows:
                lines.append("")
                lines.append("| " + " | ".join(sample_columns) + " |")
                lines.append("| " + " | ".join("---" for _ in sample_columns) + " |")
                for row in sample_rows:
                    rendered = [render_value(value) for value in row]
                    lines.append("| " + " | ".join(rendered) + " |")
            else:
                lines.append("  - no rows returned")

        lines.append("")

    return "\n".join(lines) + "\n"


def main() -> None:
    args = parse_args()
    config = resolve_config(args)

    with connect_oracle(config) as connection:
        cursor = connection.cursor()
        objects, columns = fetch_catalog(cursor, list(config["owners"]))
        candidates = rank_candidates(objects, columns, list(config["search_terms"]))

        samples: dict[tuple[str, str], tuple[list[str], list[tuple[object, ...]]] | str] = {}
        for candidate in candidates[: args.top]:
            try:
                samples[(candidate.owner, candidate.table_name)] = fetch_sample_rows(
                    cursor, candidate, int(config["sample_limit"])
                )
            except Exception as exc:  # pragma: no cover - depends on database grants and object types
                samples[(candidate.owner, candidate.table_name)] = f"sample fetch failed: {exc}"

    report = build_report(config, objects, columns, candidates, samples, args.top)
    report_path = Path(args.report)
    report_path.write_text(report, encoding="utf-8")
    print(f"Saved report: {report_path}")


if __name__ == "__main__":
    main()
