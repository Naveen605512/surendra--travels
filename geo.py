"""Geocoding, Rajahmundry pickup radius validation, and real-time map road distance calculation."""

import json
import math
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

RAJAHMUNDRY_CENTER = (17.0005, 81.8040)
RAJAHMUNDRY_MAX_PICKUP_KM = 65.0

# Curated Rajahmundry & nearby pickup points (strictly within ~65 km of Rajahmundry)
RAJAHMUNDRY_PICKUPS: List[Dict[str, Any]] = [
    {"name": "Rajahmundry City Center (Main Road)", "lat": 17.0005, "lng": 81.8040},
    {"name": "Rajahmundry Railway Station", "lat": 16.9844, "lng": 81.7834},
    {"name": "Rajahmundry Airport (Madhurapudi - RJA)", "lat": 17.1104, "lng": 81.8182},
    {"name": "Kotipalli Bus Stand, Rajahmundry", "lat": 17.0067, "lng": 81.7736},
    {"name": "Gokavaram Bus Stand, Rajahmundry", "lat": 17.0110, "lng": 81.7765},
    {"name": "Danavaipeta, Rajahmundry", "lat": 17.0082, "lng": 81.7885},
    {"name": "Morampudi Junction, Rajahmundry", "lat": 16.9892, "lng": 81.8042},
    {"name": "Lalacheruvu, Rajahmundry", "lat": 17.0227, "lng": 81.8022},
    {"name": "Diwancheruvu, Rajahmundry", "lat": 17.0394, "lng": 81.8415},
    {"name": "Bommuru, Rajahmundry", "lat": 16.9684, "lng": 81.8035},
    {"name": "Dowleswaram, Rajahmundry", "lat": 16.9424, "lng": 81.7782},
    {"name": "Kadiyam (Nursery Hub)", "lat": 16.9061, "lng": 81.8350},
    {"name": "Rajanagaram", "lat": 17.0785, "lng": 81.8946},
    {"name": "Kovvur", "lat": 17.0156, "lng": 81.7278},
    {"name": "Nidadavole", "lat": 16.9047, "lng": 81.6716},
    {"name": "Mandapeta", "lat": 16.8622, "lng": 81.9288},
    {"name": "Ravulapalem", "lat": 16.7623, "lng": 81.8356},
    {"name": "Ramachandrapuram", "lat": 16.8364, "lng": 82.0297},
    {"name": "Samalkot", "lat": 17.0531, "lng": 82.1763},
    {"name": "Kakinada", "lat": 16.9891, "lng": 82.2475},
    {"name": "Annavaram", "lat": 17.2825, "lng": 82.4017},
    {"name": "Amalapuram", "lat": 16.5787, "lng": 82.0061},
    {"name": "Tanuku", "lat": 16.7544, "lng": 81.6815},
    {"name": "Tadepalligudem", "lat": 16.8146, "lng": 81.5272},
]

# Major destinations across Andhra Pradesh, Telangana & All Over India
INDIA_DESTINATIONS: Dict[str, Tuple[float, float]] = {
    "Maredumilli Forest & Waterfalls": (17.5993, 81.7133),
    "Papi Kondalu (Pattiseema / Polavaram)": (17.2530, 81.6225),
    "Annavaram Satyanarayana Swamy Temple": (17.2825, 82.4017),
    "Kakinada Beach & Coringa": (16.9891, 82.2475),
    "Konaseema & Amalapuram": (16.5787, 82.0061),
    "Bhadrachalam Temple": (17.6688, 80.8936),
    "Visakhapatnam (Vizag)": (17.6868, 83.2185),
    "Araku Valley": (18.3273, 82.8775),
    "Vijayawada (Kanaka Durga Temple)": (16.5062, 80.6480),
    "Amaravati": (16.5730, 80.3575),
    "Guntur": (16.3067, 80.4365),
    "Tirupati (Tirumala Balaji)": (13.6288, 79.4192),
    "Srisailam Mallikarjuna Temple": (16.0736, 78.8687),
    "Simhachalam Temple": (17.7664, 83.2505),
    "Hyderabad": (17.3850, 78.4867),
    "Hyderabad RGIA Airport": (17.2403, 78.4294),
    "Warangal": (17.9689, 79.5941),
    "Bengaluru": (12.9716, 77.5946),
    "Mysuru": (12.2958, 76.6394),
    "Ooty": (11.4102, 76.6950),
    "Coorg": (12.3375, 75.8069),
    "Chennai": (13.0827, 80.2707),
    "Mahabalipuram": (12.6208, 80.1945),
    "Pondicherry": (11.9416, 79.8083),
    "Madurai": (9.9252, 78.1198),
    "Rameswaram": (9.2876, 79.3129),
    "Kanyakumari": (8.0883, 77.5385),
    "Kochi": (9.9312, 76.2673),
    "Munnar": (10.0889, 77.0595),
    "Alleppey": (9.4981, 76.3388),
    "Goa": (15.2993, 74.1240),
    "Mumbai": (19.0760, 72.8777),
    "Pune": (18.5204, 73.8567),
    "Shirdi": (19.7645, 74.4762),
    "Bhubaneswar": (20.2961, 85.8245),
    "Puri Jagannath Temple": (19.8135, 85.8312),
    "Kolkata": (22.5726, 88.3639),
    "Varanasi (Kashi)": (25.3176, 82.9739),
    "Ayodhya": (26.7922, 82.1998),
    "New Delhi": (28.6139, 77.2090),
    "Agra (Taj Mahal)": (27.1751, 78.0421),
    "Jaipur": (26.9124, 75.7873),
    "Udaipur": (24.5854, 73.7125),
    "Shimla": (31.1048, 77.1734),
    "Manali": (32.2432, 77.1892),
    "Srinagar": (34.0837, 74.7973),
}

ALL_KNOWN_COORDS: Dict[str, Tuple[float, float]] = {
    **{p["name"]: (p["lat"], p["lng"]) for p in RAJAHMUNDRY_PICKUPS},
    **INDIA_DESTINATIONS,
}
# Friendly short aliases
ALL_KNOWN_COORDS.update({
    "Rajahmundry": (17.0005, 81.8040),
    "Rajahmundry Airport": (17.1104, 81.8182),
    "Madhurapudi": (17.1104, 81.8182),
    "Vizag": (17.6868, 83.2185),
    "Vijayawada": (16.5062, 80.6480),
    "Tirupati": (13.6288, 79.4192),
    "Srisailam": (16.0736, 78.8687),
    "Maredumilli": (17.5993, 81.7133),
    "Papi Kondalu": (17.2530, 81.6225),
    "Bhadrachalam": (17.6688, 80.8936),
    "Agra": (27.1751, 78.0421),
    "Delhi": (28.6139, 77.2090),
    "Varanasi": (25.3176, 82.9739),
    "Puri": (19.8135, 85.8312),
})


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def is_near_rajahmundry(lat: float, lng: float) -> Tuple[bool, float]:
    dist = haversine_km(RAJAHMUNDRY_CENTER[0], RAJAHMUNDRY_CENTER[1], lat, lng)
    return dist <= RAJAHMUNDRY_MAX_PICKUP_KM, round(dist, 1)


def _match_local_place(name: str) -> Optional[Tuple[float, float, str]]:
    clean = (name or "").strip().lower()
    if not clean:
        return None
    for k, coords in ALL_KNOWN_COORDS.items():
        if k.lower() == clean:
            return coords[0], coords[1], k
    for k, coords in ALL_KNOWN_COORDS.items():
        kl = k.lower()
        if clean in kl or kl in clean:
            return coords[0], coords[1], k
    return None


def _geocode_nominatim(query: str) -> Optional[Tuple[float, float, str]]:
    if not (query or "").strip():
        return None
    try:
        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({
            "q": f"{query}, India",
            "format": "json",
            "limit": 1,
            "countrycodes": "in",
        })
        req = urllib.request.Request(url, headers={"User-Agent": "SurendraToursAndTravels/1.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            items = json.loads(resp.read().decode("utf-8"))
        if items:
            return float(items[0]["lat"]), float(items[0]["lon"]), items[0].get("display_name", query)
    except Exception:
        pass
    return None


def resolve_place(name: str, lat: Optional[float] = None, lng: Optional[float] = None) -> Optional[Dict[str, Any]]:
    if lat is not None and lng is not None:
        try:
            return {"lat": float(lat), "lng": float(lng), "label": name or f"{float(lat):.4f}, {float(lng):.4f}"}
        except (TypeError, ValueError):
            pass
    local = _match_local_place(name)
    if local:
        return {"lat": local[0], "lng": local[1], "label": local[2]}
    remote = _geocode_nominatim(name)
    if remote:
        return {"lat": remote[0], "lng": remote[1], "label": remote[2]}
    return None


def _osrm_driving_route(lat1: float, lon1: float, lat2: float, lon2: float) -> Optional[Dict[str, Any]]:
    try:
        url = (
            f"https://router.project-osrm.org/route/v1/driving/"
            f"{lon1:.6f},{lat1:.6f};{lon2:.6f},{lat2:.6f}"
            f"?overview=simplified&geometries=geojson"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "SurendraToursAndTravels/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        routes = data.get("routes") or []
        if routes:
            r0 = routes[0]
            km = round(float(r0["distance"]) / 1000.0, 1)
            dur_min = round(float(r0["duration"]) / 60.0)
            coords_lonlat = r0.get("geometry", {}).get("coordinates") or []
            polyline = [[c[1], c[0]] for c in coords_lonlat]
            return {"distance_km": max(1.0, km), "duration_minutes": dur_min, "polyline": polyline, "source": "osrm_live"}
    except Exception:
        pass
    return None


def compute_route_info(
    pickup_name: str,
    dest_name: str,
    pickup_lat: Optional[float] = None,
    pickup_lng: Optional[float] = None,
    dest_lat: Optional[float] = None,
    dest_lng: Optional[float] = None,
) -> Dict[str, Any]:
    """Resolve coordinates, enforce Rajahmundry-area pickup, and return accurate road km."""
    p = resolve_place(pickup_name, pickup_lat, pickup_lng)
    d = resolve_place(dest_name, dest_lat, dest_lng)

    if not p:
        return {"ok": False, "error": f"Could not locate pickup '{pickup_name}'. Please choose a Rajahmundry / nearby pickup point or click on the map."}

    valid_pickup, dist_from_rjy = is_near_rajahmundry(p["lat"], p["lng"])
    if not valid_pickup:
        return {
            "ok": False,
            "pickup_valid": False,
            "distance_from_rajahmundry_km": dist_from_rjy,
            "error": (
                f"Pickup is only available near Rajahmundry (within {int(RAJAHMUNDRY_MAX_PICKUP_KM)} km). "
                f"Selected pickup is {dist_from_rjy} km away from Rajahmundry."
            ),
        }

    if not d:
        return {"ok": False, "pickup_valid": True, "error": f"Could not locate destination '{dest_name}'. Please pick a destination from the list or click on the map."}

    osrm = _osrm_driving_route(p["lat"], p["lng"], d["lat"], d["lng"])
    if osrm:
        distance_km = osrm["distance_km"]
        duration_minutes = osrm["duration_minutes"]
        polyline = osrm["polyline"]
        source = osrm["source"]
    else:
        straight = haversine_km(p["lat"], p["lng"], d["lat"], d["lng"])
        distance_km = max(2.0, round(straight * 1.24, 1))
        duration_minutes = max(10, round((distance_km / 52.0) * 60))
        polyline = [[p["lat"], p["lng"]], [d["lat"], d["lng"]]]
        source = "road_estimated"

    return {
        "ok": True,
        "pickup_valid": True,
        "distance_from_rajahmundry_km": dist_from_rjy,
        "pickup": p,
        "destination": d,
        "distance_km": distance_km,
        "duration_minutes": duration_minutes,
        "polyline": polyline,
        "source": source,
    }
