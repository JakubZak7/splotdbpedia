import requests
import time
import re
import json
import os


ENDPOINT = "https://dbpedia.org/sparql"
PREFIX = "http://dbpedia.org/resource/"
LIMIT = 3000
CACHE_FILE = os.path.join(os.path.dirname(__file__), "cache.json")

def load_cache():
    # Wczytuje zapisane wyniki z pliku (albo zaczyna od pustego słownika)
    if os.path.exists(CACHE_FILE):
        with open (CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_cache():
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)
        
cache = load_cache()

def sparql(query, attempts=3):
    # wysyła zapytanie SPARQL; przy błędzie sieci lub serwera próbuje jeszcze raz
    if query in cache:
        return cache[query]
    
    for attempt in range(attempts):
        try:
            response = requests.get(
                ENDPOINT,
                params={"query": query, "format": "application/sparql-results+json"},
                timeout=60,
            )
            response.raise_for_status()
            bindings = response.json()["results"]["bindings"]
            if bindings:  # pustych wyników nie zapamiętujemy
                cache[query] = bindings
                save_cache()
            return bindings
        except requests.exceptions.RequestException as error:
            print("Próba", attempt + 1, "z", attempts, "nieudana:", type(error).__name__)
            if attempt == attempts - 1:
                raise  # to była ostatnia próba, zgłaszamy błąd dalej
            time.sleep(5)
    
def neighbors_out(names):
    # Dla listy haseł, wyciąga najbliższe wartości zwracane w zestawie trójek
    
    values = " ".join("<" + PREFIX + name + ">" for name in names)
    query = f"""
     SELECT ?s ?p ?o WHERE {{
      VALUES ?s {{ {values} }}
      ?s ?p ?o .
      FILTER(STRSTARTS(STR(?p), "http://dbpedia.org/ontology/"))
      FILTER(!STRSTARTS(STR(?p), "http://dbpedia.org/ontology/wikiPage"))
      FILTER(isIRI(?o) && STRSTARTS(STR(?o), "{PREFIX}"))
      FILTER(!STRSTARTS(STR(?o), "{PREFIX}Category:"))
    }} LIMIT {LIMIT}
    """
    result = []
    for row in sparql(query):
        source = row["s"]["value"].replace(PREFIX,"")
        relation = row["p"]["value"].split("/")[-1]
        target = row["o"]["value"].replace(PREFIX, "")
        result.append((source,relation,target))
    return result

def neighbors_in(names):
    # hasła, które wskazują NA nasze słowo: (inne hasło) -> relacja -> (nasze hasło)
    values = " ".join("<" + PREFIX + name + ">" for name in names)
    query = f"""
    SELECT ?s ?p ?o WHERE {{
      VALUES ?o {{ {values} }}
      ?s ?p ?o .
      FILTER(STRSTARTS(STR(?p), "http://dbpedia.org/ontology/"))
      FILTER(!STRSTARTS(STR(?p), "http://dbpedia.org/ontology/wikiPage"))
      FILTER(isIRI(?s) && STRSTARTS(STR(?s), "{PREFIX}"))
      FILTER(!STRSTARTS(STR(?s), "{PREFIX}Category:"))
    }} LIMIT {LIMIT}
    """
    result = []
    for row in sparql(query):
        source = row["s"]["value"].replace(PREFIX, "")
        relation = row["p"]["value"].split("/")[-1]
        target = row["o"]["value"].replace(PREFIX, "")
        result.append((source,relation,target))
    return result

def search(text):
    # szuka haseł, w których etykiecie sa wpisane szukane słowa
    words = re.sub(r"\W+", " ",text).split() # Zostawia tylko litery i cyfry
    if not words:
        return []
    
    expression = " AND ".join("'" + word + "'" for word in words)
    
    query = f"""
    SELECT ?s ?l WHERE {{
      ?s rdfs:label ?l .
      ?l bif:contains "{expression}" .
      FILTER(lang(?l) = "en")
      FILTER(STRSTARTS(STR(?s), "{PREFIX}"))
      FILTER(!STRSTARTS(STR(?s), "{PREFIX}Category:"))
    }} ORDER BY STRLEN(STR(?l)) LIMIT 10
    """
    found = []
    for row in sparql(query):
        name = row["s"]["value"].replace(PREFIX,"")
        label = row["l"]["value"]
        found.append({"id": name, "label": label})
    return found



if __name__ == "__main__":
    result = search("beatles")
    print(len(result), "wyników")
    for item in result:
        print(item)