# Zasady pracy z danymi

Projekt może przetwarzać realne faktury i dane kontrahentów, dlatego repo publiczne musi zawierać wyłącznie materiały zanonimizowane.

## Reguły

- Do kodu, testów i dokumentacji trafiają tylko dane fikcyjne albo zanonimizowane.
- Realne pliki XML, eksporty KSeF, PDF-y i raporty porównawcze nie powinny trafiać do repo.
- Lokalne pliki konfiguracyjne Oracle i SQL pozostają poza repo.
- Jeżeli potrzebna jest nowa próbka testowa, najpierw trzeba usunąć nazwy własne, NIP-y, adresy, numery rachunków i numery dokumentów.
- Zrzuty ekranu do dokumentacji muszą być przygotowane na danych testowych albo sztucznie wygenerowane.

## Konwencja przykładów

- Fikcyjne NIP-y i identyfikatory powinny być oczywiście testowe, np. `1234567890` albo `1234567890-00001`.
- Nazwy kontrahentów w przykładach powinny być neutralne, np. `Przykladowa Spolka Sp. z o.o.`.
- Adresy, rachunki bankowe i dane Oracle w przykładach powinny mieć wartości placeholderowe.
- Przykłady mają pokazywać strukturę danych, a nie prawdziwą treść biznesową.
