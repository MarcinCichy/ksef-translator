# Czego szukać w bazie Oracle

## Cel

Translator potrzebuje tylko danych do odczytu, które uzupełniają albo potwierdzają pola wymagane przez `FA(3)`.

## Najważniejsze pola

- identyfikator klienta z systemu źródłowego,
- NIP nabywcy,
- nazwa nabywcy,
- adres nabywcy,
- znacznik JST,
- znacznik GV,
- dane odbiorcy albo oddziału,
- rachunek bankowy,
- miejscowość wystawienia dokumentu.

## Jakich obiektów szukać

Najpierw warto przeszukać tabele i widoki zawierające słowa:

- `invoice`, `faktura`, `sales`
- `client`, `customer`, `buyer`
- `recipient`, `branch`, `unit`
- `address`, `street`, `city`, `postal`
- `nip`, `vat`, `tax`
- `bank`, `account`

## Jak zwracać dane do translacji

Docelowe zapytanie `SELECT` powinno zwracać maksymalnie jeden wiersz z aliasami:

- `buyer_nip`
- `buyer_name`
- `buyer_street_prefix`
- `buyer_street_name`
- `buyer_building_number`
- `buyer_postal_code`
- `buyer_city`
- `buyer_jst_code`
- `buyer_gv_code`
- `recipient_nip`
- `recipient_internal_id`
- `recipient_name`
- `recipient_street_prefix`
- `recipient_street_name`
- `recipient_building_number`
- `recipient_postal_code`
- `recipient_city`
- `recipient_role_code`
- `issue_city`
- `bank_account`

## Klucze wejściowe

Zapytanie może korzystać z bind variables:

- `:customer_number`
- `:buyer_nip`
- `:recipient_name`
- `:invoice_number`

## Konfiguracja lokalna

Przykładowy układ lokalnego katalogu:

```text
oracle/
  oracle_enrichment.ini
  oracle_recipient_lookup.sql
  instantclient_21_20/
```

Wersje przykładowe znajdują się w repo:

- `oracle_enrichment.example.ini`
- `oracle_recipient_lookup.example.sql`

## Tryb pracy

- tylko `SELECT`,
- bez `INSERT`, `UPDATE`, `DELETE`,
- bez zapisywania wyników do bazy,
- bez commitowania lokalnych plików `ini`, `sql` i klienta Oracle.
