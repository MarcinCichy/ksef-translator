# Mapowanie XML źródłowego do FA(3)

## Cel

Dokument opisuje ogólne reguły mapowania między eksportem XML źródłowym a strukturą `FA(3)` wymaganą przez KSeF.

## Zasady normalizacji

- kodowanie wejścia: wykrywane z deklaracji XML,
- kodowanie wyjścia: `UTF-8`,
- separator dziesiętny: `,` -> `.`,
- daty:
  - `DD.MM.YYYY` -> `YYYY-MM-DD`,
  - zakres dat -> dwa pola od/do,
- NIP:
  - usuwanie spacji i myślników,
- adres:
  - składany do postaci zgodnej z wymaganym polem FA(3).

## Mapowanie główne

### Sprzedawca

- dane sprzedawcy ze źródłowego XML -> `Podmiot1`,
- NIP -> `Podmiot1/DaneIdentyfikacyjne/NIP`,
- nazwa -> `Podmiot1/DaneIdentyfikacyjne/Nazwa`,
- adres -> `Podmiot1/Adres`.

### Nabywca

- dane klienta ze źródłowego XML -> `Podmiot2`,
- NIP -> `Podmiot2/DaneIdentyfikacyjne/NIP`,
- nazwa -> `Podmiot2/DaneIdentyfikacyjne/Nazwa`,
- adres -> `Podmiot2/Adres`,
- numer klienta może być wykorzystywany jako klucz pomocniczy do enrichmentu.

### Odbiorca / Podmiot3

Jeżeli dokument zawiera odrębny odbiorca lub oddział:

- dane odbiorcy -> `Podmiot3`,
- dla JST możliwy jest wariant z `NIP` i rolą `8`,
- dla oddziałów możliwy jest wariant z `IDWew` i rolą `2`.

W praktyce część danych `Podmiot3` może pochodzić z lokalnego enrichmentu, jeżeli nie występuje wprost w źródle.

### Nagłówek

- kod formularza -> `FA`,
- wariant formularza -> `3`,
- czas wygenerowania -> `Naglowek/DataWytworzeniaFa`,
- identyfikacja aplikacji -> `Naglowek/SystemInfo`.

### Sekcja faktury

- data wystawienia -> `Fa/P_1`,
- miejsce wystawienia -> `Fa/P_1M`,
- numer faktury -> `Fa/P_2`,
- okres rozliczeniowy -> `Fa/OkresFa`,
- netto / VAT / brutto -> pola `P_13_x`, `P_14_x`, `P_15`.

### Okres rozliczeniowy

Regula dla okresu jest dwustopniowa:

- podstawowe zrodlo: `FAKTURA@OKRES_OPLATY_STALYCH`,
- fallback: opis pozycji faktury, jesli okres nie zostal zapisany w dedykowanym polu.

Obslugiwane wzorce fallbacku:

- `za okres 01-31.05.2026`
- `Okres rozliczeniowy: od 2026-04-01 do 2026-04-30`

Wynik zawsze trafia do:

- `Fa/OkresFa/P_6_Od`
- `Fa/OkresFa/P_6_Do`

w formacie `YYYY-MM-DD`.

### Pozycje faktury

Każda pozycja źródłowa mapuje się na jeden `FaWiersz`, m.in.:

- LP -> numer wiersza,
- nazwa -> `P_7`,
- jednostka -> `P_8A`,
- ilość -> `P_8B`,
- cena jednostkowa -> `P_9A`,
- netto -> `P_11`,
- VAT -> `P_12`.

## Zasada bezpieczeństwa danych

Enrichment nie powinien nadpisywać:

- numeru faktury,
- dat,
- okresu,
- pozycji,
- kwot.

Może uzupełniać:

- dane kontrahentów,
- adresy,
- role `Podmiot3`,
- rachunek bankowy,
- miejscowość wystawienia.
