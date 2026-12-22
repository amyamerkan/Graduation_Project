"""Questions from the review of 22/12/2026: the date asked about, two-part questions, list sizes and recognition years."""
import pytest

from vn_assistant.evidence import _same_place, build_evidence
from vn_assistant.question_normalization import normalize_question
from vn_assistant.question_processing import QuestionProcessor
from vn_assistant.router import Classification, QuestionRouter, extract_query_plan
from vn_assistant.sparql_service import SparqlService

from pathlib import Path

QUERIES = Path(__file__).resolve().parents[1] / "queries"


def plan(question, domain="administration", route="kg"):
    return extract_query_plan(question, Classification(question, route, domain, 1, 1, "test"))


@pytest.mark.parametrize("question,query,params", [
    ("Sau sáp nhập năm 2025 có bao nhiêu thành phố trực thuộc trung ương?", "11_province_count", {"city_only": True, "snapshots": ["2025", "current"]}),
    ("Tính đến 01/07/2025 cả nước có bao nhiêu thành phố trực thuộc trung ương?", "11_province_count", {"snapshots": ["2025", "current"]}),
    ("Hiện nay có bao nhiêu tỉnh và bao nhiêu thành phố?", "11_province_count", {"split": True}),
    ("Trước sáp nhập có bao nhiêu tỉnh và bao nhiêu thành phố?", "12_legacy_province_count", {"split": True}),
    ("Sau sáp nhập cả nước có bao nhiêu phường?", "16_ward_count_national", {"kind": "phường "}),
    ("Trước sáp nhập cả nước có bao nhiêu xã?", "21_legacy_unit_count", {"kind": "xã ", "province": "", "class": "HistoricalAdministrativeUnit"}),
    ("Trước đây Hà Giang có bao nhiêu huyện?", "21_legacy_unit_count", {"province": "Hà Giang", "class": "District"}),
    ("Tỉnh Hà Giang có bị sáp nhập không?", "04_merger_history", {"old_name": "Hà Giang"}),
    ("Tỉnh Bình Dương đã sáp nhập với tỉnh nào?", "04_merger_history", {"old_name": "Bình Dương"}),
    ("Có bao nhiêu tỉnh không hình thành từ sáp nhập?", "18_unmerged_provinces", {"count_only": True}),
    ("Có bao nhiêu tỉnh được tạo thành từ 3 tỉnh cũ?", "20_merged_provinces", {"source_count": 3, "side": "new"}),
    ("Kể tên các tỉnh hình thành từ ba tỉnh", "20_merged_provinces", {"source_count": 3}),
    ("Đặc khu Hoàng Sa hình thành từ đơn vị nào?", "14_merged_from", {"new_name": "Đặc khu Hoàng Sa"}),
    ("Huyện Hoàng Sa nay là gì?", "15_district_conversion", {"district": "Huyện Hoàng Sa"}),
])
def test_plan_reads_the_date_and_the_unit(question, query, params):
    kg = plan(question)["kg"]
    assert kg and kg["query"] == query
    assert params.items() <= kg["params"].items()


@pytest.mark.parametrize("question,limit", [
    ("Kể tên 3 điểm du lịch Đà Nẵng", 3), ("Cho tôi năm địa điểm tham quan ở Ninh Bình", 5), ("Gợi ý một địa điểm du lịch ở Huế", 1)])
def test_requested_number_of_places(question, limit):
    assert plan(question, "tourism")["requested_limit"] == limit


@pytest.mark.parametrize("question", ["Giá vàng hôm nay bao nhiêu?", "Giá xăng hôm nay thế nào?"])
def test_prices_are_out_of_scope(question):
    assert plan(question)["scope"] == "out_of_scope"


@pytest.mark.parametrize("question", ["Tỉnh nào có nhiều xã nhất vào ngày 01/07/2025?", "Có bao nhiêu thành phố không bị sáp nhập?"])
def test_unsupported_date_or_condition_is_refused(question):
    result = plan(question)
    assert result["kg"] is None and result["constraints"]["unsupported"]


@pytest.mark.parametrize("question", ["Vịnh Hạ Long được UNESCO công nhận năm nào?", "Khi nào UNESCO công nhận Vịnh Hạ Long?"])
def test_recognition_year_is_quoted_from_the_place_itself(question):
    result = plan(question, "tourism")
    assert result["recognition_of"] == "Vịnh Hạ Long" and result["kg"] is None and not result["constraints"]["unsupported"]
    rows = [{"chunk_id": str(i), "doc_id": str(i), "title": title, "text": text, "score": .5, "source": "x", "source_url": "https://example.vn"}
            for i, (title, text) in enumerate([
                ("Vịnh Hạ Long", "Vịnh rộng 1.553 km2. Năm 2000, vịnh Hạ Long được UNESCO công nhận lần thứ hai."),
                ("Vịnh Lan Hạ", "Năm 1994, vịnh Hạ Long gần đó được UNESCO công nhận.")])]
    evidence = build_evidence({"question": question, "plan": result, "kg_results": [], "rag_results": rows})
    assert [claim["text"] for item in evidence for claim in item["allowed_claims"]] == ["Năm 2000, vịnh Hạ Long được UNESCO công nhận lần thứ hai."]


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    graph = tmp_path_factory.mktemp("dated") / "kg.ttl"
    graph.write_text("""@prefix vn: <https://w3id.org/vn-assistant/ontology#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
<urn:a5> a vn:Province ; vn:name "Tỉnh A" ; vn:snapshotDate "2025-07-01"^^xsd:date ; vn:isCurrentSnapshot false .
<urn:b5> a vn:Province ; vn:name "Thành phố B" ; vn:snapshotDate "2025-07-01"^^xsd:date ; vn:isCurrentSnapshot false .
<urn:a6> a vn:Province ; vn:name "Thành phố A" ; vn:snapshotDate "2026-10-24"^^xsd:date ; vn:isCurrentSnapshot true .
<urn:b6> a vn:Province ; vn:name "Thành phố B" ; vn:snapshotDate "2026-10-24"^^xsd:date ; vn:isCurrentSnapshot true .
<urn:h> a vn:HistoricalProvince ; vn:name "Tỉnh H" .
<urn:island> a vn:District ; vn:name "Huyện Đảo" ; vn:locatedIn <urn:h> ; vn:reorganizedInto <urn:zone> .
<urn:town> a vn:District ; vn:name "Thị xã Mộc" ; vn:locatedIn <urn:h> .
<urn:w1> a vn:HistoricalAdministrativeUnit ; vn:name "Phường 1" ; vn:locatedIn <urn:town> ; vn:reorganizedInto <urn:zone2> .
<urn:zone> a vn:Ward ; vn:name "Đặc khu Đảo" .
<urn:zone2> a vn:Ward ; vn:name "Phường Mộc" .
<urn:park> a vn:TourismPlace ; vn:name "Vườn Quốc Gia Ba Bể" ; vn:address "Huyện Ba Bể" .
<urn:lodge> a vn:TourismPlace ; vn:name "Nhà nghỉ Ba Bể Xanh" .
""", encoding="utf-8")
    return SparqlService(graph, QUERIES)


def test_counts_follow_the_date(service):
    rows = service.execute("11_province_count", {"city_only": True, "snapshots": ["2025", "current"]})
    assert [row["count"] for row in rows] == ["1", "2"]
    assert "01/07/2025" in rows[0]["type"] and "hiện hành" in rows[1]["type"]
    # The total is the same on both dates, so one line is enough.
    assert [row["count"] for row in service.execute("11_province_count", {"snapshots": ["2025", "current"]})] == ["2"]


def test_district_without_communes_becomes_the_zone_itself(service):
    assert [(r["oldName"], r["newName"]) for r in service.execute("15_district_conversion", {"district": "Huyện Đảo"})] == [("Huyện Đảo", "Đặc khu Đảo")]
    # The older type of a renamed district still finds it.
    assert [r["oldName"] for r in service.execute("15_district_conversion", {"district": "Huyện Mộc"})] == ["Phường 1"]


def test_units_before_the_reform_are_counted_by_kind(service):
    row, = service.execute("21_legacy_unit_count", {"class": "District", "kind": "huyện ", "label": "huyện", "province": ""})
    assert row["count"] == "1" and "30/06/2025" in row["type"]
    row, = service.execute("21_legacy_unit_count", {"class": "HistoricalAdministrativeUnit", "kind": "", "label": "đơn vị", "province": "Tỉnh H"})
    assert row["count"] == "1" and "Tỉnh H" in row["type"]


@pytest.mark.parametrize("question", ["Văn Miếu hiện ở địa chỉ nào?", "Địa chỉ Văn Miếu ở đâu?", "Văn Miếu địa chỉ ở đâu?"])
def test_address_words_are_not_part_of_the_place_name(question):
    assert plan(question, "tourism")["kg"]["params"]["keyword"] == "Văn Miếu"


@pytest.mark.parametrize("question,query,params", [
    ("Yên Bái giờ gộp với tỉnh nào rồi?", "04_merger_history", {"old_name": "Yên Bái"}),
    ("Vĩnh Phúc nhập vào đâu?", "04_merger_history", {"old_name": "Vĩnh Phúc"}),
    ("Đắk Nông hợp nhất với những tỉnh nào?", "04_merger_history", {"old_name": "Đắk Nông"}),
    ("Những tỉnh nào nhập vào Lâm Đồng?", "14_merged_from", {"new_name": "Lâm Đồng"}),
    ("Đặc khu Bạch Long Vĩ trước đây là huyện nào?", "14_merged_from", {"new_name": "Đặc khu Bạch Long Vĩ"}),
    ("Huyện đảo Lý Sơn giờ là gì?", "15_district_conversion", {"district": "Huyện Lý Sơn"}),
    ("Huyện Sóc Sơn nay gồm những xã nào?", "15_district_conversion", {"district": "Huyện Sóc Sơn"}),
    ("Hà Nội gồm bao nhiêu xã phường?", "13_ward_count_in_province", {"province": "Hà Nội"}),
    ("Hà Nội gồm những phường nào?", "02_wards_in_province", {"province": "Hà Nội"}),
    ("Bao nhiêu tỉnh thành giữ nguyên trong đợt sắp xếp?", "18_unmerged_provinces", {"count_only": True}),
])
def test_everyday_wording(question, query, params):
    kg = plan(normalize_question(question, None))["kg"]
    assert kg["query"] == query and params.items() <= kg["params"].items()


def test_ward_named_with_its_old_district(service):
    assert [row["newName"] for row in service.execute("04_merger_history", {"old_name": "Phường 1 thị xã Mộc"})] == ["Phường Mộc"]


@pytest.mark.parametrize("asked,title,same", [
    ("đô thị cổ hội an", "Khu phố cổ Hội An", True), ("khu đền tháp mỹ sơn", "Di sản văn hóa Mỹ Sơn", True),
    ("vịnh hạ long", "Vịnh Lan Hạ", False), ("cố đô huế", "Bảo tàng Hồ Chí Minh Thừa Thiên Huế", False)])
def test_recognition_is_read_from_the_page_of_the_same_place(asked, title, same):
    assert _same_place(asked, title) is same


@pytest.mark.parametrize("question,found", [
    ("Hồ Ba Bể nằm ở đâu?", ["Vườn Quốc Gia Ba Bể"]), ("Hồ Ba Bể Xanh nằm ở đâu?", []), ("Hồ Mộc nằm ở đâu?", [])])
def test_location_is_read_from_the_record_with_the_same_proper_name(service, tmp_path, question, found):
    result = QuestionProcessor(QuestionRouter(tmp_path / "missing"), service).process(question)
    assert [row["name"] for row in result["kg_results"]] == found
