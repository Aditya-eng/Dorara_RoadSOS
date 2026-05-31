"""
Nearby Services — ROADSoS
==========================
Locates emergency services near an accident using the Overpass API
(OpenStreetMap). No API key required. Works globally.

Service categories
------------------
  hospital       Hospitals and trauma centres
  police         Police stations
  fire_station   Fire brigades (for extraction / vehicle fire)
  pharmacy       Pharmacies (immediate medical supplies)
  ambulance      Ambulance stations / depots
  towing         Towing, mechanics, auto-repair (for vehicle recovery)

How it works
------------
1. Build an Overpass QL query for a bounding box (lat±radius_km/111)
2. POST to https://overpass-api.de/api/interpreter
3. Parse nodes and ways, compute Haversine distance
4. Sort by distance, attach emergency contact numbers where available
5. Return structured list ready for the frontend

Offline note
------------
For offline mode (no internet) the caller should pass pre-cached results.
The module exposes ``_OFFLINE_STUB`` so tests can inject fake data.

Timeout
-------
Overpass requests are set to 10 seconds. If they time out the module
returns an empty list with ``{"error": "timeout"}`` so the app degrades
gracefully instead of crashing.
"""

import asyncio
import logging
import math
from typing import Any, Dict, List, Optional

import aiohttp

logger = logging.getLogger(__name__)

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
REQUEST_TIMEOUT = 10  # seconds

# OSM amenity/shop tags → our category
_TAG_MAP: Dict[str, str] = {
    "hospital":           "hospital",
    "clinic":             "hospital",
    "doctors":            "hospital",
    "police":             "police",
    "fire_station":       "fire_station",
    "pharmacy":           "pharmacy",
    "ambulance_station":  "ambulance",
    "car_repair":         "towing",
    "vehicle_inspection": "towing",
    "car_parts":          "towing",
}

# User-visible labels and icons per category
_CATEGORY_META: Dict[str, dict] = {
    "hospital":     {"label": "Hospital / Trauma Centre", "icon": "🏥", "priority": 1},
    "ambulance":    {"label": "Ambulance Station",        "icon": "🚑", "priority": 1},
    "police":       {"label": "Police Station",           "icon": "🚔", "priority": 2},
    "fire_station": {"label": "Fire Station",             "icon": "🚒", "priority": 2},
    "pharmacy":     {"label": "Pharmacy",                 "icon": "💊", "priority": 3},
    "towing":       {"label": "Towing / Mechanic",        "icon": "🔧", "priority": 3},
}


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres."""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(lat1))
         * math.cos(math.radians(lat2))
         * math.sin(dlon / 2) ** 2)
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _eta_minutes(distance_km: float, category: str) -> int:
    """Rough ETA estimate based on urban average speeds."""
    speeds = {
        "hospital":     40,   # km/h — ambulance on urban road
        "ambulance":    50,
        "police":       45,
        "fire_station": 45,
        "pharmacy":     25,   # walk / slow drive
        "towing":       35,
    }
    speed = speeds.get(category, 35)
    return max(1, round((distance_km / speed) * 60))


def _build_query(lat: float, lng: float, radius_m: int) -> str:
    """
    Overpass QL query for all relevant amenities within radius.
    Uses ``around`` filter for a circular search area.
    """
    amenities = "|".join(_TAG_MAP.keys())
    return f"""
[out:json][timeout:{REQUEST_TIMEOUT}];
(
  node[amenity~"^({amenities})$"](around:{radius_m},{lat},{lng});
  way [amenity~"^({amenities})$"](around:{radius_m},{lat},{lng});
);
out center tags;
""".strip()


def _parse_element(el: dict, origin_lat: float, origin_lng: float) -> Optional[dict]:
    """Parse a single Overpass element into a service dict."""
    tags = el.get("tags", {})
    amenity = tags.get("amenity", tags.get("shop", ""))
    category = _TAG_MAP.get(amenity)
    if not category:
        return None

    # Coordinates: node → lat/lon directly; way → center
    if el["type"] == "node":
        lat, lng = el.get("lat"), el.get("lon")
    else:
        center = el.get("center", {})
        lat, lng = center.get("lat"), center.get("lon")

    if lat is None or lng is None:
        return None

    dist_km = _haversine_km(origin_lat, origin_lng, lat, lng)
    meta    = _CATEGORY_META[category]

    return {
        "id":           el.get("id"),
        "category":     category,
        "label":        meta["label"],
        "icon":         meta["icon"],
        "priority":     meta["priority"],
        "name":         tags.get("name", tags.get("name:en", "Unnamed")),
        "phone":        tags.get("phone", tags.get("contact:phone")),
        "address":      _fmt_address(tags),
        "lat":          round(lat, 6),
        "lng":          round(lng, 6),
        "distance_km":  round(dist_km, 2),
        "distance_m":   round(dist_km * 1000),
        "eta_minutes":  _eta_minutes(dist_km, category),
        "emergency":    tags.get("emergency"),
        "opening_hours": tags.get("opening_hours"),
    }


def _fmt_address(tags: dict) -> str:
    parts = [
        tags.get("addr:housenumber", ""),
        tags.get("addr:street", ""),
        tags.get("addr:city", ""),
    ]
    return ", ".join(p for p in parts if p) or "Address not available"


class NearbyServices:
    """
    Finds and ranks nearby emergency services via Overpass API.

    Example
    -------
    >>> svc = NearbyServices()
    >>> results = await svc.find(lat=28.6139, lng=77.2090, radius_m=5000)
    >>> results["by_category"]["hospital"][0]["name"]
    'AIIMS Delhi'
    """

    def __init__(self, overpass_url: str = OVERPASS_URL):
        self._url = overpass_url

    async def find(
        self,
        lat: float,
        lng: float,
        radius_m: int = 5000,
        categories: Optional[List[str]] = None,
        max_per_category: int = 5,
    ) -> dict:
        """
        Fetch nearby services from Overpass API.

        Parameters
        ----------
        lat, lng          : Accident location in decimal degrees
        radius_m          : Search radius in metres (default 5 km)
        categories        : Filter to specific categories (None = all)
        max_per_category  : Limit results per category (default 5)

        Returns
        -------
        {
          "all":         [sorted list of all services by distance],
          "by_category": {category: [services]},
          "closest":     {category: service},   # nearest of each type
          "search_radius_m": int,
          "total_found": int,
          "error": str | None,
        }
        """
        query    = _build_query(lat, lng, radius_m)
        elements = await self._fetch(query)

        if elements is None:
            return self._empty(radius_m, "api_unavailable")

        services: List[dict] = []
        for el in elements:
            parsed = _parse_element(el, lat, lng)
            if parsed:
                if categories is None or parsed["category"] in categories:
                    services.append(parsed)

        # Sort by (priority, distance)
        services.sort(key=lambda s: (s["priority"], s["distance_km"]))

        # Group by category, limit per group
        by_cat: Dict[str, List[dict]] = {}
        for s in services:
            cat = s["category"]
            if cat not in by_cat:
                by_cat[cat] = []
            if len(by_cat[cat]) < max_per_category:
                by_cat[cat].append(s)

        closest = {cat: items[0] for cat, items in by_cat.items() if items}

        return {
            "all":              services[:50],
            "by_category":      by_cat,
            "closest":          closest,
            "search_radius_m":  radius_m,
            "total_found":      len(services),
            "error":            None,
        }

    async def find_type(
        self, lat: float, lng: float, category: str, radius_m: int = 5000
    ) -> List[dict]:
        """Convenience wrapper — fetch only one category."""
        result = await self.find(lat, lng, radius_m, categories=[category])
        return result["by_category"].get(category, [])

    # ── Internal ──────────────────────────────────────────────────────────────

    async def _fetch(self, query: str) -> Optional[List[dict]]:
        try:
            timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(self._url, data={"data": query}) as resp:
                    if resp.status != 200:
                        logger.warning("Overpass returned HTTP %s", resp.status)
                        return None
                    data = await resp.json(content_type=None)
                    return data.get("elements", [])
        except asyncio.TimeoutError:
            logger.warning("Overpass API timeout after %ss", REQUEST_TIMEOUT)
            return None
        except Exception as exc:
            logger.error("Overpass fetch error: %s", exc)
            return None

    @staticmethod
    def _empty(radius_m: int, error: str) -> dict:
        return {
            "all": [], "by_category": {}, "closest": {},
            "search_radius_m": radius_m, "total_found": 0, "error": error,
        }

    # ── Sync wrapper for non-async contexts (e.g. tests) ─────────────────────

    def find_sync(self, lat: float, lng: float, radius_m: int = 5000) -> dict:
        """Blocking version of find(). Runs in a new event loop."""
        return asyncio.run(self.find(lat, lng, radius_m))
