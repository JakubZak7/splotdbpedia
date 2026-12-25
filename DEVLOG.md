# DEVLOG: Splot (DBpedia + Flask + React)

Dziennik pracy: co napisałem, jak to działa i dlaczego. Pisany po to, żeby na obronie
umieć wytłumaczyć każdą linię. Nowe wpisy dopisuję na końcu.

---

## Jak wygląda odpowiedź z DBpedii (czyli skąd się bierze `row["s"]`)

To jest najważniejsza rzecz do zrozumienia w całym backendzie.

### 1. Zapytanie ma zmienne

W zapytaniu SPARQL piszemy:

```
SELECT ?s ?p ?o WHERE { ... }
```

`?s`, `?p`, `?o` to **zmienne, które sami nazwaliśmy**. Nic w nich nie jest losowe.
Mogłyby się nazywać `?a ?b ?c` albo `?skad ?relacja ?dokad`. Umownie:

| zmienna | znaczy | po angielsku |
|---|---|---|
| `?s` | podmiot, czyli hasło, od którego wychodzimy | subject |
| `?p` | relacja, np. `birthPlace` | predicate |
| `?o` | obiekt, czyli hasło, do którego prowadzi relacja | object |

Jedna trójka to jedno zdanie: **Marie_Curie** (s) **birthPlace** (p) **Warsaw** (o).

### 2. DBpedia odpowiada tabelką zapisaną jako JSON

Każdy wiersz tabeli to jedno dopasowanie trójki. Po `response.json()` dostajemy ten słownik
(skrócony, prawdziwe dane z DBpedii):

```json
{
  "head": { "vars": ["s", "p", "o"] },
  "results": {
    "bindings": [
      {
        "s": { "type": "uri", "value": "http://dbpedia.org/resource/Marie_Curie" },
        "p": { "type": "uri", "value": "http://dbpedia.org/ontology/birthPlace" },
        "o": { "type": "uri", "value": "http://dbpedia.org/resource/Warsaw" }
      },
      ...
    ]
  }
}
```

### 3. Jak to czytać w Pythonie

`response.json()` zamienia ten tekst na zwykłe słowniki i listy Pythona. Dalej to tylko
wchodzenie w głąb, jedno wejście na jedną parę nawiasów:

```python
response.json()                      # cały słownik
response.json()["results"]           # słownik z kluczem "bindings"
response.json()["results"]["bindings"]   # LISTA wierszy (to zwraca sparql())
```

Funkcja `sparql()` zwraca właśnie tę listę. W pętli `for row in sparql(query):`
zmienna `row` to **jeden wiersz**, czyli słownik z kluczami `"s"`, `"p"`, `"o"`:

```python
row                  # {"s": {...}, "p": {...}, "o": {...}}
row["s"]             # {"type": "uri", "value": "http://dbpedia.org/resource/Marie_Curie"}
row["s"]["value"]    # "http://dbpedia.org/resource/Marie_Curie"   <- sam adres (tekst)
```

Dlaczego dwa nawiasy? `row["s"]` wyciąga pole `s` i dostajemy małą paczkę z dwoma informacjami:
`type` (czy to adres, czy tekst) i `value` (wartość). Dopiero `["value"]` daje wartość.

**Klucze `"s"`, `"p"`, `"o"` w `row[...]` muszą się zgadzać z nazwami zmiennych w `SELECT`.**
Gdybyśmy napisali `SELECT ?skad ?p ?o`, to trzeba by czytać `row["skad"]`.

### 4. Obróbka na końcu: z adresu robimy krótką nazwę

```python
source   = row["s"]["value"].replace(PREFIX, "")     # ...resource/Marie_Curie -> Marie_Curie
relation = row["p"]["value"].split("/")[-1]          # ...ontology/birthPlace  -> birthPlace
target   = row["o"]["value"].replace(PREFIX, "")     # ...resource/Warsaw      -> Warsaw
```

* `.replace(PREFIX, "")` wycina wspólny początek adresu (zamienia go na pusty tekst).
* `.split("/")` tnie tekst na kawałki w miejscu każdego `/`, a `[-1]` bierze ostatni kawałek.
  Dla relacji to wygodne, bo adres relacji zawsze kończy się jej nazwą.

---

## Wpis 1: środowisko (25.12.2026)

* Python + środowisko wirtualne `.venv` (osobny zestaw bibliotek tylko dla tego projektu).
* Zainstalowane: `flask`, `flask-cors`, `requests`. Lista zapisana w `requirements.txt`.
* Struktura: `backend/`, `frontend/`, `README`, `.gitignore`.

## Wpis 2: `sparql(query)` w `backend/dbpedia.py`

Cel: jedna funkcja, która wysyła dowolne zapytanie do DBpedii i oddaje wynik jako listę.

| linia | co robi |
|---|---|
| `requests.get(ENDPOINT, params=..., timeout=60)` | wysyła zapytanie HTTP GET. Słownik `params` zostaje dopisany do adresu po znaku `?` |
| `"format": "application/sparql-results+json"` | prosi DBpedię o odpowiedź w JSON-ie, a nie w HTML-u |
| `timeout=60` | czekamy maksymalnie minutę, publiczny serwer bywa wolny |
| `response.raise_for_status()` | jeśli serwer odpowiedział błędem (404, 500...), program od razu rzuca wyjątek, zamiast udawać, że wszystko gra |
| `.json()["results"]["bindings"]` | zamienia odpowiedź na słowniki Pythona i wyciąga listę wierszy |

Efekt pierwszego testu: DBpedia zwróciła pięć trójek `rdf:type` dla Marie Curie (np. że jest osobą).

## Wpis 3: `neighbors_out(names)`

Cel: dla listy haseł (np. `["Marie_Curie", "Pierre_Curie"]`) zwrócić wszystkie hasła,
do których z nich **wychodzą** relacje. Wynik to lista krotek `(skąd, relacja, dokąd)`.

Najważniejsze elementy:

* **`VALUES ?s { <adres1> <adres2> }`**: podstawia za `?s` całą listę haseł. Jedno zapytanie
  zamiast jednego na hasło, bo każde zapytanie do DBpedii kosztuje kilka sekund.
* **`" ".join("<" + PREFIX + name + ">" for name in names)`**: dla każdej nazwy buduje adres w
  nawiasach `<...>` (tak SPARQL zapisuje adresy) i skleja je spacjami.
* **Filtry**: zostawiamy tylko relacje z ontologii DBpedii (`.../ontology/`), wyrzucamy
  techniczne `wikiPage*`, wyrzucamy wartości tekstowe i liczby (zostają same hasła) oraz kategorie.
* **f-string z podwójnymi klamrami**: w `f"..."` pojedyncze `{x}` wstawia zmienną, więc klamry,
  które mają zostać w tekście SPARQL, piszemy podwójnie: `{{` i `}}`.
* **`LIMIT 3000`** dotyczy całego zapytania, nie jednego hasła.

Wynik testu (Marie i Pierre Curie): 34 krotki, m.in. `('Marie_Curie', 'doctoralAdvisor',
'Gabriel_Lippmann')` i `('Pierre_Curie', 'doctoralAdvisor', 'Gabriel_Lippmann')`. Dwoje różnych
ludzi ma wspólnego sąsiada, więc BFS będzie miał po czym budować łańcuchy.

Błąd, który się zdarzył: `NameError: name 'row' is not defined`. Zabrakło linii
`for row in sparql(query):`, a to ona tworzy zmienną `row`. Wniosek: zmienna istnieje dopiero
od linii, w której ją przypisano, a wcięcie decyduje, co należy do pętli.

## Wpis 4: `neighbors_in(names)` i ponawianie zapytań

**`neighbors_in`** robi to samo co `neighbors_out`, ale w drugą stronę: szuka haseł, które
wskazują **na** nasze hasło. Różnice:

* `VALUES ?o { ... }` zamiast `VALUES ?s { ... }`. Nasze hasło stoi po prawej stronie trójki.
* filtry sprawdzają `?s`, bo to ono jest teraz nowym sąsiadem.
* krotka dalej ma format `(skąd, relacja, dokąd)`, czyli strzałka zachowuje prawdziwy kierunek.

Jak czytać kierunek: `('Frédéric_Joliot-Curie', 'doctoralAdvisor', 'Marie_Curie')` znaczy
„Frédéric Joliot-Curie ma promotora doktoratu: Marie Curie”. Czyli strzałka idzie od ucznia do
promotora. Dlatego z perspektywy Marie to relacja **przychodząca**.

Wynik testu: 18 krotek, wszystkie z `Marie_Curie` na końcu. Widać też śmieci, które trafiają do
grafu: `Marie_Curie_(charity)` (organizacja o tej samej nazwie) i szkoła z relacją `patronSaint`.
Graf z Wikipedii jest tak dokładny, jak jej infoboksy.

**Ponawianie zapytań.** Pierwszy test zakończył się `502 Bad Gateway`, czyli serwer DBpedii nie
zdążył odpowiedzieć. To nie był błąd w naszym kodzie. Zmieniliśmy `sparql()`:

```python
for attempt in range(attempts):
    try:
        ... requests.get(...) ... raise_for_status() ... return wynik
    except requests.exceptions.RequestException as error:
        ... jeśli to ostatnia próba: raise
        time.sleep(5)
```

* `try` / `except`: „spróbuj, a przy tym rodzaju błędu zrób coś innego”.
* `RequestException` to wspólna nazwa błędów biblioteki `requests`: kod 502, timeout, brak internetu,
  odpowiedź niebędąca JSON-em.
* `return` w środku pętli kończy funkcję od razu po udanej próbie.
* goły `raise` na ostatniej próbie przekazuje błąd dalej, więc porażka nie jest ukrywana.

Pomiary (publiczny endpoint): sąsiedzi 3 węzłów to około 4 s (wychodzące) i 7 s (przychodzące),
a samo `Marie_Curie` przychodzące to około 14 s. Stąd cache w etapie 7.

## Wpis 5: `search(text)`, czyli wyszukiwanie haseł

**Cel:** z dowolnego wpisanego tekstu (np. „beatles”) dostać listę haseł `{"id", "label"}`.
`id` (np. `The_Beatles`) idzie dalej do algorytmu, `label` służy do pokazania użytkownikowi.

**Decyzja: Lookup odpada.** `lookup.dbpedia.org` dało `ConnectTimeout` zarówno u mnie, jak i
u asystenta, więc szukamy przez SPARQL i `bif:contains` (pełnotekstowe wyszukiwanie serwera Virtuoso).

Jak to działa:

* `re.sub(r"\W+", " ", text).split()` zostawia tylko litery i cyfry, a wynik tnie na słowa.
  Robimy to także dla bezpieczeństwa: nie pozwalamy, żeby wpisany cudzysłów lub klamra zepsuły
  zapytanie (odpowiednik SQL injection).
* `"'marie' AND 'curie'"` to wyrażenie dla `bif:contains`: etykieta ma zawierać oba słowa.
* `FILTER(lang(?l) = "en")` bierze angielskie etykiety, `Category:` odrzucamy jak wcześniej.

**Błąd w pierwszej wersji (dobra lekcja):** zapytanie miało `LIMIT 30`, a sortowanie po długości
etykiety robił Python. Haseł z „beatles” są setki, więc serwer oddawał 30 przypadkowych, a główne
hasło `The_Beatles` często nie wchodziło do próbki. Sortować trzeba **przed** odcięciem, czyli na
serwerze: `ORDER BY STRLEN(STR(?l)) LIMIT 10`. W SPARQL, tak jak w SQL, `ORDER BY` działa przed
`LIMIT`. Po poprawce `The Beatles` i `Marie Curie` są w pierwszej dziesiątce.

**Dlaczego nie podpowiedzi podczas pisania:** zapytanie trwa od kilku do kilkunastu sekund, więc
w aplikacji będzie przycisk „Szukaj hasła” i lista wyników do kliknięcia.

**Awaria DBpedii.** W trakcie pracy DBpedia przez kilka godzin odpowiadała `502 Under Maintenance`.
Wnioski: (1) ponawianie w `sparql()` ma sens, ale przy dłuższej awarii nie wystarczy, więc potrzebny
będzie cache; (2) sam kod 200 dla adresu `dbpedia.org/sparql` nic nie dowodzi, bo to strona z
formularzem. Prawdziwy test to małe zapytanie: `ASK{?s ?p ?o}` powinno zwrócić `"boolean": true`.

## Wpis 6: BFS w `backend/paths.py`

**BFS (Breadth-First Search, przeszukiwanie wszerz)**: najpierw sąsiedzi startu (warstwa 1), potem
sąsiedzi sąsiadów (warstwa 2) itd. Jak fale po wodzie. Pierwszy znaleziony łańcuch jest najkrótszy,
bo wszystkie bliższe warstwy zostały już sprawdzone. DFS (w głąb) idzie jedną ścieżką do końca
i może znaleźć cel okrężną drogą, więc do najkrótszej ścieżki się nie nadaje.

Trzy funkcje:

* `layer_neighbors(names)`: krawędzie wychodzące i przychodzące dla całej warstwy, porcjami po 20 haseł
  (`range(0, len(names), 20)` i wycinek `names[i:i + 20]`).
* `build_path(parent, start, goal)`: od celu cofa się po słowniku `parent` do startu i odwraca listę.
  Z krawędzi bierze „drugi koniec” (`if source == current: ... else: ...`), dzięki czemu działa dla
  krawędzi w obu kierunkach.
* `find_path(start, goal, max_depth=3)`: pętla po warstwach.

Struktury w `find_path`:

| nazwa | typ | po co |
|---|---|---|
| `visited` | zbiór | hasła już widziane. Bez niego algorytm krąży w kółko (A→B→A→B...) |
| `frontier` | lista | hasła ostatniej warstwy do rozwinięcia |
| `next_frontier` | lista | nowe hasła, z których powstanie kolejna warstwa |
| `parent` | słownik | hasło → krawędź, którą do niego dotarliśmy |

Kluczowa linia: `if source in frontier: new = target else: new = source`. Krawędź ma dwa końce,
a nowym hasłem jest ten, którego nie ma w bieżącej warstwie (dla krawędzi wychodzącej `target`,
dla przychodzącej `source`).

**Wyniki testów:**

* Marie_Curie → Pierre_Curie: 1 krok (`spouse`), 2 zapytania (wychodzące + przychodzące dla 1 hasła).
* Marie_Curie → Paul_Langevin: 2 kroki: `Marie_Curie --child--> Irène_Joliot-Curie
  --doctoralAdvisor--> Paul_Langevin`. Warstwa 2 miała 30 haseł, czyli 2 porcje po 20, czyli
  4 zapytania, razem z warstwą 1 sześć zapytań. Trwało to około minuty.

Najkrótszy łańcuch nie musi być jedyny: równie krótki jest `Marie → spouse → Pierre → notableStudent →
Paul_Langevin`. BFS zwraca ten, który napotka pierwszy. Zwracanie kilku najkrótszych to opcja na etap 7.

**Ile rośnie warstwa:** 1 hasło → 30 haseł w warstwie 2. W warstwie 3 byłoby ich setki. Stąd limit
`max_depth`, a w kolejnych krokach cache i lista hubów.

## Wpis 7: cache zapytań w `backend/dbpedia.py`

Zapytania do DBpedii trwają kilka do kilkunastu sekund, a serwer bywa niedostępny, więc zapamiętujemy
odpowiedzi.

* `cache` to słownik: **klucz = cały tekst zapytania, wartość = odpowiedź DBpedii**.
* `load_cache()` wczytuje go z pliku `backend/cache.json` na starcie (albo zaczyna od pustego),
  `save_cache()` zapisuje po każdym nowym zapytaniu (`json.dump`).
* `os.path.dirname(__file__)` to folder, w którym leży `dbpedia.py`, więc plik zawsze ląduje w `backend/`.
* W `sparql()`: najpierw `if query in cache: return cache[query]`, a po udanym zapytaniu zapis.
* **Pustych wyników nie zapisujemy** (`if bindings:`). Przeciążona DBpedia potrafi odpowiedzieć pustą
  listą, a zapamiętana pusta odpowiedź zostałaby na zawsze.
* `cache.json` jest w `.gitignore` (dane robocze, nie kod).

Sprawdzone: po teście Marie → Langevin cache miał 6 wpisów i 757 KB, tyle ile wysłanych zapytań.
Uwaga na przyszłość: plik zapisujemy w całości po każdym zapytaniu, więc przy dużym cache zrobi się
wolno. Na ten projekt wystarcza.

## Wpis 8: huby (hasła z tysiącami powiązań)

**Odkrycie:** zajrzenie do `cache.json` pokazało, że jedno zapytanie (przychodzące, warstwa 2) zwróciło
dokładnie 3000 wierszy, czyli dobiło do `LIMIT`. Dominowały `Warsaw` (1910) i `Russian_Empire` (989),
bo tam urodziło się mnóstwo osób. Skutki:

1. **Ucięcie:** pozostałych 17 haseł z porcji dostało prawie zero krawędzi, więc BFS mógł cicho przeoczyć łańcuch.
2. **Zalanie:** rozwinięcie 1910 osób z Warszawy dałoby tysiące haseł w kolejnej warstwie. Poza tym
   łańcuch „oboje urodzeni w Warszawie” jest oczywisty, a szukamy nieoczywistych powiązań.

DBpedia nie ma gotowej liczby powiązań hasła (sprawdziłem), więc huby wykrywamy sami po liczbie krawędzi.

**`fetch_safe(names, fetch, center)`** w `paths.py`:

* `fetch` to funkcja podana jako argument (`neighbors_out` albo `neighbors_in`).
* `center` to pozycja „środka” krawędzi w krotce: `0` (skąd) dla wychodzących, `2` (dokąd) dla przychodzących.
* Liczymy krawędzie na hasło w słowniku `counts`. Hasło z więcej niż `MAX_EDGES = 300` krawędzi to hub,
  trafia do zbioru `HUBS` i nie jest rozwijane.
* Odpowiedź pełna: wycinamy krawędzie hubów. Odpowiedź ucięta (`>= LIMIT`): pytamy ponownie o resztę
  haseł. Funkcja woła samą siebie (rekurencja) i się kończy, bo każde wywołanie usuwa co najmniej jeden hub.
* Hub może być **celem** szukania (gdy trafimy w niego jako nowe hasło), ale nie jest rozwijany.

Test na atrapie (bez internetu): hasła `A`, `Hub` (3500 krawędzi), `B` dały 4 krawędzie i `HUBS == {'Hub'}`.

**Stan na koniec sesji:** porcja 3f (podpięcie `fetch_safe` pod `layer_neighbors` oraz `format_path`)
jest wpisana do wykonania, ale test na prawdziwych danych (Marie_Curie → Paul_Langevin i → Albert_Einstein)
jeszcze nie został potwierdzony.

## Wpis 9: zamknięcie etapu 3 i pierwszy poważny wniosek projektowy

**Test 3f na prawdziwych danych:**

* Marie_Curie → Paul_Langevin: `Marie_Curie -child-> Irène_Joliot-Curie -doctoralAdvisor-> Paul_Langevin`
  (2 kroki). `HUBS` po tym teście: `Warsaw`, `Russian_Empire`, `Congress_Poland`, `University_of_Paris`,
  `Physics`, `Chemistry`. Wykrywanie hubów działa.
* Marie_Curie → Albert_Einstein: **brak łańcucha w 3 krokach**, a szukanie trwało około 10 minut.
  Warstwa 3 miała 260 haseł (ponad 26 zapytań), w `HUBS` wylądowało już ponad 40 haseł.

**Wnioski (to pytania na obronę):**

1. **Algorytm jest poprawny, ale dane z ontologii nie wystarczają.** Nawet dwoje tak znanych fizyków nie
   ma łańcucha o długości 3 w samych relacjach `dbo:` (promotor, dzieci, nagrody...), po wycięciu hubów.
   Infoboksy Wikipedii często nie zawierają wzajemnych powiązań, np. u Marie Curie brakuje relacji `award`.
2. **Jedna warstwa w głąb trwa za długo na aplikację webową.** 10 minut na jedno szukanie to za dużo.
   Dwa sposoby na skrócenie: dwukierunkowy BFS (po 2 warstwy z każdej strony zamiast 3 z jednej) i cache.
3. **Tryb po zwykłych linkach Wikipedii** (`dbo:wikiPageWikiLink`) dałby łańcuchy dla prawie każdej pary,
   bo artykuły linkują do siebie obficie. Wymaga tego samego odcinania hubów. Z opcjonalnego dodatku
   robi się element potrzebny do działania aplikacji dla „dowolnego tematu”.
4. **Cache urósł do ok. 10 MB**, bo zapisujemy surowe odpowiedzi, także te ucięte (3000 wierszy), które
   potem i tak wycinamy. Poprawka w etapie 7: zapisywać wynik już po przetworzeniu.

Hipoteza, która się nie sprawdziła: zakładałem łańcuch przez Nagrodę Nobla z fizyki, ale Marie Curie nie ma
w DBpedii relacji `award` do niej. Wniosek: hipotezy o danych sprawdza się zapytaniem, a nie wiedzą z głowy.

---

## Słowniczek

* **Graf wiedzy**: dane zapisane jako sieć: hasła (węzły) połączone relacjami (krawędzie).
* **Trójka (triple)**: jedno zdanie grafu: podmiot, relacja, obiekt.
* **URI / adres hasła**: unikalny adres, np. `http://dbpedia.org/resource/Marie_Curie`. Odróżnia
  hasła o tej samej nazwie.
* **SPARQL**: język zapytań do grafu wiedzy, tak jak SQL do bazy danych.
* **Endpoint**: adres HTTP, pod który wysyłamy zapytania SPARQL.
* **`dbo:`**: ontologia DBpedii, czyli uporządkowany zestaw relacji (`birthPlace`, `spouse`...).
* **Binding**: jeden wiersz wyniku SPARQL (słownik zmienna → wartość).
* **Słownik (dict)**: zbiór par klucz → wartość, np. `{"s": ...}`. Odczyt: `slownik["klucz"]`.
* **Krotka (tuple)**: nieruchoma lista, np. `("Marie_Curie", "spouse", "Pierre_Curie")`.
* **f-string**: tekst z `f` na początku, w którym `{zmienna}` zostaje zastąpiona wartością.
* **Wyjątek**: sposób Pythona na zgłoszenie błędu. Przerywa program, chyba że go obsłużymy.
* **venv**: środowisko wirtualne, osobny folder z bibliotekami projektu.

---

## Moje odpowiedzi na pytania z obrony

Uzupełniam własnymi słowami, a nie kopiuję.

1. Po co jest `raise_for_status()` i co by było bez niego?
   *(do uzupełnienia)*
2. Po co `VALUES`, skoro można zapytać o każde hasło osobno?
   *(do uzupełnienia)*
3. Po co podwójne klamry w f-stringu?
   *(do uzupełnienia)*
4. Skąd się bierze `row["s"]` i czemu klucz to akurat `"s"`?
   *(do uzupełnienia)*
