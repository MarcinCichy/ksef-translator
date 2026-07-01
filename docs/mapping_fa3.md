# Mapowanie XML zrodlowego do FA(3)

## Cel

Dokument opisuje ogolne reguly mapowania miedzy eksportem XML z systemu zrodlowego a struktura `FA(3)` wymagana przez KSeF.

## Zasady normalizacji

- kodowanie wyjscia: `UTF-8`,
- separator dziesietny: `,` -> `.`,
- daty `DD.MM.YYYY` -> `YYYY-MM-DD`,
- zakres dat -> dwa pola od/do,
- NIP -> usuniecie spacji i myslnikow,
- adres -> skladany do postaci zgodnej z polami FA(3).

## Sprzedawca

- dane sprzedawcy ze zrodlowego XML -> `Podmiot1`,
- NIP -> `Podmiot1/DaneIdentyfikacyjne/NIP`,
- nazwa -> `Podmiot1/DaneIdentyfikacyjne/Nazwa`,
- adres -> `Podmiot1/Adres`.

## Nabywca

- dane klienta ze zrodlowego XML -> `Podmiot2`,
- NIP -> `Podmiot2/DaneIdentyfikacyjne/NIP`,
- nazwa -> `Podmiot2/DaneIdentyfikacyjne/Nazwa`,
- adres -> `Podmiot2/Adres`,
- numer klienta moze byc wykorzystywany jako klucz pomocniczy do enrichmentu.

## Odbiorca / Podmiot3

`Podmiot3` powstaje tylko wtedy, gdy dane zrodlowe albo enrichment pozwalaja jednoznacznie wskazac odrebnego odbiorce, jednostke albo oddzial.

- dla JST mozliwy jest wariant z `NIP` i rola `8`,
- dla oddzialow tej samej firmy preferowany jest wariant z `IDWew` i rola `2`,
- `ADRES_KORESPONDENCYJNY` z pliku zrodlowego jest tylko podpowiedzia dla enrichmentu, nie tworzy automatycznie `Podmiot3`,
- enrichment moze uzupelnic `recipient_internal_id`, role i dane adresowe odbiorcy.

Regula dla oddzialow tej samej firmy:

- jezeli `Podmiot3` reprezentuje oddzial tego samego nabywcy, nie wolno powtarzac NIP z `Podmiot2`,
- taki oddzial powinien byc identyfikowany przez `IDWew`, a nie przez drugi taki sam `NIP`,
- jezeli enrichment rozpozna oddzial, powinien zwrocic `recipient_internal_id`, role `2` i pominac NIP odbiorcy.

Przyklad bez danych rzeczywistych:

- `Podmiot2/DaneIdentyfikacyjne/NIP` -> `1234567890`,
- `Podmiot3/DaneIdentyfikacyjne/IDWew` -> `1234567890-00001`,
- brak `Podmiot3/DaneIdentyfikacyjne/NIP`.

## Naglowek

- kod formularza -> `FA`,
- wariant formularza -> `3`,
- czas wygenerowania -> `Naglowek/DataWytworzeniaFa`,
- identyfikacja aplikacji -> `Naglowek/SystemInfo`.

## Sekcja faktury

- data wystawienia -> `Fa/P_1`,
- miejsce wystawienia -> `Fa/P_1M`,
- numer faktury -> `Fa/P_2`,
- okres rozliczeniowy -> `Fa/OkresFa`,
- netto / VAT / brutto -> pola `P_13_x`, `P_14_x`, `P_15`.

## Okres rozliczeniowy

Regula dla okresu jest dwustopniowa:

- podstawowe zrodlo: `FAKTURA@OKRES_OPLATY_STALYCH`,
- fallback: opis pozycji faktury, jezeli okres nie zostal zapisany w dedykowanym polu.

Obslugiwane wzorce fallbacku:

- `za okres 01-31.05.2026`,
- `Okres rozliczeniowy: od 2026-04-01 do 2026-04-30`.

Wynik zawsze trafia do:

- `Fa/OkresFa/P_6_Od`,
- `Fa/OkresFa/P_6_Do`.

## Pozycje faktury

Kazda pozycja zrodlowa mapuje sie na jeden `FaWiersz`:

- LP -> numer wiersza,
- nazwa -> `P_7`,
- jednostka -> `P_8A`,
- ilosc -> `P_8B`,
- cena jednostkowa -> `P_9A`,
- netto -> `P_11`,
- VAT -> `P_12`.

## Zasada bezpieczenstwa danych

Enrichment nie powinien nadpisywac:

- numeru faktury,
- dat,
- okresu,
- pozycji,
- kwot.

Enrichment moze uzupelniac:

- dane kontrahentow,
- adresy,
- role `Podmiot3`,
- rachunek bankowy,
- miejscowosc wystawienia.
