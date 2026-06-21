"""Fetch REAL OSM road geometry for the 21 Praharī corridors → frontend/public/corridors.geojson.

For each corridor: query Overpass for major highway ways near its real centroid,
pick the best (name-match boost, else nearest+longest), clip to a segment around the
centroid, emit a LineString. Falls back to a short radial segment if OSM returns nothing
(so all 21 always have geometry). Run online: aisehack python.
"""
from __future__ import annotations
import csv, json, math, time, urllib.request, urllib.parse, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV = os.path.join(ROOT, "ml", "artifacts", "corridors.csv")
OUT = os.path.join(ROOT, "frontend", "public", "corridors.geojson")
OVERPASS = "https://overpass-api.de/api/interpreter"
CITY = (12.9767, 77.5713)  # Bengaluru center (for radial fallback)
CLIP_KM = 1.8
RADIUS_M = 1100


def hav(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def base_token(name: str) -> str:
    n = re.sub(r"\s*\d+$", "", name)                 # drop trailing "1"/"2"
    n = re.sub(r"\(.*?\)", "", n)                     # drop parenthetical
    if n.startswith("ORR"):
        return "outer ring"
    if n.startswith("IRR"):
        return "thanisandra"
    if n.startswith("CBD"):
        return ""                                    # no road name → nearest-major
    return n.strip().lower().replace(" road", "").strip()


def overpass(lat, lon):
    q = (f'[out:json][timeout:25];'
         f'way["highway"~"^(motorway|trunk|primary|secondary|tertiary)$"]'
         f'(around:{RADIUS_M},{lat},{lon});out geom;')
    data = urllib.parse.urlencode({"data": q}).encode()
    req = urllib.request.Request(OVERPASS, data=data,
                                 headers={"User-Agent": "prahari-hackathon/1.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode())


def best_way(ways, centroid, token):
    scored = []
    for w in ways:
        geom = w.get("geometry") or []
        if len(geom) < 2:
            continue
        pts = [(g["lat"], g["lon"]) for g in geom]
        near = min(hav(centroid, p) for p in pts)
        nm = (w.get("tags", {}).get("name", "") or "").lower()
        name_hit = bool(token) and token in nm
        # score: name match first, then proximity, then length
        scored.append((0 if name_hit else 1, round(near, 3), -len(pts), pts))
    if not scored:
        return None
    scored.sort()
    return scored[0][3]


def clip(pts, centroid):
    keep = [p for p in pts if hav(centroid, p) <= CLIP_KM]
    if len(keep) >= 2:
        return keep
    pts2 = sorted(pts, key=lambda p: hav(centroid, p))[:8]
    # preserve original order among the chosen
    chosen = set(map(tuple, pts2))
    return [p for p in pts if tuple(p) in chosen] or pts[:8]


def radial_fallback(centroid):
    lat, lon = centroid
    brng = math.atan2(lon - CITY[1], lat - CITY[0])
    d = 0.012
    return [(lat - d * math.cos(brng), lon - d * math.sin(brng)),
            (lat, lon),
            (lat + d * math.cos(brng), lon + d * math.sin(brng))]


def main():
    rows = list(csv.DictReader(open(CSV)))
    feats = []
    for r in rows:
        cid, name = int(r["corridor_id"]), r["name"]
        cen = (float(r["lat"]), float(r["lon"]))
        token = base_token(name)
        line, src = None, "fallback"
        try:
            res = overpass(*cen)
            pts = best_way(res.get("elements", []), cen, token)
            if pts:
                pts = clip(pts, cen)
                line, src = pts, "osm"
        except Exception as e:  # noqa: BLE001
            print(f"  ! {name}: overpass err {e}")
        if not line:
            line = radial_fallback(cen)
        coords = [[round(lon, 6), round(lat, 6)] for (lat, lon) in line]  # GeoJSON = [lon,lat]
        feats.append({
            "type": "Feature",
            "properties": {"corridor_id": cid, "name": name, "zone": r["zone"], "src": src},
            "geometry": {"type": "LineString", "coordinates": coords},
        })
        print(f"  [{cid:2}] {name:28} {src:8} {len(coords)} pts")
        time.sleep(1.1)  # be nice to Overpass

    fc = {"type": "FeatureCollection", "features": feats}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(fc, open(OUT, "w"), separators=(",", ":"))
    osm = sum(1 for f in feats if f["properties"]["src"] == "osm")
    print(f"\nwrote {OUT}: {len(feats)} features ({osm} real OSM, {len(feats)-osm} fallback)")


if __name__ == "__main__":
    main()
