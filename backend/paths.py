from dbpedia import neighbors_out, neighbors_in, LIMIT
MAX_EDGES = 300 # hasła z większą liczbą krawędzi uznajemy za hub
HUBS = set() # huby znalezione po drodze, ich nie rozwijamy

def layer_neighbors(names):
    # sąsiedzi całej warstwy, w obie strony, porcjami po 20 haseł (bez hubów)
    names = [name for name in names if name not in HUBS]
    edges = []
    for i in range(0, len(names), 20):
        chunk = names[i:i + 20]
        edges += fetch_safe(chunk, neighbors_out, 0)
        edges += fetch_safe(chunk, neighbors_in, 2)
    return edges

def fetch_safe(names, fetch, center):
    # wyszukuje połączeń przez sąsiadów a huby omija
    if not names:
        return []
    edges = fetch(names)
    counts = {}
    for edge in edges:
         counts[edge[center]] = counts.get(edge[center], 0) + 1
    
    hubs = [name for name in counts if counts[name] > MAX_EDGES]
    if not hubs:
        if len(edges) >= LIMIT:
            print("Uwaga: odpowiedź ucięta przez LIMIT")
        return edges
    HUBS.update(hubs)
    if len(edges) < LIMIT:
        # odpowiedź jest pełna, wystarczy wyciąć krawędzie hubów
        return [edge for edge in edges if edge[center] not in hubs]
    
    rest = [name for name in names if name not in hubs]
    return fetch_safe(rest, fetch, center)

def build_path(parent, start, goal):
    # idzie do celu od startu po słowniku zaczynającego się od parent
    path = []
    current = goal
    while current != start:
        edge = parent[current]
        path.append(edge)
        source, relation, target = edge
        if source == current:
            current = target
        else:
            current = source
    
    path.reverse()
    return path

def format_path(path, start):
    # zamienia listę krawędzi na czytelny tekst ze strzałkami
    text = start
    current = start
    for source, relation, target in path:
        if source == current:
            text += " -" + relation + "-> " + target
            current = target
        else:
            text += " <-" + relation + "- " + source
            current = source
    return text

def find_path(start, goal, max_depth=3):
    # BFS: Breadth-First Search, przeszukiwanie w szerz, warstwa po
    # warstwie szuka najkrótszeggo łańcucha od startu do końca

    visited = {start} # hasła, które już były
    parent = {} # hasło -> krawedź, którą do niego dotarliśmy
    frontier = [start] # Hasło do rozwinięcia
    
    for depth in range(max_depth):
        print("Warstwa", depth + 1, "-", len(frontier), "haseł do rozwinięcia")
        
        next_frontier = []
        for edge in layer_neighbors(frontier):
            source, relation, target = edge # nowym hasłem jest ten koniec krawędzi,
            # którego nie ma w tej warstwie
            if source in frontier:
                new = target
            else:
                new = source
            if new in visited:
                continue
            visited.add(new)
            parent[new] = edge
            if new == goal:
                return build_path(parent, start, goal)
            next_frontier.append(new)
        frontier = next_frontier
    return None


if __name__ == "__main__":
    for goal in ["Paul_Langevin", "Albert_Einstein"]:
        print("Szukam: Marie_Curie ->", goal)
        path = find_path("Marie_Curie", goal)
        if path is None:
            print("Brak łańcucha w tej głębokości")
        else:
            print(format_path(path, "Marie_Curie"))
        print("Huby:", HUBS)

