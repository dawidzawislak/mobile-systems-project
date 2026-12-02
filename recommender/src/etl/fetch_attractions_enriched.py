"""
Pobiera wszystkie miejsca w Krakowie z Geoapify Places API, wzbogaca je i zapisuje
do data/krakow_places_enriched.json.

Skrypt jest wznawialny:
- każda pobrana strona wyników jest od razu dopisywana do RAW_FILE (JSONL),
- po każdej stronie zapisywany jest stan (offset dla każdego zapytania) w STATE_FILE,
- gdy skończy się limit API (HTTP 429/402), skrypt zapisuje stan i kończy działanie;
  ponowne uruchomienie dociąga dane od miejsca, w którym przerwał,
- miejsca już obecne w OUTPUT_FILE nie są ponownie wzbogacane; nowe są doklejane.

Użycie:
    GEOAPIFY_API_KEY=... python fetch_attractions_enriched.py           # start / wznowienie
    GEOAPIFY_API_KEY=... python fetch_attractions_enriched.py --reset   # od zera (bez kasowania OUTPUT_FILE)
    GEOAPIFY_API_KEY=... python fetch_attractions_enriched.py --max-pages 1   # test
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import List, Dict, Optional

import requests

GEOAPIFY_URL = "https://api.geoapify.com/v2/places"
KRAKOW_FILTER = "rect:19.83109029839192,50.12573410110706,20.04664289886501,49.98617978536494"
PAGE_SIZE = 500
REQUEST_DELAY_S = 0.3
ENRICH_BATCH_SIZE = 200  # co tyle wzbogaconych miejsc zapisywany jest plik wynikowy

# Każde zapytanie ma własny offset w pliku stanu. Kategorie atrakcji są pytane osobno:
# zapytanie łączone zwracało niepełne wyniki (442 miejsca, prawie same rzeźby i murale).
QUERIES = {
    "tourism": "tourism",
    "religion": "religion",
    "heritage": "heritage",
    "building_historic": "building.historic",
    "entertainment": "entertainment",
    "leisure": "leisure",
    "natural": "natural",
    "national_park": "national_park",
    "sport": "sport",
    "beach": "beach",
    "catering": "catering",
}

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
OUTPUT_FILE = DATA_DIR / "krakow_places_enriched.json"
RAW_FILE = DATA_DIR / "krakow_places_raw.jsonl"
STATE_FILE = DATA_DIR / "krakow_fetch_state.json"

HTTP_HEADERS = {"User-Agent": "mobile-systems-project-etl/1.0 (student project)"}


class QuotaExceeded(Exception):
    """Limit API wyczerpany - trzeba poczekać i uruchomić skrypt ponownie."""


def _write_json_atomic(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_state() -> Dict:
    if STATE_FILE.exists():
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_state(state: Dict) -> None:
    _write_json_atomic(STATE_FILE, state)


def append_raw_features(features: List[Dict]) -> None:
    with open(RAW_FILE, "a", encoding="utf-8") as f:
        for feature in features:
            f.write(json.dumps(feature, ensure_ascii=False) + "\n")


def load_raw_features() -> List[Dict]:
    """Wczytuje surowe dane z RAW_FILE, deduplikując po place_id."""
    if not RAW_FILE.exists():
        return []
    seen, unique = set(), []
    with open(RAW_FILE, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                feature = json.loads(line)
            except json.JSONDecodeError:
                continue  # urwana ostatnia linia po przerwaniu skryptu
            pid = feature.get("properties", {}).get("place_id")
            if pid and pid not in seen:
                seen.add(pid)
                unique.append(feature)
    return unique


def fetch_page(api_key: str, categories: str, offset: int) -> List[Dict]:
    params = {
        "categories": categories,
        "filter": KRAKOW_FILTER,
        "limit": PAGE_SIZE,
        "offset": offset,
        "apiKey": api_key,
    }
    # 429 bywa też chwilowym limitem na sekundę - kilka prób z rosnącym opóźnieniem,
    # dopiero potem uznajemy, że skończył się dzienny limit.
    for attempt in range(4):
        response = requests.get(GEOAPIFY_URL, params=params, headers=HTTP_HEADERS, timeout=60)
        if response.status_code in (402, 429):
            if attempt < 3:
                time.sleep(5 * (attempt + 1))
                continue
            raise QuotaExceeded(f"HTTP {response.status_code}: {response.text[:200]}")
        response.raise_for_status()
        return response.json().get("features", [])
    return []


def fetch_geoapify_places(api_key: str, max_pages: Optional[int] = None) -> bool:
    """
    Pobiera kolejne strony wyników dla każdego zapytania z QUERIES, zaczynając od offsetu
    zapisanego w STATE_FILE. Zwraca True, gdy wszystkie zapytania są kompletne.
    """
    state = load_state()
    pages_fetched = 0

    for label, categories in QUERIES.items():
        query_state = state.setdefault(label, {"categories": categories, "offset": 0, "done": False})

        if query_state.get("categories") != categories:
            print(f"⚠️  Zmieniono kategorie zapytania '{label}' - zaczynam je od nowa")
            query_state.update({"categories": categories, "offset": 0, "done": False})

        if query_state["done"]:
            print(f"✓ {label}: już pobrane (offset {query_state['offset']})")
            continue

        print(f"Pobieranie '{label}' od offsetu {query_state['offset']}...")
        while not query_state["done"]:
            if max_pages is not None and pages_fetched >= max_pages:
                print(f"⏸  Osiągnięto --max-pages={max_pages}, przerywam")
                save_state(state)
                return False

            page = fetch_page(api_key, categories, query_state["offset"])
            append_raw_features(page)

            query_state["offset"] += len(page)
            # Koniec dopiero przy pustej stronie - API potrafi zwrócić niepełną stronę,
            # mimo że są kolejne wyniki (kosztem jednego dodatkowego zapytania na kategorię)
            query_state["done"] = len(page) == 0
            query_state["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            save_state(state)
            pages_fetched += 1

            print(f"  {label}: +{len(page)} (offset {query_state['offset']})")
            time.sleep(REQUEST_DELAY_S)

    return True

def categorize_from_geoapify(categories: List[str]) -> List[str]:
    """Konwertuje kategorie Geoapify na proste kategorie"""
    result_categories = set()
    
    category_mapping = {
        'history': ['heritage', 'historic', 'monument', 'memorial', 'castle', 'ruins'],
        'art': ['museum', 'gallery', 'art', 'artwork'],
        'culture': ['museum', 'gallery', 'theatre', 'cultural'],
        'religion': ['religion', 'place_of_worship', 'church', 'cathedral', 'monastery', 'chapel'],
        'nature': ['natural', 'park', 'garden', 'forest', 'lake', 'river', 'beach'],
        'outdoor': ['park', 'garden', 'viewpoint', 'outdoor', 'sport'],
        'architecture': ['building', 'castle', 'tower', 'bridge', 'historic'],
        'entertainment': ['entertainment', 'nightlife', 'cinema', 'theatre'],
        'food': ['catering', 'restaurant', 'cafe', 'bar', 'food'],
        'shopping': ['commercial', 'shop', 'market'],
        'sport': ['sport', 'leisure', 'activity'],
        'accommodation': ['accommodation', 'hotel', 'hostel']
    }
    
    for category in categories:
        category_lower = category.lower()
        for main_cat, keywords in category_mapping.items():
            if any(keyword in category_lower for keyword in keywords):
                result_categories.add(main_cat)
    
    # Domyślna kategoria
    if not result_categories:
        result_categories.add('attraction')
    
    return sorted(list(result_categories))

def estimate_visit_time_from_categories(categories: List[str], properties: Dict) -> str:
    """Szacuje czas wizyty na podstawie kategorii i typu miejsca"""
    raw = properties.get('datasource', {}).get('raw', {})
    
    # Muzea i galerie
    if any('museum' in cat or 'gallery' in cat for cat in categories):
        return '90-120 min'
    
    # Zamki i pałace
    if any('castle' in cat for cat in categories) or raw.get('historic') == 'castle':
        return '60-90 min'
    
    # Kościoły i katedry
    if any('cathedral' in cat for cat in categories):
        return '30-45 min'
    elif any('church' in cat or 'chapel' in cat for cat in categories):
        return '15-30 min'
    
    # Punkty widokowe
    if any('viewpoint' in cat for cat in categories):
        return '10-20 min'
    
    # Parki i ogrody
    if any('park' in cat or 'garden' in cat for cat in categories):
        return '45-90 min'
    
    # Restauracje i kawiarnie
    if any('restaurant' in cat or 'cafe' in cat for cat in categories):
        return '60-90 min'
    
    # Domyślny czas
    return '30-60 min'

# Rynek Główny - centrum ruchu turystycznego
CITY_CENTER = (50.0617, 19.9373)

# Tagi OSM, które nie świadczą o "zadbaniu" wpisu (adres, metadane)
_NON_INFORMATIVE_TAG_PREFIXES = ('addr:', 'osm_', 'source', 'check_date', 'building', 'level', 'name')


def _distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    from math import radians, sin, cos, asin, sqrt
    dlat, dlng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    return 6371 * 2 * asin(sqrt(a))


def calculate_popularity_score(properties: Dict, lat: Optional[float] = None, lng: Optional[float] = None) -> int:
    """
    Oblicza popularność (1-10) jako sumę punktów z sygnałów dostępnych w OSM/Geoapify.

    Sygnały "renomy" (zabytek, Wikipedia, nazwy w wielu językach) działają głównie dla atrakcji.
    Sygnały ogólne (kompletność wpisu w OSM, bliskość centrum, obecność w social media)
    różnicują też gastronomię, która prawie nigdy nie ma Wikipedii.
    """
    raw = properties.get('datasource', {}).get('raw', {})
    wiki_media = properties.get('wiki_and_media', {})
    categories = properties.get('categories', [])
    points = 0.0

    # --- Renoma ---
    heritage = properties.get('heritage', {})
    if heritage.get('level') == 2:
        points += 3
    elif heritage:
        points += 2

    if wiki_media.get('wikipedia'):
        points += 2
    elif wiki_media.get('wikidata'):
        points += 1

    name_intl = properties.get('name_international', {})
    if len(name_intl) > 10:
        points += 2
    elif len(name_intl) > 3:
        points += 1

    if wiki_media.get('image') or wiki_media.get('wikimedia_commons'):
        points += 0.5

    if any(c.startswith('tourism.sights') for c in categories):
        points += 1

    # --- Kompletność wpisu w OSM (popularne miejsca są lepiej opisane) ---
    informative_tags = [k for k in raw if not k.startswith(_NON_INFORMATIVE_TAG_PREFIXES)]
    if len(informative_tags) >= 15:
        points += 2
    elif len(informative_tags) >= 8:
        points += 1

    if any(k in raw for k in ('contact:instagram', 'contact:facebook', 'contact:tripadvisor')):
        points += 0.5

    # --- Lokalizacja ---
    if lat is not None and lng is not None:
        dist = _distance_km(lat, lng, *CITY_CENTER)
        if dist < 0.8:      # Stare Miasto
            points += 2
        elif dist < 2.0:    # Kazimierz, Podgórze, okolice Plant
            points += 1

    return max(1, min(10, round(4 + points)))

def estimate_price_level(properties: Dict, categories: List[str]) -> Optional[int]:
    """
    Szacuje poziom cenowy (0-4)
    0 = darmowe, 1 = tanie, 2 = średnie, 3 = drogie, 4 = bardzo drogie
    """
    raw = properties.get('datasource', {}).get('raw', {})
    
    # Sprawdź tag fee
    fee = raw.get('fee')
    if fee == 'no':
        return 0
    
    # Kościoły zwykle darmowe (chyba że fee=yes)
    if any('religion' in cat for cat in categories) and not fee:
        return 0
    
    # Parki publiczne zwykle darmowe
    if any('park' in cat for cat in categories) and raw.get('access') == 'yes':
        return 0
    
    # Muzea zwykle płatne
    if any('museum' in cat for cat in categories):
        return 2  # Średni koszt
    
    # Restauracje i kawiarnie
    if any('restaurant' in cat or 'cafe' in cat for cat in categories):
        return 2
    
    # Hotele
    if any('accommodation' in cat for cat in categories):
        return 3
    
    return None  # Nieznany

def transform_to_place_format(features: List[Dict]) -> List[Dict]:
    """
    Przekształca dane z Geoapify API do wymaganego formatu
    """
    places = []
    
    for feature in features:
        properties = feature.get('properties', {})
        geometry = feature.get('geometry', {})
        
        # Podstawowe dane
        name = properties.get('name')
        if not name:
            continue
        
        # Współrzędne
        coordinates = geometry.get('coordinates', [])
        if len(coordinates) < 2:
            continue
        
        lng, lat = coordinates[0], coordinates[1]
        
        # Kategorie
        geoapify_categories = properties.get('categories', [])
        categories = categorize_from_geoapify(geoapify_categories)
        
        # Dane z datasource.raw (OSM)
        raw = properties.get('datasource', {}).get('raw', {})
        
        place = {
            # Podstawowe informacje
            'id': properties.get('place_id'),
            'name': name,
            'name_international': properties.get('name_international', {}),
            'name_other': properties.get('name_other', {}),
            'lat': lat,
            'lng': lng,
            
            # Adres
            'formatted_address': properties.get('formatted'),
            'address_line1': properties.get('address_line1'),
            'address_line2': properties.get('address_line2'),
            'street': properties.get('street'),
            'housenumber': properties.get('housenumber'),
            'postcode': properties.get('postcode'),
            'city': properties.get('city'),
            'district': properties.get('district'),
            'suburb': properties.get('suburb'),
            'country': properties.get('country'),
            'country_code': properties.get('country_code'),
            
            # Kategorie i klasyfikacja
            'categories': categories,
            'geoapify_categories': geoapify_categories,  # Pełna lista kategorii
            
            # Czas i popularność
            'avg_visit_time': estimate_visit_time_from_categories(geoapify_categories, properties),
            'popularity': calculate_popularity_score(properties, lat, lng),
            'local_score': None,  # Będzie uzupełnione przez Wikipedia/Foursquare
            'price_level': estimate_price_level(properties, geoapify_categories),
            
            # Godziny otwarcia
            'opening_hours': properties.get('opening_hours'),
            
            # Kontakt
            'contact': properties.get('contact', {}),
            'phone': properties.get('contact', {}).get('phone'),
            'email': properties.get('contact', {}).get('email'),
            'website': properties.get('website'),
            'website_other': properties.get('website_other', []),
            
            # Udogodnienia
            'facilities': properties.get('facilities', {}),
            'wheelchair_accessible': properties.get('facilities', {}).get('wheelchair'),
            
            # Dziedzictwo i kultura
            'heritage': properties.get('heritage', {}),
            'building': properties.get('building', {}),
            'place_of_worship': properties.get('place_of_worship', {}),
            
            # Wikipedia i media
            'wiki_and_media': properties.get('wiki_and_media', {}),
            'wikipedia': properties.get('wiki_and_media', {}).get('wikipedia'),
            'wikidata': properties.get('wiki_and_media', {}).get('wikidata'),
            'image': properties.get('wiki_and_media', {}).get('image'),
            'wikimedia_commons': properties.get('wiki_and_media', {}).get('wikimedia_commons'),
            
            # Dodatkowe dane z OSM
            'osm_type': raw.get('osm_type'),
            'osm_id': raw.get('osm_id'),
            'description': raw.get('description'),
            
            # Referencje
            'ref_other': properties.get('ref_other', {}),
            
            # Oryginalne dane dla debugowania
            'datasource': properties.get('datasource', {}).get('sourcename'),
        }
        
        places.append(place)
    
    return places

def enrich_with_wikipedia(places: List[Dict]) -> List[Dict]:
    """
    Wzbogaca dane o informacje z Wikipedia i Wikidata (całkowicie darmowe!)
    """
    print("\n🔍 Wzbogacam dane przez Wikipedia i Wikidata...")
    
    enriched_count = 0
    
    for i, place in enumerate(places):
        if (i + 1) % 10 == 0:
            print(f"  Przetworzono {i+1}/{len(places)} miejsc...")
        
        # Jeśli mamy już link do Wikipedii z OSM
        wikipedia_title = None
        if place.get('wikipedia'):
            # Format: "pl:Nazwa artykułu" lub "en:Article name"
            if ':' in place['wikipedia']:
                lang, title = place['wikipedia'].split(':', 1)
                wikipedia_title = title
                wikipedia_lang = lang
            else:
                wikipedia_title = place['wikipedia']
                wikipedia_lang = 'pl'
        
        # Próbuj znaleźć artykuł przez wyszukiwanie (nie dla gastronomii - zbyt wiele fałszywych trafień)
        if not wikipedia_title and 'food' not in place['categories']:
            search_url = "https://pl.wikipedia.org/w/api.php"
            search_params = {
                'action': 'opensearch',
                'search': place['name'] + ' Kraków',
                'limit': 1,
                'namespace': 0,
                'format': 'json'
            }
            
            try:
                response = requests.get(search_url, params=search_params, headers=HTTP_HEADERS, timeout=30)
                response.raise_for_status()
                results = response.json()
                
                if results[1]:  # Jeśli znaleziono wyniki
                    wikipedia_title = results[1][0]
                    wikipedia_lang = 'pl'
            except:
                pass
        
        # Jeśli mamy tytuł, pobierz szczegóły
        if wikipedia_title:
            try:
                # Pobierz dane z Wikipedia
                wiki_url = f"https://{wikipedia_lang}.wikipedia.org/w/api.php"
                wiki_params = {
                    'action': 'query',
                    'titles': wikipedia_title,
                    'prop': 'extracts|pageviews|categories|info',
                    'exintro': True,
                    'explaintext': True,
                    'inprop': 'url',
                    'format': 'json'
                }
                
                response = requests.get(wiki_url, params=wiki_params, headers=HTTP_HEADERS, timeout=30)
                response.raise_for_status()
                data = response.json()
                
                pages = data.get('query', {}).get('pages', {})
                if pages:
                    page = list(pages.values())[0]
                    
                    # Dodaj opis
                    if page.get('extract'):
                        place['description'] = page['extract'][:500]  # Pierwsze 500 znaków
                    
                    # Popularność na podstawie wyświetleń
                    pageviews = page.get('pageviews', {})
                    if pageviews:
                        avg_views = sum(v for v in pageviews.values() if v) / len(pageviews)
                        # Konwersja wyświetleń na skalę 1-10 (tylko podnosi wynik, nigdy nie obniża)
                        if avg_views > 1000:
                            views_score = 10
                        elif avg_views > 500:
                            views_score = 9
                        elif avg_views > 200:
                            views_score = 8
                        elif avg_views > 100:
                            views_score = 7
                        else:
                            views_score = 6
                        place['popularity'] = max(views_score, place['popularity'])
                    
                    # Ocena na podstawie popularności i kategorii
                    categories = page.get('categories', [])
                    category_names = [cat.get('title', '') for cat in categories]
                    
                    # Jeśli jest w kategorii zabytków/UNESCO -> wyższa ocena
                    if any('UNESCO' in cat or 'Zabytek' in cat or 'Monument' in cat for cat in category_names):
                        place['local_score'] = 4.8
                        place['popularity'] = min(10, place['popularity'] + 1)
                    elif any('Muzeum' in cat or 'Museum' in cat for cat in category_names):
                        place['local_score'] = 4.5
                    else:
                        place['local_score'] = 4.2
                    
                    # URL do Wikipedii
                    if page.get('fullurl'):
                        place['wikipedia_url'] = page['fullurl']
                    
                    enriched_count += 1
                
                time.sleep(0.1)  # Delikatne opóźnienie dla Wikipedia
                
            except Exception as e:
                continue
    
    print(f"  ✅ Wzbogacono {enriched_count}/{len(places)} miejsc danymi z Wikipedii\n")
    return places

def enrich_with_foursquare(places: List[Dict], api_key: Optional[str] = None) -> List[Dict]:
    """
    Wzbogaca dane o informacje z Foursquare Places API (darmowe!)
    API Key można zdobyć za darmo na: https://foursquare.com/developers/signup
    """
    if not api_key:
        print("\n⚠️  Brak klucza Foursquare API - pomijam wzbogacanie")
        print("💡 Aby wzbogacić dane oceną i popularnością (za darmo!):")
        print("1. Zarejestruj się: https://foursquare.com/developers/signup")
        print("2. Utwórz aplikację i skopiuj klucz API")
        print("3. W skrypcie ustaw: FOURSQUARE_API_KEY = 'twoj_klucz'\n")
        return places
    
    print("\n🔍 Wzbogacam dane przez Foursquare...")
    
    base_url = "https://api.foursquare.com/v3/places/search"
    headers = {
        'Authorization': api_key,
        'Accept': 'application/json'
    }
    
    enriched_count = 0
    
    for i, place in enumerate(places):
        if (i + 1) % 10 == 0:
            print(f"  Przetworzono {i+1}/{len(places)} miejsc...")
        
        params = {
            'll': f"{place['lat']},{place['lng']}",
            'radius': 50,  # 50 metrów
            'query': place['name'],
            'limit': 1
        }
        
        try:
            response = requests.get(base_url, params=params, headers=headers)
            response.raise_for_status()
            data = response.json()
            
            if data.get('results'):
                result = data['results'][0]
                
                # Ocena i popularność
                if result.get('rating'):
                    place['local_score'] = round(result['rating'] / 2, 1)  # Foursquare 0-10 -> 0-5
                
                if result.get('popularity'):
                    place['popularity'] = min(10, int(result['popularity'] * 10))
                
                # Kategorie
                if result.get('categories'):
                    for cat in result['categories']:
                        cat_name = cat.get('name', '').lower()
                        if 'museum' in cat_name and 'art' not in place['categories']:
                            place['categories'].append('art')
                        elif 'church' in cat_name and 'religion' not in place['categories']:
                            place['categories'].append('religion')
                
                enriched_count += 1
            
            time.sleep(0.1)
            
        except Exception as e:
            continue
    
    print(f"  ✅ Wzbogacono {enriched_count}/{len(places)} miejsc danymi z Foursquare\n")
    return places

def enrich_with_nominatim(places: List[Dict]) -> List[Dict]:
    """
    Dodatkowe wzbogacanie danych przez Nominatim (OpenStreetMap) - pomijamy, bo Geoapify już ma te dane
    """
    print("\n✅ Pomijam Nominatim - Geoapify już zawiera dane adresowe z OSM\n")
    return places

def save_places_to_json(places: List[Dict], filename: Optional[Path] = None):
    """Zapisuje miejsca do pliku JSON (atomowo - przerwanie nie uszkodzi pliku)"""
    filename = Path(filename or OUTPUT_FILE)
    _write_json_atomic(filename, places)
    print(f"\n✅ Zapisano {len(places)} miejsc do pliku: {filename}")

def load_existing_places(filename: Optional[Path] = None) -> List[Dict]:
    filename = Path(filename or OUTPUT_FILE)
    if not filename.exists():
        return []
    with open(filename, encoding='utf-8') as f:
        return json.load(f)

def parse_args():
    parser = argparse.ArgumentParser(description="Pobiera i wzbogaca miejsca z Krakowa (wznawialnie).")
    parser.add_argument("--reset", action="store_true",
                        help="Zacznij pobieranie od zera (usuwa stan i surowe dane, NIE usuwa pliku wynikowego)")
    parser.add_argument("--rebuild", action="store_true",
                        help="Przelicz plik wynikowy od nowa z zapisanych surowych danych (np. po zmianie "
                             "wzoru popularity); nie zużywa limitu Geoapify")
    parser.add_argument("--max-pages", type=int, default=None,
                        help="Pobierz maksymalnie N stron w tym uruchomieniu (do testów)")
    return parser.parse_args()

def main():
    args = parse_args()

    api_key = os.environ.get("GEOAPIFY_API_KEY")
    if not api_key:
        sys.exit("Brak zmiennej środowiskowej GEOAPIFY_API_KEY")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if args.reset:
        for path in (STATE_FILE, RAW_FILE):
            path.unlink(missing_ok=True)
        print("🔄 Usunięto stan pobierania i surowe dane")

    # Krok 1: Pobierz dane z Geoapify API (wznawialnie, strona po stronie)
    try:
        complete = fetch_geoapify_places(api_key, max_pages=args.max_pages)
    except QuotaExceeded as e:
        print(f"\n⛔ Wyczerpano limit Geoapify API ({e})")
        print("   Postęp zapisany w:", STATE_FILE)
        print("   Uruchom skrypt ponownie po odnowieniu limitu - zacznie od miejsca przerwania.")
        complete = False

    # Krok 2: Wybierz z surowych danych miejsca, których jeszcze nie ma w pliku wynikowym
    existing = [] if args.rebuild else load_existing_places()
    if args.rebuild:
        print("🔁 --rebuild: plik wynikowy zostanie zbudowany od nowa z surowych danych")
    existing_ids = {p.get('id') for p in existing}
    raw_features = load_raw_features()
    print(f"\nSurowe dane: {len(raw_features)} miejsc, w pliku wynikowym: {len(existing)}")

    places = transform_to_place_format(raw_features)
    new_places = [p for p in places if p['id'] not in existing_ids]
    print(f"Nowych miejsc do wzbogacenia: {len(new_places)}")

    # Krok 3-4: Wzbogacaj partiami i po każdej partii doklejaj do pliku wynikowego,
    # żeby przerwanie (np. Ctrl+C) nie traciło już wykonanej pracy
    places = existing
    for start in range(0, len(new_places), ENRICH_BATCH_SIZE):
        batch = new_places[start:start + ENRICH_BATCH_SIZE]
        print(f"\n📦 Partia {start + 1}-{start + len(batch)} z {len(new_places)}")

        # Krok 3a: Pomiń Nominatim (Geoapify już ma te dane)
        batch = enrich_with_nominatim(batch)

        # Krok 3b: Wzbogać danymi z Wikipedia (całkowicie darmowe!)
        batch = enrich_with_wikipedia(batch)

        # Krok 3c: Opcjonalnie wzbogać o dane z Foursquare API (darmowe, ale wymaga klucza)
        # Ustaw zmienną środowiskową FOURSQUARE_API_KEY
        batch = enrich_with_foursquare(batch, os.environ.get("FOURSQUARE_API_KEY"))

        # Krok 4: Dokleij nowe miejsca i zapisz
        places = places + batch
        save_places_to_json(places)

    if not new_places:
        print("Brak nowych miejsc - plik wynikowy bez zmian")

    if not complete:
        print("\n⏸  Pobieranie niekompletne - uruchom skrypt ponownie, aby dociągnąć resztę.")
        return

    # Statystyki
    print("\n📊 Statystyki:")
    print(f"  Łączna liczba miejsc: {len(places)}")
    
    # Kategorie
    all_categories = {}
    for place in places:
        for cat in place['categories']:
            all_categories[cat] = all_categories.get(cat, 0) + 1
    
    print(f"\n  Kategorie (top 10):")
    for cat, count in sorted(all_categories.items(), key=lambda x: x[1], reverse=True)[:10]:
        print(f"    {cat}: {count}")
    
    # Miejsca z opening hours
    with_hours = sum(1 for p in places if p.get('opening_hours'))
    print(f"\n  Miejsca z godzinami otwarcia: {with_hours}/{len(places)}")
    
    # Miejsca z wheelchair access
    wheelchair = sum(1 for p in places if p.get('wheelchair_accessible'))
    print(f"  Miejsca dostępne dla wózków: {wheelchair}/{len(places)}")
    
    # Wyświetl przykładowe dane
    print("\n📍 Przykładowe miejsca:")
    for place in places[:3]:
        print(f"\n{'='*60}")
        print(f"Nazwa: {place['name']}")
        if place.get('name_international', {}).get('en'):
            print(f"Nazwa EN: {place['name_international']['en']}")
        print(f"Lokalizacja: {place.get('lat', 'N/A')}, {place.get('lng', 'N/A')}")
        if place.get('formatted_address'):
            print(f"Adres: {place['formatted_address']}")
        print(f"Kategorie: {', '.join(place['categories'])}")
        print(f"Kategorie szczegółowe: {len(place.get('geoapify_categories', []))} typów")
        print(f"Czas wizyty: {place['avg_visit_time']}")
        print(f"Popularność: {place['popularity']}/10")
        if place.get('local_score'):
            print(f"Ocena: {place['local_score']}/5")
        if place.get('price_level') is not None:
            price_labels = ['Darmowe', 'Tanie', 'Średnie', 'Drogie', 'Bardzo drogie']
            print(f"Cena: {price_labels[place['price_level']]}")
        if place.get('opening_hours'):
            print(f"Godziny: {place['opening_hours']}")
        if place.get('phone'):
            print(f"Telefon: {place['phone']}")
        if place.get('website'):
            print(f"Strona: {place['website']}")
        if place.get('wheelchair_accessible'):
            print(f"♿ Dostępne dla wózków")
        if place.get('description'):
            print(f"Opis: {place['description'][:150]}...")
    
    print(f"\n{'='*60}")

if __name__ == "__main__":
    main()