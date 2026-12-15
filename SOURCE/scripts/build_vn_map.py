"""Build static/vn-map.json (34 provinces/cities, with Hoàng Sa and Trường Sa) for the chat UI.

Source geometry: Provinces.geojson (post-2025) from https://github.com/nguyenduy1133/Free-GIS-Data
(free for public use with citation). Names and codes come from this project's own
structured_records.jsonl, so the map uses exactly the names the assistant answers with.

    python scripts/build_vn_map.py <Provinces.geojson>
"""
import json
import math
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT.parent / "data/structured_records.jsonl"
OUT = ROOT / "src/vn_assistant/static/vn-map.json"
SCALE = 40.0  # px per degree of longitude
LAT0 = math.radians(15.5)
LON_MIN, LAT_MAX = 102.0, 23.6
TOLERANCE = 0.55  # px, Douglas-Peucker
MIN_RING_PX = 2.2  # rings smaller than this are dropped (coastal islets), except the archipelagos
SOURCE_URL = "https://github.com/nguyenduy1133/Free-GIS-Data"
# The source labels Đồng Tháp's polygon "Lạng Sơn" (Ma 31; the real Lạng Sơn is Ma 11); fix it by its code.
MISLABELLED = {"31": "Đồng Tháp"}


def fold(text):
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(c for c in text if not unicodedata.combining(c)).replace("tp. ", "").strip()


def short_name(name):
    return name.removeprefix("Tỉnh ").removeprefix("Thành phố ")


def system_names():
    """Current province names, and the pre-2025 provinces merged into each (code -> [(short, partial)])."""
    names, merged = {}, {}
    for line in RECORDS.open(encoding="utf-8"):
        record = json.loads(line)
        data = record.get("data", {})
        if data.get("level") != "province":
            continue
        if record["record_type"] == "administrative_snapshot" and data.get("snapshot") == "current":
            names[fold(short_name(data["name"]))] = (data["code"], data["name"], short_name(data["name"]))
        elif record["record_type"] == "administrative_conversion":
            merged.setdefault(data["new_code"], []).append((short_name(data["old_name"]), bool(data["is_partial"])))
    return names, merged


def project(lon, lat):
    return ((lon - LON_MIN) * SCALE * math.cos(LAT0), (LAT_MAX - lat) * SCALE)


def simplify(points, tol):
    if len(points) < 3:
        return points
    (x1, y1), (x2, y2) = points[0], points[-1]
    dx, dy = x2 - x1, y2 - y1
    norm = math.hypot(dx, dy) or 1e-9
    far, index = 0.0, 0
    for i in range(1, len(points) - 1):
        px, py = points[i]
        dist = abs(dy * px - dx * py + x2 * y1 - y2 * x1) / norm if (dx or dy) else math.hypot(px - x1, py - y1)
        if dist > far:
            far, index = dist, i
    if far <= tol:
        return [points[0], points[-1]]
    return simplify(points[: index + 1], tol)[:-1] + simplify(points[index:], tol)


def ring_path(ring):
    pts = simplify([project(*p[:2]) for p in ring], TOLERANCE)
    if len(pts) < 4:
        return None
    return "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts[:-1]) + "Z"


def main(geojson_path):
    names, merged = system_names()
    features = json.loads(Path(geojson_path).read_text(encoding="utf-8"))["features"]
    provinces, islands = [], []
    for feature in features:
        props = feature["properties"]
        label = MISLABELLED.get(props["Ma"], props["TinhThanh"])
        code, name, short = names[fold(label)]
        geom = feature["geometry"]
        polygons = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        parts = []
        for polygon in polygons:
            outer = polygon[0]
            xs, ys = zip(*(project(*p[:2]) for p in outer))
            size = max(max(xs) - min(xs), max(ys) - min(ys))
            lon = sum(p[0] for p in outer) / len(outer)
            lat = sum(p[1] for p in outer) / len(outer)
            group = "Hoàng Sa" if lon > 110.5 and lat > 15 else "Trường Sa" if lon > 110.5 else None
            if group:  # every islet of the archipelagos stays visible, as a dot if it is too small to draw
                cx, cy = project(lon, lat)
                islands.append({"group": group, "province": name, "x": round(cx, 1), "y": round(cy, 1)})
                continue
            if size < MIN_RING_PX:
                continue
            path = ring_path(outer)
            if path:
                parts.append(path)
        provinces.append({
            "code": code, "name": name, "short": short,
            # From the project's conversion records, not the GeoJSON's SapNhap (which is wrong for Ma 31).
            "merged": [m for m, _ in merged[code]],
            "partial": [m for m, partial in merged[code] if partial],
            "d": "".join(parts),
            "_vertices": {(round(p[0], 3), round(p[1], 3)) for polygon in polygons for p in polygon[0]},
        })
    assert len(provinces) == 34 and len({p["code"] for p in provinces}) == 34, "expected 34 distinct provinces"
    # Four stamp inks so that neighbouring provinces (sharing a border) never share a colour.
    neighbours = {p["code"]: {q["code"] for q in provinces if q is not p and len(p["_vertices"] & q["_vertices"]) > 1}
                  for p in provinces}
    ink = {}
    for p in sorted(provinces, key=lambda p: -len(neighbours[p["code"]])):
        ink[p["code"]] = min(set(range(4)) - {ink.get(n) for n in neighbours[p["code"]]})
    for p in provinces:
        p["ink"] = ink[p["code"]]
        del p["_vertices"]
    islands = list({(i["x"], i["y"]): i for i in islands}.values())
    assert {i["group"] for i in islands} == {"Hoàng Sa", "Trường Sa"}, "both archipelagos must be on the map"
    width, height = project(118.4, 7.0)
    OUT.write_text(json.dumps({
        "source": SOURCE_URL,
        "viewBox": f"0 0 {width:.0f} {height:.0f}",
        "provinces": sorted(provinces, key=lambda p: p["code"]),
        "islands": islands,
        "labels": {g: [round(v, 1) for v in project(*pos)] for g, pos in
                   {"Hoàng Sa": (111.9, 17.45), "Trường Sa": (114.3, 11.9), "Biển Đông": (113.2, 14.2)}.items()},
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(OUT, OUT.stat().st_size, "bytes,", len(islands), "island dots")


if __name__ == "__main__":
    main(sys.argv[1])
