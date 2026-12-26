from __future__ import annotations

from time import perf_counter
import re
from typing import Any

from rdflib import Namespace, URIRef

from .router import Classification, QuestionRouter, extract_query_plan
from .address_conversion import parse_conversion
from .administrative_codes import fold_query, province_matches, validate_code_facts
from .evidence import ASKS_ADDRESS, place_core
from .question_normalization import _PREFIX, build_name_index, normalize_question


VN = Namespace("https://w3id.org/vn-assistant/ontology#")
# The KG is the whole answer for these; text search must not fill an empty result with unrelated passages.
# Province lists are left out: "tại Hồ Hoàn Kiếm" reads a place as the province, and text search is then the right answer.
_KG_AUTHORITATIVE = {"address_successor", "13_ward_count_in_province", "01_list_provinces", "04_merger_history", "11_province_count", "12_legacy_province_count", "14_merged_from",
                     "15_district_conversion", "16_ward_count_national", "17_ward_count_extreme", "18_unmerged_provinces",
                     "19_ward_count_by_province", "20_merged_provinces", "21_legacy_unit_count"}
_ASKS_SUCCESSOR = re.compile(r"\b(?:giờ|bây giờ|hiện nay|hiện tại|nay)\s+(?:là|thuộc|gồm)\b|\bthuộc\s+(?:tỉnh|thành phố)\s+nào\b|\bsáp nhập\b|\bsắp xếp\b|\btrở thành\b|\bthành\s+tỉnh\s+nào\b|\bcòn\s+(?:là|tồn tại)\b", re.I)
_ASKS_PROVINCE_CODE = re.compile(r"^(?!.*\b(?:phường|xã|đặc khu|quận|huyện)\b).*\bmã\b(?:\s+(?:số|hành chính|tỉnh|thành phố|của))*.*?(?:là gì|bao nhiêu|là số mấy|số mấy|là mấy)", re.I)
_PROVINCE_LISTS = {"02_wards_in_province", "05_heritage_in_province", "10_tourism_in_province", "13_ward_count_in_province"}
_HERITAGE_TYPES = {"Heritage", "HeritageSite", "WorldHeritage", "IntangibleHeritage", "TangibleHeritage", "Museum"}
_DOMAIN_TYPES = {
    "heritage": _HERITAGE_TYPES,
    "tourism": _HERITAGE_TYPES | {"TourismPlace", "TourismActivity"},
    "administration": {"AdministrativeUnit", "Ward", "Province", "HistoricalProvince", "District", "HistoricalAdministrativeUnit", "AdministrativeProcedure", "Organization"},
    "law": {"LegalDocument", "LegalArticle"},
}


class QuestionProcessor:
    def __init__(self, router: QuestionRouter, kg_service=None, faiss_retriever=None):
        self.router = router
        self.kg_service = kg_service
        self.faiss_retriever = faiss_retriever
        self._name_index = None

    def _names(self):
        graph = getattr(self.kg_service, "graph", None)
        if self._name_index is None and graph is not None:
            try:
                self._name_index = build_name_index(graph)
            except Exception:  # normalization is a convenience; a graph without names must not block answering
                self._name_index = None
        return self._name_index

    def _province_successor(self, name: str) -> tuple[str, str] | None:
        """'Quảng Nam' (gone since 2025) -> ('Tỉnh Quảng Nam', 'Thành phố Đà Nẵng'), from the official conversion record."""
        index = self._names()
        old = index.legacy_provinces.get(fold_query(_PREFIX.sub("", name))) if index else None
        if not old:
            return None
        targets = {row.get("newName") for row in self.kg_service.execute("04_merger_history", {"old_name": old}) if row.get("oldName") == old}
        return (old, targets.pop()) if len(targets) == 1 else None

    def process(self, question: str, top_k: int = 5) -> dict[str, Any]:
        if not isinstance(top_k, int) or isinstance(top_k, bool) or not 1 <= top_k <= 100:
            raise ValueError("top_k phải nằm trong [1, 100]")
        started = perf_counter()
        original = question
        conversion = parse_conversion(question)
        question = normalize_question(question, self._names())
        classification = self.router.classify(question)
        plan = extract_query_plan(classification.question, classification)
        index = self._names()
        kg_plan = plan.get("kg") or {}
        # "Hà Giang có bị sáp nhập không?" means the province unless a ward word is used; a bare name also matches communes.
        params = kg_plan.get("params", {})
        asked = params.get("keyword") or params.get("old_name", "")
        ward_word = re.match(r"(?:xã|phường|thị trấn|đặc khu|quận|huyện|thị xã)\s", asked, re.I)
        if index and kg_plan.get("query") in {"08_entity_facts", "04_merger_history"} and classification.domain == "administration" \
                and not ward_word:
            core = fold_query(_PREFIX.sub("", asked))
            old = index.legacy_provinces.get(core)
            # "Đắk Lắk giờ thuộc tỉnh nào?" names a pre-2025 province whose successor kept the name; the conversion record still answers it.
            if not old and _ASKS_SUCCESSOR.search(classification.question):
                old = getattr(index, "historical_provinces", {}).get(core)
            if not old and _ASKS_SUCCESSOR.search(classification.question) and not re.search(r"\b(?:xã|phường|thị trấn|quận|huyện|thị xã|đặc khu|thành phố)\s", classification.question, re.I):
                # "Quê mình ở Nam Định thì bây giờ là tỉnh gì?": the one province that no longer exists is what is asked about.
                folded = " " + re.sub(r"\W+", " ", fold_query(classification.question)) + " "
                gone = [name for name_core, name in index.legacy_provinces.items() if f" {name_core} " in folded]
                old = gone[0] if len(gone) == 1 else None
            if old and old.startswith("Tỉnh") and re.match(r"(?:thành phố|tp\.?)\s", asked, re.I):
                # "Thành phố Hải Dương" is the district-level city abolished in 2025, not Tỉnh Hải Dương; where its wards went answers it.
                plan["kg_fallback"] = kg_plan
                plan["kg"] = {"query": "15_district_conversion", "params": {"district": "Thành phố " + _PREFIX.sub("", asked).strip()}}
            elif old:
                # "Bình Dương giờ thuộc tỉnh nào?" names a province that no longer exists; its conversion record is the answer.
                plan["kg"] = {"query": "04_merger_history", "params": {"old_name": old}}
                plan.pop("kg_fallback", None)
        # "Thành phố Vinh bây giờ thuộc phường nào?": a city below province level, abolished in 2025 like the other districts.
        kg_plan = plan.get("kg") or {}
        asked = kg_plan.get("params", {}).get("keyword") or kg_plan.get("params", {}).get("old_name", "")
        if kg_plan.get("query") == "02_wards_in_province" and re.match(r"(?:thành phố|tp\.?)\s", classification.question, re.I):
            asked = "Thành phố " + _PREFIX.sub("", kg_plan["params"]["province"])  # "Thành phố Hải Dương gồm những phường nào?"
        city = re.match(r"(?:thành phố|tp\.?)\s+(.+)", asked, re.I)
        if index and city and kg_plan["query"] in {"08_entity_facts", "04_merger_history", "02_wards_in_province"} and fold_query(city[1]) not in index.provinces \
                and (classification.domain == "administration" or _ASKS_SUCCESSOR.search(classification.question)):
            district = {"query": "15_district_conversion", "params": {"district": "Thành phố " + city[1].strip()}}
            if self.kg_service.execute(district["query"], district["params"]):
                plan.update(route="kg", kg=district)
                plan.pop("kg_fallback", None)
        # The map already supplies a unique current province. Resolve its exact name without an LLM.
        named_code = re.fullmatch(r"(.+?) có mã hành chính là gì[?!.]*", classification.question, re.I)
        if index and named_code and not plan.get("constraints", {}).get("unsupported"):
            name = index.provinces.get(fold_query(_PREFIX.sub("", named_code[1])))
        elif index and _ASKS_PROVINCE_CODE.search(classification.question) and not plan.get("constraints", {}).get("unsupported") \
                and (plan.get("kg") or {}).get("query") in {None, "08_entity_facts", "01_list_provinces"}:
            # "Mã tỉnh của Huế là gì?", "Đà Nẵng mã bao nhiêu?": exactly one current province named, no ward words.
            # Leftmost-longest match, so "Lạng Sơn là gì" is not also read as "Sơn La".
            names = "|".join(sorted(map(re.escape, index.provinces), key=len, reverse=True))
            folded = re.sub(r"\W+", " ", fold_query(classification.question))
            hits = {index.provinces[core] for core in re.findall(rf"(?<!\w)(?:{names})(?!\w)", folded)}
            name = hits.pop() if len(hits) == 1 else None
        else:
            name = None
        if name:
            plan.update(route="kg", kg={"query": "01_list_provinces", "params": {"exact_name": name}}, rag=None)
            plan.pop("kg_fallback", None)
        match_places = getattr(self.router, "match_tourism_places", lambda question: [])
        named_places = match_places(classification.question) if classification.domain == "tourism" else []
        if len(named_places) == 1 and (plan.get("kg") or {}).get("query") == "08_entity_facts":
            plan["kg"]["params"]["keyword"] = named_places[0]
        elif len(named_places) == 1 and plan.get("recognition_of"):
            plan["recognition_of"] = named_places[0]
        elif (index and not named_places and classification.domain == "tourism" and (plan.get("kg") or {}).get("query") in {None, "08_entity_facts"}
              and re.search(r"\b(?:những đâu|có gì|gợi ý|điểm (?:du lịch|tham quan|đến)|nên (?:đi|tham quan|ghé))\b", classification.question.lower())):
            # "Đi Ninh Bình nên tham quan những đâu?" names the province without "ở/tại", which the router needs to see it.
            folded = " " + re.sub(r"\W+", " ", fold_query(classification.question)) + " "
            hits = [name for table in (index.provinces, index.legacy_provinces) for core, name in table.items() if f" {core} " in folded]
            if len(hits) == 1:
                plan["kg"] = {"query": "10_tourism_in_province", "params": {"province": hits[0], "limit": 30}}
                plan["route"] = "kg"
                plan.pop("kg_fallback", None)
        if conversion:
            classification = Classification(original, "kg", "administration", 1, 1, "address_hierarchy")
            plan = {"route": "kg", "kg": {"query": "address_successor", "params": conversion},
                    "rag": None, "constraints": {"unsupported": []}}
        if plan["rag"]:
            plan["rag"]["top_k"] = top_k
        timings = {"classification": (perf_counter() - started) * 1000, "kg": 0.0, "rag": 0.0}
        kg_results: list[dict[str, Any]] = []
        rag_results: list[dict[str, Any]] = []
        warnings: list[str] = list(plan.get("warnings", []))
        physical_filters: dict[str, Any] = {"domain": classification.domain, "doc_ids": None, "entity_terms": None}

        allow_retrieval = not plan["constraints"]["unsupported"] and plan.get("scope") != "out_of_scope" and not plan.get("clarification")
        if plan["kg"] and allow_retrieval:
            kg_started = perf_counter()
            if self.kg_service:
                try:
                    kg_results = self.kg_service.execute(plan["kg"]["query"], plan["kg"]["params"])
                    if not kg_results and conversion:
                        plan["clarification"] = ("Mình chưa xác định được một đơn vị mới duy nhất. "
                            "Bạn kiểm tra tên xã, huyện và tỉnh trước sắp xếp, hoặc cung cấp thêm thông tin địa bàn nhé.")
                    fallback = plan.pop("kg_fallback", None)
                    if not kg_results and fallback:
                        # The answer step re-runs plan["kg"] to re-confirm evidence, so a fallback that found rows replaces it;
                        # one that found nothing leaves the original lookup, whose empty result may still be answered from text.
                        kg_results = self.kg_service.execute(fallback["query"], fallback["params"])
                        if kg_results:
                            plan["kg"] = fallback
                    if not kg_results and plan["kg"]["query"] == "08_entity_facts" and ASKS_ADDRESS.search(classification.question):
                        # "Hồ Ba Bể ở đâu?": the corpus records that place as "Vườn Quốc Gia Ba Bể".
                        core = place_core(plan["kg"]["params"]["keyword"])
                        names = {row["name"] for row in self.kg_service.execute("08_entity_facts", {"keyword": core, "limit": 50})
                                 if str(row.get("type", "")).endswith("#TourismPlace") and place_core(row["name"]) == core}
                        if len(names) == 1:
                            plan["kg"]["params"]["keyword"] = names.pop()
                            kg_results = self.kg_service.execute(plan["kg"]["query"], plan["kg"]["params"])
                    if not kg_results and plan["kg"]["query"] in _PROVINCE_LISTS:
                        moved = self._province_successor(plan["kg"]["params"]["province"])
                        if moved:
                            plan["kg"]["params"]["province"] = moved[1]
                            plan["notes"] = [f"{moved[0]} đã nhập vào {moved[1]} từ năm 2025, nên mình trả lời theo {moved[1]}."]
                            kg_results = self.kg_service.execute(plan["kg"]["query"], plan["kg"]["params"])
                    if plan["kg"]["query"] == "19_ward_count_by_province":
                        # A province merged in 2025 has no count of its own; name its successor instead of reporting it as unknown.
                        for name in plan["kg"]["params"].get("names", []):
                            if any(province_matches(name, row.get("provinceName", "")) for row in kg_results):
                                continue
                            moved = self._province_successor(name)
                            if moved:
                                plan.setdefault("legacy_names", {})[name] = moved[1]
                                plan.setdefault("notes", []).append(
                                    f"{moved[0]} đã được sắp xếp vào {moved[1]} từ năm 2025 nên không còn số liệu riêng; bạn có thể hỏi số liệu của {moved[1]}.")
                    if plan["kg"]["query"] in {"03_unit_by_code", "09_unit_at_time"}:
                        accepted = [row for row in kg_results if not validate_code_facts(row, plan["kg"]["params"])]
                        if len(accepted) != len(kg_results):
                            warnings.append("invalid_code_evidence: Đã loại bản ghi không xác nhận đủ mã, loại đơn vị hoặc điều kiện tra cứu.")
                        kg_results = accepted
                    if plan["kg"]["query"] == "08_entity_facts":
                        allowed_types = {str(VN[name]) for name in _DOMAIN_TYPES.get(classification.domain, set())}
                        rejected_types = [row for row in kg_results if row.get("type") and str(row["type"]) not in allowed_types]
                        unresolved_types = [row for row in kg_results if not row.get("type")]
                        kg_results = self.filter_kg_rows(kg_results, classification.domain, plan["kg"]["query"])
                        if rejected_types:
                            warnings.append("domain_scope_mismatch: Loại thực thể KG không khớp miền câu hỏi; đã loại khỏi minh chứng.")
                        if unresolved_types:
                            warnings.append("domain_scope_unresolved: Kết quả KG thiếu loại thực thể; chưa đủ căn cứ để xác nhận miền.")
                    kg_results = [self._attach_provenance(row) for row in kg_results]
                except Exception as exc:
                    warnings.append(f"KG query failed: {type(exc).__name__}: {exc}")
            else:
                warnings.append("KG chưa được nạp")
            timings["kg"] = (perf_counter() - kg_started) * 1000

        use_rag = allow_retrieval and (plan["rag"] is not None or (plan["kg"] is not None and not kg_results))
        if plan.get("administrative_code", {}).get("status") in {"lookup", "clarify"}:
            use_rag = False
        if plan["kg"] and plan["kg"]["query"] in {"03_unit_by_code", "09_unit_at_time"}:
            use_rag = False
        if plan["kg"] and plan["kg"]["query"] in _KG_AUTHORITATIVE and not kg_results:
            use_rag = False
        if use_rag:
            rag_started = perf_counter()
            if self.faiss_retriever:
                try:
                    kwargs: dict[str, Any] = {"top_k": top_k, "domain": classification.domain}
                    if classification.domain == "tourism" and named_places:
                        kwargs["entity_terms"] = named_places
                        kwargs["top_k"] = max(top_k, 20)
                        physical_filters["entity_terms"] = named_places
                    named = re.search(r"\b(?:Ca trù|Mỹ Sơn|Hội An|Cố đô Huế|Nhã nhạc)\b", classification.question, re.I)
                    if classification.domain == "heritage" and named and not kg_results:
                        kwargs["entity_terms"] = [named.group(0)]
                        physical_filters["entity_terms"] = kwargs["entity_terms"]
                    if plan["route"] == "hybrid" and kg_results:
                        doc_ids, entity_terms = self._retrieval_scope(kg_results)
                        if doc_ids or entity_terms:
                            physical_filters.update({"doc_ids": doc_ids or None, "entity_terms": entity_terms or None})
                            kwargs.update({"doc_ids": doc_ids or None, "entity_terms": entity_terms or None})
                        else:
                            warnings.append("KG không cung cấp định danh nguồn hoặc tên thực thể để giới hạn ứng viên FAISS.")
                    rag_results = self.faiss_retriever.search(classification.question, **kwargs)
                    if classification.domain == "tourism" and named_places:
                        # A page that only mentions the named place (Vịnh Lan Hạ "like Hạ Long") must not outrank the place itself.
                        titled = [row for row in rag_results if row.get("title") in named_places]
                        rag_results = (titled or rag_results)[:top_k]
                except Exception as exc:
                    warnings.append(f"RAG search failed: {type(exc).__name__}: {exc}")
            else:
                warnings.append("FAISS chưa được lập chỉ mục")
            timings["rag"] = (perf_counter() - rag_started) * 1000

        effective_route = plan["route"]
        if plan["kg"] and not kg_results and rag_results:
            effective_route = "rag_fallback"
        evidence_count = len(kg_results) + len(rag_results)
        status = "ready" if evidence_count else "no_evidence"
        if plan.get("scope") == "out_of_scope":
            status = "out_of_scope"
        elif plan["constraints"]["unsupported"]:
            status = "unsupported_constraints"
        elif plan.get("clarification"):
            status = "needs_clarification"
        elif warnings and evidence_count:
            status = "partial"
        timings["total"] = (perf_counter() - started) * 1000
        return {
            "question": classification.question,
            "classification": classification.to_dict(),
            "plan": plan,
            "effective_route": effective_route,
            "kg_results": kg_results,
            "rag_results": rag_results,
            "evidence_count": evidence_count,
            "warnings": warnings,
            "status": status,
            "physical_filters": physical_filters,
            "timings_ms": {name: round(value, 3) for name, value in timings.items()},
        }

    @staticmethod
    def filter_kg_rows(rows: list[dict[str, Any]], domain: str, query_name: str) -> list[dict[str, Any]]:
        if query_name != "08_entity_facts":
            return rows
        allowed_types = {str(VN[name]) for name in _DOMAIN_TYPES.get(domain, set())}
        return [row for row in rows if row.get("type") and str(row["type"]) in allowed_types]

    def _attach_provenance(self, row: dict[str, Any]) -> dict[str, Any]:
        graph = getattr(self.kg_service, "graph", None)
        if graph is None:
            return row
        record_ids = set(row.get("source_record_ids", []))
        source_names = set(row.get("source_names", []))
        source_urls = set(row.get("source_urls", []))
        for key in ("entity", "ward", "heritage", "oldUnit", "newUnit", "province", "unit"):
            if row.get(key):
                subject = URIRef(str(row[key]))
                record_ids.update(str(value) for value in graph.objects(subject, VN.sourceRecordId))
                source_names.update(str(value) for value in graph.objects(subject, VN.sourceName))
                source_urls.update(str(value) for value in graph.objects(subject, VN.sourceUrl))
        return {**row, "source_record_ids": sorted(record_ids), "source_names": sorted(source_names), "source_urls": sorted(source_urls)}

    @staticmethod
    def _retrieval_scope(rows: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
        doc_ids = set()
        names = {}
        for row in rows:
            doc_ids.update(str(value) for value in row.get("source_record_ids", []) if value)
            for key in ("name", "wardName", "oldName", "newName", "unitName", "provinceName"):
                value = str(row.get(key, "")).strip()
                if value:
                    names.setdefault(value.casefold(), value)
        return sorted(doc_ids), sorted(names.values(), key=str.casefold)
