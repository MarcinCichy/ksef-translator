from __future__ import annotations

import argparse
from pathlib import Path

from .gui.main_window import MainWindow
from .service import TranslationService


def main() -> None:
    parser = argparse.ArgumentParser(description="KSeF Translator MVP")
    parser.add_argument("--input", help="Sciezka do wejsciowego pliku XML")
    parser.add_argument("--output", help="Sciezka do wynikowego pliku FA(3)")
    parser.add_argument("--oracle-config", help="Sciezka do lokalnego pliku ini z konfiguracja enrichmentu Oracle")
    args = parser.parse_args()

    if args.input:
        run_cli(args.input, args.output, args.oracle_config)
        return

    MainWindow().run()


def run_cli(
    input_path: str,
    output_path: str | None,
    oracle_config_path: str | None = None,
) -> None:
    service = TranslationService(
        oracle_enrichment_config_file=oracle_config_path,
    )
    result = service.translate_file(input_path)

    for message in result.enrichment_messages:
        print(f"[INFO] {message}")
    for issue in result.issues:
        print(f"[{issue.level.upper()}] {issue.code}: {issue.message}")

    if output_path:
        Path(output_path).write_text(result.fa3_xml, encoding="utf-8")
        print(f"Zapisano plik: {output_path}")
    else:
        print(result.fa3_xml)


if __name__ == "__main__":
    main()
