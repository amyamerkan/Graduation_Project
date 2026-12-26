from __future__ import annotations

import re
from functools import lru_cache
from threading import RLock
from pathlib import Path
from typing import Any

from rdflib import Graph, RDF, URIRef
from rdflib.plugins.sparql import prepareQuery
from .administrative_codes import province_matches
from .address_conversion import ConversionIndex


PLACEHOLDER = re.compile(r"\{\{([a-zA-Z_][a-zA-Z0-9_]*)\}\}")
NAME_PROPERTY = URIRef("https://w3id.org/vn-assistant/ontology#name")
_DISTRICT = URIRef("https://w3id.org/vn-assistant/ontology#District")
_DISTRICT_TYPE = re.compile(r"^(?:quận|huyện|thị xã|thành phố|tp\.?)\s+", re.I)


def _escape_literal(value: Any) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", " ")


def _filter_province_counts(rows: list[dict[str, str]], params: dict[str, Any]) -> list[dict[str, str]]:
    """Filters run before the ranking cut, so "trừ Hà Nội" or "trên 100" never pick from the wrong set."""
    names = params.get("names") or []
    if names:
        # Keep the order the user named the provinces in; unknown names simply match nothing.
        rows = [row for name in names for row in rows if province_matches(name, row["provinceName"])]
    rows = [row for row in rows if not any(province_matches(name, row["provinceName"]) for name in params.get("exclude") or [])]
    if params.get("gt") is not None:
        rows = [row for row in rows if int(row["count"]) > int(params["gt"])]
    if params.get("lt") is not None:
        rows = [row for row in rows if int(row["count"]) < int(params["lt"])]
    top = int(params.get("top") or 0)
    if top and len(rows) > top:
        # Rows arrive ranked; everything tied with the N-th place stays.
        rows = [row for index, row in enumerate(rows) if index < top or row["count"] == rows[top - 1]["count"]]
    return rows


_UNIT_KINDS = {"xã ", "phường ", "đặc khu ", "thị trấn ", "huyện ", "quận ", "thị xã ", "thành phố "}


def _at_reform_date(template: str) -> str:
    """The same count on the catalogue of 01/07/2025: three provinces and 22 communes changed type after that date."""
    dated = 'vn:snapshotDate "2025-07-01"^^<http://www.w3.org/2001/XMLSchema#date>'
    return (template.replace("FILTER(!BOUND(?current) || ?current = true)", f"?unit {dated} .")
            .replace("vn:isCurrentSnapshot true", dated).replace("theo danh mục hiện hành", "tại ngày 01/07/2025, khi sắp xếp có hiệu lực"))


def threshold_label(params):
    return " và ".join(f"{item['threshold']} {item['label']}" for item in [params, *params.get("conditions", [])])


class SparqlService:
    def __init__(self, graph_path: str | Path, query_dir: str | Path):
        self.graph_path = Path(graph_path)
        self.query_dir = Path(query_dir)
        self.graph = Graph()
        self.graph.parse(self.graph_path)
        self._query_lock = RLock()
        self._conversions = None

    @staticmethod
    @lru_cache(maxsize=128)
    def _prepare(query):
        return prepareQuery(query)

    def available_queries(self) -> list[str]:
        return sorted(path.stem for path in self.query_dir.glob("*.rq"))

    def render_query(self, query_name: str, params: dict[str, Any] | None = None) -> str:
        safe_name = Path(query_name).stem
        if safe_name != query_name or not re.fullmatch(r"[A-Za-z0-9_-]+", safe_name):
            raise ValueError("Tên query không hợp lệ")
        path = self.query_dir / f"{safe_name}.rq"
        if not path.is_file():
            raise KeyError(f"Không có query: {safe_name}")
        template = path.read_text(encoding="utf-8")
        params = params or {}
        if query_name == "01_list_provinces":
            params = {"exact_name": "", **params}
        if params.get("snapshot") == "2025":
            template = _at_reform_date(template)
        if query_name in {"11_province_count", "12_legacy_province_count"}:
            only, cities = params.get("province_only") is True, params.get("city_only") is True
            params = {"prefix": "tỉnh " if only else "thành phố " if cities else "",
                      "label": "tỉnh (không tính thành phố)" if only else "thành phố trực thuộc trung ương" if cities else "tỉnh/thành phố"}
        if query_name == "18_unmerged_provinces" and params.get("count_only"):
            prefix, body = template.split("\n", 1)
            template = prefix + '\nSELECT (COUNT(DISTINCT ?unit) AS ?count) ("tỉnh/thành phố không sáp nhập" AS ?type) WHERE { { ' + body + ' } }'
        if query_name == "20_merged_provinces" and "source_count" in params:
            size = int(params["source_count"])
            template = template.replace("COUNT(DISTINCT ?source) > 1", f"COUNT(DISTINCT ?source) > 1 && COUNT(DISTINCT ?source) = {size}")
        if query_name == "20_merged_provinces" and params.get("count_only"):
            # "Bao nhiêu tỉnh bị sáp nhập" counts the old provinces; "bao nhiêu tỉnh mới hình thành" counts their successors.
            new = params.get("side") == "new"
            label = ("tỉnh/thành phố mới hình thành từ sáp nhập nhiều tỉnh" if new else "tỉnh/thành phố cũ đã sáp nhập với tỉnh khác") + " trong đợt sắp xếp năm 2025"
            if "source_count" in params:
                label = label.replace("nhiều tỉnh", f"{int(params['source_count'])} tỉnh")
            prefix, body = template.split("\n", 1)
            template = prefix + f'\nSELECT (COUNT(DISTINCT ?{"newUnit" if new else "oldUnit"}) AS ?count) ("{label}" AS ?type) WHERE {{ {{ ' + body + ' } }'
        if query_name == "21_legacy_unit_count":
            if params.get("class") not in {"HistoricalAdministrativeUnit", "District"}:
                raise ValueError("Lớp đơn vị không hợp lệ")
            params = {**params, "path": "vn:locatedIn" if params["class"] == "District" else "vn:locatedIn/vn:locatedIn", "where": f"thuộc {params['province']}" if params.get("province") else "trên cả nước"}
            if not params.get("province"):
                template = "\n".join(line for line in template.splitlines() if "rovince" not in line or line.startswith(("PREFIX", "#", "SELECT")))
        if "kind" in params and any(k not in {"", *_UNIT_KINDS} for k in params["kind"].split("|")):
            raise ValueError("Loại đơn vị không hợp lệ")
        missing = set(PLACEHOLDER.findall(template)) - set(params)
        if missing:
            raise ValueError(f"Thiếu tham số: {sorted(missing)}")
        def replace(match):
            key = match.group(1)
            value = params[key]
            if key == "limit":
                return str(max(1, min(int(value), 1000)))
            return _escape_literal(value)
        return PLACEHOLDER.sub(replace, template)

    def execute(self, query_name: str, params: dict[str, Any] | None = None) -> list[dict[str, str]]:
        if query_name == "address_successor":
            with self._query_lock:
                if self._conversions is None:
                    self._conversions = ConversionIndex(self.graph)
                return self._conversions.resolve(params or {})
        # Match province names exactly after accent folding. SPARQL substring
        # matching alone can accept the wrong place or miss unaccented input.
        province = (params or {}).get("province") if query_name == "09_unit_at_time" else None
        query_params = {**params, "province": ""} if province else params
        params = params or {}
        if query_name == "19_ward_count_by_province" and params.get("separate"):
            base = {k: v for k, v in params.items() if k != "separate"}
            return [row for kind in params["separate"]
                    for row in self.execute(query_name, {**base, "kind": kind + " ", "label": kind})]
        for key, variants in (("snapshots", [{"snapshot": s} for s in params.get("snapshots", [])]),
                              ("split", [{"province_only": True}, {"city_only": True}] if params.get("split") else [])):
            if variants:
                base = {k: v for k, v in params.items() if k != key}
                parts = [self.execute(query_name, {**base, **variant}) for variant in variants]
                # The same figures on both dates need one line only.
                same = key == "snapshots" and len({tuple(row["count"] for row in rows) for rows in parts}) == 1
                return parts[0] if same else [row for rows in parts for row in rows]
        ward_of = re.match(r"((?:phường|xã|thị trấn)\s+.+?),?\s+((?:quận|huyện|thị xã|thành phố)\s+.+)", params.get("old_name", ""), re.I) if query_name == "04_merger_history" else None
        if ward_of:
            # "Phường Bến Nghé quận 1": the old district picks the ward, whose name alone may exist in several places.
            rows = [row for row in self.execute("15_district_conversion", {"district": ward_of[2]}) if row["oldName"].casefold() == ward_of[1].casefold()]
            if rows:
                return rows
        if query_name == "15_district_conversion":
            query_params = {**params, "district": self._district_name(params["district"])}
        query = self.render_query(query_name, query_params)
        if query_name in {"08_entity_facts", "04_merger_history", "02_wards_in_province", "10_tourism_in_province", "13_ward_count_in_province", "14_merged_from"} \
                or query_name == "21_legacy_unit_count" and params.get("province"):
            key, variable = {"08_entity_facts": ("keyword", "entity"), "04_merger_history": ("old_name", "oldUnit"),
                             "02_wards_in_province": ("province", "province"), "10_tourism_in_province": ("province", "province"),
                             "13_ward_count_in_province": ("province", "province"), "14_merged_from": ("new_name", "newUnit"),
                             "21_legacy_unit_count": ("province", "province")}[query_name]
            keyword = str((params or {})[key]).replace("\n", " ").replace("\r", " ").lower()
            candidates = {subject for subject, name in self.graph.subject_objects(NAME_PROPERTY)
                          if keyword in str(name).lower()}
            if not candidates:
                return []
            if query_name == "04_merger_history" or (
                query_name == "08_entity_facts" and re.match(r"^(?:phường|xã|đặc khu)\s", keyword)
            ):
                # "Phường V" is also a substring of "Phường Vĩnh Niệm"; when a unit has exactly that name, it is the one asked about.
                exact = {subject for subject in candidates if any(str(name).lower() == keyword for name in self.graph.objects(subject, NAME_PROPERTY))}
                candidates = exact or candidates
            if len(candidates) <= 1000 and all(isinstance(subject, URIRef) for subject in candidates):
                values = " VALUES ?" + variable + " { " + " ".join(subject.n3() for subject in sorted(candidates, key=str)) + " } "
                query = re.sub(r"(WHERE\s*\{)", lambda match: match.group(1) + values, query, count=1, flags=re.IGNORECASE)
        with self._query_lock:
            result = self.graph.query(self._prepare(query))
            rows = [{str(name): str(value) for name, value in row.asdict().items() if value is not None} for row in result]
        if query_name == "17_ward_count_extreme" and rows:
            rows = [row for row in rows if row["count"] == rows[0]["count"]]
        if query_name == "19_ward_count_by_province":
            populated = bool(rows)
            rows = _filter_province_counts(rows, params)
            for condition in params.get("conditions", []):
                matches = {r["provinceName"]: r for r in self.execute(query_name, {**condition, "filter_only": True})}
                rows = [r for r in rows if r["provinceName"] in matches]
                for row in rows:
                    row["type"] += f" (có {matches[row['provinceName']]['count']} {condition['label']})"
            if populated and not rows and params.get("threshold") and not params.get("filter_only"):
                return [{"count": "0", "type": f"tỉnh/thành có {threshold_label(params)} theo danh mục hiện hành"}]
        if query_name == "20_merged_provinces":
            if params.get("both"):
                rows.extend(self.execute("18_unmerged_provinces", {"count_only": True}))
            elif not params.get("count_only"):
                partners = {}
                for row in rows:
                    partners.setdefault(row["newUnit"], set()).add(row["oldName"])
                for row in rows:
                    row["mergedWith"] = ", ".join(sorted(partners[row["newUnit"]] - {row["oldName"]}))
        if province:
            rows = [row for row in rows if province_matches(province, row.get("provinceName") or
                    (row.get("name", "") if row.get("type", "").rsplit("#", 1)[-1] in {"Province", "HistoricalProvince"} else ""))]
        return rows

    def _district_name(self, name: str) -> str:
        """"Huyện Mộc Châu" became "Thị xã Mộc Châu" months before the 2025 reform; people still use the older type."""
        names = {str(value) for unit in self.graph.subjects(RDF.type, _DISTRICT) for value in self.graph.objects(unit, NAME_PROPERTY)}
        if name in names:
            return name
        core = _DISTRICT_TYPE.sub("", name).casefold()
        same = {value for value in names if _DISTRICT_TYPE.sub("", value).casefold() == core}
        return same.pop() if len(same) == 1 else name

    def search_entities(self, keyword: str, limit: int = 10) -> list[dict[str, str]]:
        return self.execute("06_entity_search", {"keyword": keyword, "limit": limit})
