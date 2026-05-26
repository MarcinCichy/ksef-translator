# KSeF Translator

KSeF Translator to lokalna aplikacja desktopowa, ktora przeksztalca zrodlowe pliki XML do formatu `FA(3)` zgodnego z KSeF.

Powstala dlatego, ze w praktycznym procesie dane do faktur pochodza z systemu zrodlowego, ale wynik musi spelniac wymagania struktury KSeF. Dodatkowo czesc danych kontrahenta, odbiorcy albo oddzialu moze wymagac uzupelnienia lub korekty na podstawie lokalnych danych pomocniczych.

## Zrzut ekranu

![Widok aplikacji](screenshots/main.png)

## Po co jest ta aplikacja

Aplikacja rozwiazuje problem rozjazdu miedzy:

- zrodlowym XML z systemu operacyjnego lub fakturowego,
- oczekiwanym wynikiem w strukturze `FA(3)`,
- dodatkowymi danymi potrzebnymi do poprawnego wypelnienia `Podmiot2`, `Podmiot3`, adresow, rachunku lub rol odbiorcy.

W praktyce jest to narzedzie posrednie pomiedzy eksportem danych a koncowym plikiem, ktory ma byc zgodny z KSeF.

## Jak dziala

Przeplyw pracy jest nastepujacy:

1. aplikacja wczytuje pojedynczy albo zbiorczy plik XML,
2. parser rozpoznaje klientow, faktury, pozycje i dane kontrahentow,
3. dane trafiaja do modelu posredniego,
4. opcjonalnie uruchamiany jest enrichment z Oracle w trybie tylko do odczytu,
5. wykonywana jest walidacja pol wymaganych przez `FA(3)`,
6. aplikacja generuje:
   - pojedynczy XML `FA(3)` dla wybranej faktury,
   - albo zbiorczy XML roboczy w strukturze zblizonej do pliku zrodlowego.

## Najwazniejsze funkcje

- obsluga pojedynczych XML,
- obsluga zbiorczych XML,
- lista faktur po lewej stronie GUI,
- podglad danych faktury, `Podmiot2`, `Podmiot3`, pol dodatkowych i pozycji,
- generowanie XML `FA(3)`,
- generowanie zbiorczego XML po normalizacji,
- porownanie wyniku z referencyjnym XML KSeF,
- opcjonalne uzupelnianie danych z Oracle.

## Zasady danych

- zrodlowy XML jest glownym zrodlem danych faktury,
- okres rozliczeniowy jest brany z `OKRES_OPLATY_STALYCH`, a gdy pole jest puste moze byc odzyskany z opisu pozycji,
- enrichment nie powinien nadpisywac numeru faktury, dat, okresu, pozycji ani kwot,
- enrichment moze uzupelniac dane kontrahentow, adresy, role, rachunek bankowy i miejscowosc wystawienia.

## Architektura

Najwazniejsze moduly:

- `src/ksef_translator/parser_source.py` - odczyt XML zrodlowego
- `src/ksef_translator/models.py` - model danych posrednich
- `src/ksef_translator/service.py` - glowna orkiestracja translacji
- `src/ksef_translator/fa3_generator.py` - generator XML `FA(3)`
- `src/ksef_translator/source_xml_writer.py` - zapis zbiorczego XML po transformacji
- `src/ksef_translator/db_enricher.py` - opcjonalny enrichment Oracle
- `src/ksef_translator/gui/main_window.py` - interfejs aplikacji

## Uruchomienie

Wymagany jest Python `3.11+`.

GUI:

```powershell
python -m src.ksef_translator.app
```

CLI:

```powershell
python -m src.ksef_translator.app --input 315_wzor.xml --output wynik_fa3.xml
```

Testy:

```powershell
python -m unittest discover -s tests
```

## Budowa EXE

```powershell
python -m PyInstaller --noconfirm KSeFTranslator.spec
```

## Konfiguracja Oracle

Do repo dolaczone sa tylko pliki przykladowe:

- `oracle_enrichment.example.ini`
- `oracle_recipient_lookup.example.sql`

Lokalny katalog roboczy moze wygladac tak:

```text
oracle/
  oracle_enrichment.ini
  oracle_recipient_lookup.sql
  instantclient_21_20/
```

Przyklad konfiguracji:

```ini
[oracle]
enabled = 1
host = dbhost.example.local
port = 1521
service_name = ERP
user = readonly_user
password = readonly_password
thick_mode = 1
client_lib_dir = instantclient_21_20
sql_file = oracle_recipient_lookup.sql
```

## Dokumentacja pomocnicza

- `docs/mapping_fa3.md`
- `docs/db_search_guide.md`
- `docs/privacy.md`
