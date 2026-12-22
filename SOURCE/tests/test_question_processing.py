from pathlib import Path

import pytest
from rdflib import Graph, Literal, Namespace, URIRef

from vn_assistant.question_processing import QuestionProcessor
from vn_assistant.router import QuestionRouter, extract_query_plan
from vn_assistant.sparql_service import SparqlService


class RecordingKG:
    def __init__(self, rows=None, graph=None):
        self.rows = rows or []
        self.calls = []
        self.graph = graph

    def execute(self, query, params):
        self.calls.append((query, params))
        return self.rows


class RecordingRAG:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.calls = []

    def search(self, question, **kwargs):
        self.calls.append((question, kwargs))
        return self.rows


def test_hybrid_filters_candidates_using_kg_provenance_and_names(tmp_path):
    vn = Namespace("https://w3id.org/vn-assistant/ontology#")
    entity = URIRef("urn:heritage:my-son")
    graph = Graph()
    graph.add((entity, vn.sourceRecordId, Literal("record-1")))
    graph.add((entity, vn.sourceName, Literal("Tài liệu gốc")))
    kg = RecordingKG([{"entity": str(entity), "type": str(vn.HeritageSite), "name": "Mỹ Sơn", "provinceName": "Quảng Nam"}], graph)
    rag = RecordingRAG([{"doc_id": "record-1", "text": "Mỹ Sơn có giá trị văn hóa."}])
    processor = QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg, rag)

    result = processor.process("Mỹ Sơn nằm ở đâu và có giá trị văn hóa gì?", top_k=3)

    assert kg.calls == [("08_entity_facts", {"keyword": "Mỹ Sơn", "limit": 10})]
    assert result["effective_route"] == "hybrid"
    assert result["status"] == "ready"
    assert result["kg_results"][0]["source_record_ids"] == ["record-1"]
    assert result["kg_results"][0]["source_names"] == ["Tài liệu gốc"]
    assert rag.calls[0][1] == {"top_k": 3, "domain": "heritage", "doc_ids": ["record-1"], "entity_terms": ["Mỹ Sơn", "Quảng Nam"]}
    assert result["physical_filters"]["doc_ids"] == ["record-1"]
    assert result["plan"]["rag"]["top_k"] == 3
    assert set(result["timings_ms"]) == {"classification", "kg", "rag", "total"}
    assert all(value >= 0 for value in result["timings_ms"].values())


def test_kg_route_does_not_run_rag_when_facts_exist(tmp_path):
    kg = RecordingKG([{"name": "Phường X", "code": "00070", "type": "https://w3id.org/vn-assistant/ontology#Ward", "provinceName": "Hà Nội"}])
    rag = RecordingRAG([{"text": "unused"}])
    result = QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg, rag).process("Đơn vị có mã 00070 là gì?")

    assert result["classification"]["domain"] == "administration"
    assert kg.calls == [("03_unit_by_code", {"code": "00070"})]
    assert rag.calls == []
    assert result["status"] == "ready"


@pytest.mark.parametrize("question", [
    "Danh sách các phường thuộc Hà Nội trong năm 2020?",
    "Ngày 01/01/2020 phường Long Biên thuộc tỉnh nào?",
    "Di tích nào nằm trong bán kính 5 km quanh Hội An?",
    "Di sản nào gần Hội An nhất?",
    "Mỹ Sơn được công nhận năm nào?",
])
def test_unsupported_constraints_never_execute_current_kg(tmp_path, question):
    kg = RecordingKG([{"name": "Current snapshot result"}])
    rag = RecordingRAG([{"text": "Possible textual evidence"}])
    result = QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg, rag).process(question)

    assert kg.calls == []
    assert rag.calls == []
    assert result["plan"]["kg"] is None
    assert result["plan"]["route"] == "rag"
    assert result["status"] == "unsupported_constraints"
    assert result["warnings"]


def test_empty_code_kg_does_not_fall_back_to_rag(tmp_path):
    kg = RecordingKG()
    rag = RecordingRAG([{"text": "Minh chứng"}])
    result = QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg, rag).process("Phường có mã 99999 là gì?")

    assert result["effective_route"] == "kg"
    assert rag.calls == []
    assert result["physical_filters"]["entity_terms"] is None
    assert result["evidence_count"] == 0


def test_missing_services_report_no_evidence(tmp_path):
    processor = QuestionProcessor(QuestionRouter(tmp_path / "missing"))
    result = processor.process("Phường có mã 99999 là gì?")

    assert result["status"] == "no_evidence"
    assert result["evidence_count"] == 0
    assert result["warnings"] == ["KG chưa được nạp"]


def test_failed_filtered_search_keeps_kg_without_broadening(tmp_path):
    class BrokenRAG:
        def search(self, question, **kwargs):
            raise RuntimeError("search unavailable")

    row = {"name": "Mỹ Sơn", "type": "https://w3id.org/vn-assistant/ontology#HeritageSite"}
    kg = RecordingKG([row])
    result = QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg, BrokenRAG()).process("Mỹ Sơn nằm ở đâu và có giá trị gì?")

    assert result["status"] == "partial"
    assert result["kg_results"] == [row]
    assert result["rag_results"] == []
    assert any("RAG search failed" in warning for warning in result["warnings"])


@pytest.mark.parametrize("top_k", [0, 101, True, 2.5])
def test_top_k_validation_also_applies_to_kg_queries(tmp_path, top_k):
    processor = QuestionProcessor(QuestionRouter(tmp_path / "missing"))
    with pytest.raises(ValueError, match="top_k"):
        processor.process("Phường có mã 00070 là gì?", top_k=top_k)


def test_now_means_the_current_catalogue_with_official_conversion_as_fallback(tmp_path):
    router = QuestionRouter(tmp_path / "missing")
    question = "Phường Long Biên hiện nay thuộc tỉnh nào?"
    plan = extract_query_plan(question, router.classify(question))

    # The entity query only reads the current snapshot, so "hiện nay" adds no unverified time constraint.
    assert plan["kg"] == {"query": "08_entity_facts", "params": {"keyword": "Phường Long Biên", "limit": 10}}
    assert not plan["constraints"]["unsupported"]
    assert plan["kg_fallback"] == {"query": "04_merger_history", "params": {"old_name": "Phường Long Biên"}}


@pytest.mark.parametrize("question", ["Phường Long Biên năm ngoái thuộc tỉnh nào?", "Hiện nay mã 00070 trước ngày 2025-07-01 là gì?"])
def test_other_time_conditions_still_need_verification(tmp_path, question):
    router = QuestionRouter(tmp_path / "missing")
    plan = extract_query_plan(question, router.classify(question))
    assert plan["kg"] is None and plan["constraints"]["unsupported"]


def test_name_gone_from_current_catalogue_uses_official_conversion(tmp_path):
    class GoneKG(RecordingKG):
        def execute(self, query, params):
            self.calls.append((query, params))
            return [] if query == "08_entity_facts" else [{"oldName": "Tỉnh Hà Giang", "newName": "Tỉnh Tuyên Quang"}]

    kg = GoneKG()
    result = QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg).process("Tỉnh Hà Giang hiện nay thuộc tỉnh nào?")
    assert [call[0] for call in kg.calls] == ["08_entity_facts", "04_merger_history"]
    assert result["plan"]["kg"]["query"] == "04_merger_history"  # the answer step re-confirms this query, not the empty one
    assert result["kg_results"][0]["newName"] == "Tỉnh Tuyên Quang"


def test_descriptive_question_uses_text_without_synthetic_kg_subject(tmp_path):
    router = QuestionRouter(tmp_path / "missing")
    question = "Giới thiệu ý nghĩa văn hóa của Mỹ Sơn"
    plan = extract_query_plan(question, router.classify(question))

    assert plan["intent"] == "textual"
    assert plan["route"] == "rag"
    assert plan["kg"] is None


@pytest.mark.parametrize("entity_type", ["https://w3id.org/vn-assistant/ontology#Ward", "https://example.org/ontology#HeritageSite", None])
def test_generic_heritage_lookup_drops_wrong_or_missing_exact_type(tmp_path, entity_type):
    row = {"name": "Xã Mỹ Sơn"}
    if entity_type:
        row["type"] = entity_type
    kg = RecordingKG([row])
    rag = RecordingRAG([{"text": "candidate text"}])
    result = QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg, rag).process("Mỹ Sơn thuộc tỉnh nào và có giá trị gì?")

    assert result["kg_results"] == []
    assert result["effective_route"] == "rag_fallback"
    assert result["physical_filters"]["entity_terms"] == ["Mỹ Sơn"]
    prefix = "domain_scope_mismatch" if entity_type else "domain_scope_unresolved"
    assert any(warning.startswith(prefix) for warning in result["warnings"])


def test_generic_kg_keeps_only_matching_domain_rows_before_hybrid_filter(tmp_path):
    vn = "https://w3id.org/vn-assistant/ontology#"
    kg = RecordingKG([
        {"name": "Xã Mỹ Sơn", "type": vn + "Ward"},
        {"name": "Di tích Mỹ Sơn", "type": vn + "HeritageSite"},
    ])
    rag = RecordingRAG([{"text": "matching text"}])
    result = QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg, rag).process("Mỹ Sơn thuộc tỉnh nào và có giá trị gì?")

    assert result["kg_results"] == [{"name": "Di tích Mỹ Sơn", "type": vn + "HeritageSite"}]
    assert rag.calls[0][1]["entity_terms"] == ["Di tích Mỹ Sơn"]
    assert result["status"] == "partial"


@pytest.mark.parametrize("category", ["loại di sản", "nhóm di sản", "danh mục di sản"])
def test_entity_category_is_not_mistaken_for_geographical_province(tmp_path, category):
    router = QuestionRouter(tmp_path / "missing")
    question = f"Ca trù thuộc {category} nào và có giá trị văn hóa gì?"

    plan = extract_query_plan(question, router.classify(question))

    assert plan["route"] == "hybrid"
    assert plan["kg"] == {"query": "08_entity_facts", "params": {"keyword": "Ca trù", "limit": 10}}


def test_heritage_location_list_keeps_actual_province_template(tmp_path):
    router = QuestionRouter(tmp_path / "missing")
    question = "Danh sách các di sản thuộc tỉnh Bắc Ninh?"

    plan = extract_query_plan(question, router.classify(question))

    assert plan["kg"] == {"query": "05_heritage_in_province", "params": {"province": "Bắc Ninh"}}


def test_province_tourism_listing_uses_kg_even_when_classified_as_rag(tmp_path):
    router = QuestionRouter(tmp_path / "missing")
    question = "Các địa điểm tham quan du lịch tại Tỉnh Phú Thọ?"
    classification = router.classify(question)
    assert classification.route == "rag" and classification.domain == "tourism"
    plan = extract_query_plan(question, classification)

    assert plan["kg"] == {"query": "10_tourism_in_province", "params": {"province": "Phú Thọ", "limit": 30}}
    assert plan["route"] == "hybrid" and plan["rag"]  # FAISS is then limited to the province's places


@pytest.mark.parametrize("question, keyword", [
    ("Quần đảo Hoàng Sa có phải của Việt Nam không?", "Hoàng Sa"),
    ("Đặc khu Trường Sa có mã bao nhiêu?", "Trường Sa"),
])
def test_archipelago_questions_use_administrative_facts(tmp_path, question, keyword):
    router = QuestionRouter(tmp_path / "missing")
    classification = router.classify(question)
    assert classification.domain == "administration"
    plan = extract_query_plan(question, classification)
    if plan["kg"]:
        assert plan["kg"] == {"query": "08_entity_facts", "params": {"keyword": keyword, "limit": 10}}


@pytest.mark.parametrize("question, query", [
    ("Việt Nam có bao nhiêu tỉnh?", "11_province_count"),
    ("Hiện nay cả nước có mấy tỉnh thành?", "11_province_count"),
    ("Trước sáp nhập có bao nhiêu tỉnh?", "12_legacy_province_count"),
    ("Trước khi sắp xếp Việt Nam có bao nhiêu tỉnh thành?", "12_legacy_province_count"),
])
def test_province_count_questions_use_counting_queries(tmp_path, question, query):
    router = QuestionRouter(tmp_path / "missing")
    plan = extract_query_plan(question, router.classify(question))
    assert plan["kg"] == {"query": query, "params": {}}
    assert plan["route"] == "kg"


@pytest.mark.parametrize("question, province, kind, label", [
    ("Hà Nội có bao nhiêu phường?", "Hà Nội", "phường ", "phường"),
    ("Hiện nay tỉnh Nghệ An có mấy xã?", "Nghệ An", "xã ", "xã"),
    ("Số xã của tỉnh Lào Cai là bao nhiêu?", "Lào Cai", "xã ", "xã"),
    ("Thành phố Hồ Chí Minh có bao nhiêu phường, xã?", "Hồ Chí Minh", "phường |xã ", "phường và xã"),
])
def test_ward_count_in_a_province_uses_counting_query(tmp_path, question, province, kind, label):
    router = QuestionRouter(tmp_path / "missing")
    plan = extract_query_plan(question, router.classify(question))
    assert plan["kg"] == {"query": "13_ward_count_in_province", "params": {"province": province, "kind": kind, "label": label}}
    assert plan["route"] == "kg"


def test_ward_count_before_the_merger_is_not_answered_from_the_current_catalogue(tmp_path):
    router = QuestionRouter(tmp_path / "missing")
    question = "Trước sáp nhập Hà Nội có bao nhiêu phường?"
    plan = extract_query_plan(question, router.classify(question))
    assert not plan["kg"] or plan["kg"]["query"] != "13_ward_count_in_province"


def test_tourism_in_a_special_zone_stays_tourism(tmp_path):
    assert QuestionRouter(tmp_path / "missing").classify("Du lịch đặc khu Phú Quốc có gì?").domain == "tourism"


@pytest.mark.parametrize("question, name, level", [
    ("Tỉnh Tuyên Quang được sáp nhập từ những tỉnh nào?", "Tỉnh Tuyên Quang", "province"),
    ("Ninh Bình gồm những tỉnh nào?", "Ninh Bình", "province"),
    ("Tỉnh Ninh Bình mới được hình thành từ tỉnh nào?", "Tỉnh Ninh Bình", "province"),
    ("Những tỉnh nào sáp nhập vào Tuyên Quang?", "Tuyên Quang", "province"),
    ("Phường Hoàn Kiếm được sáp nhập từ những phường nào?", "Phường Hoàn Kiếm", "ward"),
])
def test_merged_from_questions_ask_for_the_old_units(tmp_path, question, name, level):
    router = QuestionRouter(tmp_path / "missing")
    plan = extract_query_plan(question, router.classify(question))
    assert plan["kg"] == {"query": "14_merged_from", "params": {"new_name": name, "old_level": level}}
    assert plan["route"] == "kg"


def test_merged_into_questions_still_ask_for_the_new_unit(tmp_path):
    router = QuestionRouter(tmp_path / "missing")
    question = "Tỉnh Hà Giang sáp nhập vào tỉnh nào?"
    assert extract_query_plan(question, router.classify(question))["kg"]["query"] == "04_merger_history"


@pytest.mark.parametrize("question, keyword", [
    ("Hoàng thành Thăng Long nằm ở đâu?", "Hoàng thành Thăng Long"),
    ("Phường Bến Thành thuộc tỉnh nào?", "Phường Bến Thành"),
])
def test_names_containing_thanh_are_not_cut(tmp_path, question, keyword):
    router = QuestionRouter(tmp_path / "missing")
    assert extract_query_plan(question, router.classify(question))["kg"]["params"]["keyword"] == keyword


def test_the_country_name_is_not_looked_up_as_an_entity(tmp_path):
    router = QuestionRouter(tmp_path / "missing")
    question = "Thủ đô của Việt Nam là gì?"
    assert extract_query_plan(question, router.classify(question))["kg"] is None


@pytest.mark.parametrize("question, query, params", [
    ("Việt Nam có bao nhiêu đặc khu?", "16_ward_count_national", {"kind": "đặc khu ", "label": "đặc khu"}),
    ("Cả nước có bao nhiêu xã?", "16_ward_count_national", {"kind": "xã ", "label": "xã"}),
    ("Tỉnh nào có nhiều xã nhất?", "17_ward_count_extreme", {"kind": "xã ", "label": "xã", "extreme": "nhiều nhất", "sign": 1}),
    ("Tỉnh nào có ít phường nhất?", "17_ward_count_extreme", {"kind": "phường ", "label": "phường", "extreme": "ít nhất", "sign": -1}),
    ("Những tỉnh nào không bị sáp nhập?", "18_unmerged_provinces", {}),
    ("Quận 1 bây giờ là phường nào?", "15_district_conversion", {"district": "Quận 1"}),
    ("Phú Quốc là đặc khu của tỉnh nào?", "08_entity_facts", {"keyword": "Đặc khu Phú Quốc", "limit": 10}),
    ("Sau sắp xếp năm 2025 cả nước có mấy tỉnh?", "11_province_count", {}),
    # "không/chưa" sáp nhập (11 provinces) and "bị/đã" sáp nhập (52 old, 23 new) are opposite questions.
    ("bao nhiêu tỉnh thành chưa được sáp nhập?", "18_unmerged_provinces", {"count_only": True}),
    ("Có bao nhiêu tỉnh không bị sáp nhập?", "18_unmerged_provinces", {"count_only": True}),
    ("Số tỉnh giữ nguyên sau sắp xếp là bao nhiêu?", "18_unmerged_provinces", {"count_only": True}),
    ("Có bao nhiêu tỉnh bị sáp nhập?", "20_merged_provinces", {"side": "old", "count_only": True}),
    ("Có bao nhiêu tỉnh đã được sáp nhập?", "20_merged_provinces", {"side": "old", "count_only": True}),
    ("Có bao nhiêu tỉnh mới được hình thành từ sáp nhập?", "20_merged_provinces", {"side": "new", "count_only": True}),
    ("Những tỉnh nào đã bị sáp nhập?", "20_merged_provinces", {"side": "old"}),
    ("bao nhieu tinh chua duoc sap nhap?", "18_unmerged_provinces", {"count_only": True}),
    ("bao nhieu tinh bi sap nhap?", "20_merged_provinces", {"side": "old", "count_only": True}),
    ("Bao nhiêu tỉnh cũ đã sáp nhập?", "20_merged_provinces", {"side": "old", "count_only": True}),
    ("Trước khi được sáp nhập có bao nhiêu tỉnh?", "12_legacy_province_count", {}),
    ("Trước năm 2025 có bao nhiêu tỉnh?", "12_legacy_province_count", {}),
    ("Hà Tĩnh có bị sáp nhập không?", "04_merger_history", {"old_name": "Hà Tĩnh"}),
    ("Hà Nội hiện có bao nhiêu phường?", "13_ward_count_in_province", {"province": "Hà Nội", "kind": "phường ", "label": "phường"}),
    ("Trên địa bàn tỉnh Nghệ An có bao nhiêu xã?", "13_ward_count_in_province", {"province": "Nghệ An", "kind": "xã ", "label": "xã"}),
    ("Tỉnh không bị sáp nhập có bao nhiêu?", "18_unmerged_provinces", {"count_only": True}),
    ("Có bao nhiêu thành phố trực thuộc trung ương?", "11_province_count", {"city_only": True}),
    ("Cả nước có bao nhiêu tỉnh, không tính thành phố trực thuộc trung ương?", "11_province_count", {"province_only": True}),
])
def test_nationwide_and_ranking_questions_use_kg_queries_not_text_search(tmp_path, question, query, params):
    router = QuestionRouter(tmp_path / "missing")
    plan = extract_query_plan(question, router.classify(question))
    assert plan["kg"] == {"query": query, "params": params} and plan["rag"] is None


@pytest.mark.parametrize("question, query, params", [
    ("Liệt kê 34 tỉnh thành hiện nay", "01_list_provinces", {}),
    ("Các tỉnh thành hiện nay", "01_list_provinces", {}),
    ("Hà Nội có những phường nào?", "02_wards_in_province", {"province": "Hà Nội", "kind": "phường ", "label": "phường"}),
    ("Địa điểm du lịch tâm linh ở Ninh Bình", "10_tourism_in_province", {"province": "Ninh Bình", "limit": 30}),
])
def test_other_list_phrasings_use_the_list_queries(tmp_path, question, query, params):
    router = QuestionRouter(tmp_path / "missing")
    assert extract_query_plan(question, router.classify(question))["kg"] == {"query": query, "params": params}


@pytest.mark.parametrize("question", ["Có bao nhiêu tỉnh ven biển?", "Danh sách các tỉnh miền Bắc", "Có bao nhiêu tỉnh giáp Lào?",
                                      "Hà Nội có bao nhiêu phường ven sông?", "Huế có bao nhiêu xã miền núi?",
                                      "Tỉnh nào ven biển có nhiều xã nhất?"])
def test_nationwide_counts_refuse_a_condition_they_cannot_read(tmp_path, question):
    router = QuestionRouter(tmp_path / "missing")
    plan = extract_query_plan(question, router.classify(question))
    assert plan["kg"] is None and any("điều kiện chưa hỗ trợ" in item for item in plan["constraints"]["unsupported"])


def test_bracketed_province_hint_is_not_part_of_the_unit_name(tmp_path):
    question = "Mã của Xã Sảng Mộc (Tỉnh Thái Nguyên) là gì?"
    assert extract_query_plan(question, QuestionRouter(tmp_path / "missing").classify(question))["kg"]["params"]["keyword"] == "Xã Sảng Mộc"


class _RecordingSparql(SparqlService):
    def execute(self, query_name, params=None):
        self.calls = getattr(self, "calls", []) + [(query_name, params)]
        return super().execute(query_name, params)


_CATALOGUE = """@prefix vn: <https://w3id.org/vn-assistant/ontology#> .
<urn:qn25> a vn:Province ; vn:name "Tỉnh Quảng Ninh" .
<urn:qn> a vn:Province ; vn:isCurrentSnapshot true ; vn:name "Thành phố Quảng Ninh" .
<urn:hl> a vn:Ward ; vn:isCurrentSnapshot true ; vn:name "Phường Hạ Long" ; vn:locatedIn <urn:qn> .
<urn:hp> a vn:Province ; vn:isCurrentSnapshot true ; vn:name "Thành phố Hải Phòng" .
<urn:hd> a vn:HistoricalProvince ; vn:name "Tỉnh Hải Dương" ; vn:reorganizedInto <urn:hp> .
<urn:v> a vn:HistoricalAdministrativeUnit ; vn:name "Phường V" ; vn:reorganizedInto <urn:vt> .
<urn:vt> a vn:Ward ; vn:name "Phường Vị Tân" .
<urn:vn> a vn:HistoricalAdministrativeUnit ; vn:name "Phường Vĩnh Niệm" ; vn:reorganizedInto <urn:ab> .
<urn:ab> a vn:Ward ; vn:name "Phường An Biên" .
"""


def test_catalogue_lookups_read_the_unit_that_was_asked_about(tmp_path):
    graph = tmp_path / "catalogue.ttl"
    graph.write_text(_CATALOGUE, encoding="utf-8")
    kg = _RecordingSparql(graph, Path(__file__).resolve().parents[1] / "queries")
    # The 2025 snapshot still holds "Tỉnh Quảng Ninh", which has no current wards and must not add a second, zero row.
    assert [row["count"] for row in kg.execute("13_ward_count_in_province", {"province": "Quảng Ninh", "kind": "phường ", "label": "phường"})] == ["1"]
    # "Phường V" is a substring of "Phường Vĩnh Niệm"; the unit named exactly so is the one asked about.
    assert [row["newName"] for row in kg.execute("04_merger_history", {"old_name": "Phường V"})] == ["Phường Vị Tân"]
    # "Thành phố Hải Dương" was the district-level city, not Tỉnh Hải Dương.
    QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg).process("Thành phố Hải Dương thuộc tỉnh nào?")
    assert ("15_district_conversion", {"district": "Thành phố Hải Dương"}) in kg.calls
    assert ("04_merger_history", {"old_name": "Tỉnh Hải Dương"}) not in kg.calls


@pytest.mark.parametrize("q,expected", [
    ("Có bao nhiêu tỉnh mới hình thành sau sáp nhập?", "20_merged_provinces"),
    ("Có bao nhiêu tỉnh mới được thành lập sau sáp nhập?", "20_merged_provinces"),
    ("Có bao nhiêu tỉnh mới được tạo ra sau sáp nhập?", "20_merged_provinces"),
    ("Trước khi sáp nhập có bao nhiêu tỉnh không sáp nhập?", "18_unmerged_provinces"),
])
def test_report_merger_wording(tmp_path, q, expected):
    router = QuestionRouter(tmp_path / "missing")
    kg = extract_query_plan(q, router.classify(q))["kg"]
    assert kg["query"] == expected
    assert kg["params"]["count_only"]
    if expected == "20_merged_provinces":
        assert kg["params"]["side"] == "new"
