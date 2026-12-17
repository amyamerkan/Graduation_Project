"""Multi-condition counts (query 19) and code questions with a wrong province, on a tiny catalogue with known counts."""
import json
from pathlib import Path

import pytest

from vn_assistant.generation import AnswerService
from vn_assistant.question_processing import QuestionProcessor
from vn_assistant.router import QuestionRouter
from vn_assistant.sparql_service import SparqlService

ROOT = Path(__file__).resolve().parents[1]
PROVINCES = json.loads((ROOT / "src/vn_assistant/static/vn-map.json").read_text(encoding="utf-8"))["provinces"]
# code -> (phường, xã). 99/100/101 test the strict "trên 100" bound; Cần Thơ and Huế tie at the third place.
COUNTS = {"79": (6, 101), "31": (0, 100), "92": (0, 99), "46": (0, 99), "01": (4, 2), "48": (2, 5)}
NAMES = {p["code"]: p["name"] for p in PROVINCES}


class Offline:
    def status(self):
        return {"ready": False}

    def generate(self, *_):
        pytest.fail("Count questions must work without Qwen")


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    folder = tmp_path_factory.mktemp("counts")
    rows = ['@prefix vn: <https://w3id.org/vn-assistant/ontology#> .']
    for province in PROVINCES:
        rows.append(f'<urn:p{province["code"]}> a vn:Province ; vn:isCurrentSnapshot true ; vn:name "{province["name"]}" ; vn:code "{province["code"]}" .')
    for code, (wards, communes) in COUNTS.items():
        for i in range(wards - (code == "01")):  # Hà Nội's last phường is the coded unit below
            rows.append(f'<urn:w{code}p{i}> a vn:Ward ; vn:isCurrentSnapshot true ; vn:name "Phường {code}-{i}" ; vn:locatedIn <urn:p{code}> .')
        for i in range(communes):
            rows.append(f'<urn:w{code}x{i}> a vn:Ward ; vn:isCurrentSnapshot true ; vn:name "Xã {code}-{i}" ; vn:locatedIn <urn:p{code}> .')
    rows.append('<urn:hg> a vn:HistoricalProvince ; vn:name "Tỉnh Hà Giang" ; vn:mergedInto <urn:p08> .')
    rows.append('<urn:u70> a vn:Ward ; vn:isCurrentSnapshot true ; vn:name "Phường Hoàn Kiếm" ; vn:code "00070" ; vn:locatedIn <urn:p01> ; vn:snapshotDate "2026-10-24" .')
    for destination, names in [("92", ["Thành phố Cần Thơ", "Tỉnh A", "Tỉnh B"]),
                               ("31", ["Thành phố Hải Phòng", "Tỉnh C"]),
                               ("46", ["Thành phố Huế", "Tỉnh D"])]:
        for i, name in enumerate(names):
            rows.append(f'<urn:old{destination}-{i}> a vn:HistoricalProvince ; vn:name "{name}" ; vn:mergedInto <urn:p{destination}> .')
    graph = folder / "counts.ttl"
    graph.write_text("\n".join(rows), encoding="utf-8")
    return AnswerService(QuestionProcessor(QuestionRouter(folder / "none"), SparqlService(graph, ROOT / "queries"), None), Offline())


def expected(kind: int, codes) -> list[str]:
    return [f"Có {COUNTS.get(code, (0, 0))[kind]} {'phường' if kind == 0 else 'xã'} thuộc {NAMES[code]}" for code in codes]


def test_each_named_province_is_counted_separately(service):
    result = service.answer("Hà Nội và Đà Nẵng có bao nhiêu phường?")
    assert result["status"] == "answered"
    for line in expected(0, ["01", "48"]):
        assert line in result["answer"]


@pytest.mark.parametrize("question,lead", [
    ("Đà Nẵng nhiều hơn Hà Nội bao nhiêu xã?", "Thành phố Đà Nẵng nhiều hơn Thành phố Hà Nội 3 xã:"),
    ("Hà Nội nhiều hơn Đà Nẵng bao nhiêu xã?", "Thành phố Hà Nội ít hơn Thành phố Đà Nẵng 3 xã (không phải nhiều hơn"),
])
def test_difference_keeps_both_numbers_and_the_true_direction(service, question, lead):
    result = service.answer(question)
    assert result["answer"].startswith(lead)
    assert all(line in result["answer"] for line in expected(1, ["01", "48"]))


def test_top_three_keeps_ties_at_third_place(service):
    result = service.answer("Ba tỉnh có nhiều xã nhất là gì?")
    assert "đồng hạng ở vị trí thứ 3" in result["answer"]
    assert len(result["citations"]) == 4
    assert all(line in result["answer"] for line in expected(1, ["79", "31", "92", "46"]))


@pytest.mark.parametrize("question,codes", [
    ("Những tỉnh nào có trên 100 xã?", ["79"]),
    ("Những tỉnh nào có từ 100 xã trở lên?", ["79", "31"]),
    ("Tỉnh nào có trên 99 xã?", ["79", "31"]),
])
def test_threshold_is_strict_and_matches_an_independent_count(service, question, codes):
    result = service.answer(question)
    assert result["status"] == "answered"
    assert len(result["citations"]) == len(codes)
    assert all(line in result["answer"] for line in expected(1, codes))


def test_nothing_above_threshold_is_an_answer_not_a_refusal(service):
    result = service.answer("Tỉnh nào có trên 500 xã?")
    assert result["status"] == "answered" and result["answer"].startswith("Không có tỉnh/thành nào có trên 500 xã")


@pytest.mark.parametrize("question,winner", [
    ("Ngoại trừ Hà Nội, tỉnh nào nhiều phường nhất?", "79"),
    ("Ngoại trừ Hồ Chí Minh, tỉnh nào nhiều phường nhất?", "01"),
])
def test_exclusion_applies_before_the_maximum(service, question, winner):
    result = service.answer(question)
    assert len(result["citations"]) == 1
    assert expected(0, [winner])[0] in result["answer"]


def test_unknown_name_is_reported_not_counted_as_zero(service):
    result = service.answer("Hà Nội và Atlantis có bao nhiêu xã?")
    assert result["status"] == "partial" and "Không tìm thấy Atlantis" in result["answer"]
    assert expected(1, ["01"])[0] in result["answer"]


@pytest.mark.parametrize("question", ["Mã 00070 thuộc Đà Nẵng không?", "Mã 00070 thuộc tỉnh Atlantis không?"])
def test_code_with_a_wrong_province_is_never_confirmed(service, question):
    result = service.answer(question)
    assert result["status"] == "abstained" and result["claims"] == result["citations"] == []


def test_code_with_leading_zeros_and_right_province_is_confirmed(service):
    result = service.answer("Mã 00070 thuộc Hà Nội không?")
    assert result["status"] == "answered" and "Phường Hoàn Kiếm" in result["answer"]


def test_code_without_leading_zeros_is_not_guessed(service):
    assert service.answer("Mã 70 thuộc tỉnh nào?")["status"] == "abstained"


@pytest.mark.parametrize("question,status,missing", [
    ("Hà Nội có bao nhiêu phường và bao nhiêu xã?", "answered", None),
    ("Cả nước có bao nhiêu tỉnh và bao nhiêu xã?", "partial", "bao nhiêu xã"),
    ("Cả nước có bao nhiêu xã và phường?", "answered", None),
    ("Hà Nội và Đà Nẵng có bao nhiêu phường?", "answered", None),
])
def test_compound_question_is_partial_when_one_part_is_unanswered(service, question, status, missing):
    result = service.answer(question)
    assert result["status"] == status
    if missing:
        assert f"ý “{missing}”" in result["answer"] and "missing_requested_fact(clause)" in result["warnings"]


def test_pre_2025_province_in_a_count_names_its_successor(service):
    result = service.answer("Hà Nội, Huế và Hà Giang có bao nhiêu xã?")
    assert result["status"] == "partial"
    assert "Tỉnh Hà Giang đã được sắp xếp vào Tỉnh Tuyên Quang" in result["answer"]
    assert "Không tìm thấy" not in result["answer"]
    assert all(line in result["answer"] for line in expected(1, ["01", "46"]))


def test_merger_then_count_answers_the_merger_and_flags_the_count(service):
    result = service.answer("Hà Giang sáp nhập vào đâu và có bao nhiêu xã?")
    assert result["plan"]["kg"]["query"] == "04_merger_history"
    assert result["status"] == "partial"
    assert "Tỉnh Tuyên Quang" in result["answer"] and "ý “có bao nhiêu xã”" in result["answer"]


@pytest.mark.parametrize("size,total", [("2", 2), ("ba", 1), ("4", 0)])
def test_exact_source_count(service, size, total):
    result = service.answer(f"Có bao nhiêu tỉnh mới được hình thành từ đúng {size} tỉnh?")
    assert result["status"] == "answered" and result["citations"]
    assert result["answer"].startswith(f"Có {total} tỉnh/thành phố mới")


@pytest.mark.parametrize("question", [
    "Có bao nhiêu tỉnh không bị sáp nhập và bao nhiêu tỉnh bị sáp nhập?",
    "Có bao nhiêu tỉnh đã sáp nhập và bao nhiêu tỉnh giữ nguyên?",
])
def test_both_merger_counts_have_evidence(service, question):
    result = service.answer(question)
    assert result["status"] == "answered" and len(result["claims"]) == 2
    assert "7 tỉnh/thành phố cũ" in result["answer"]
    assert "1 tỉnh/thành phố không sáp nhập" in result["answer"]


def test_stable_name_can_have_merger_partners(service):
    result = service.answer("Liệt kê 5 tỉnh bị sáp nhập")
    assert "không sáp nhập" not in result["answer"]
    assert "Cần Thơ hợp nhất với" in result["answer"]
    assert len(result["claims"]) == 5


@pytest.mark.parametrize("question,codes", [
    ("Hà Nội có bao nhiêu phường và bao nhiêu xã?", ["01"]),
    ("Hà Nội và Đà Nẵng có bao nhiêu xã và phường?", ["01", "48"]),
    ("Hà Nội và Đà Nẵng có bao nhiêu phường và xã?", ["01", "48"]),
])
def test_each_ward_type_returned_per_province(service, question, codes):
    result = service.answer(question)
    assert result["status"] == "answered"
    assert all(line in result["answer"] for kind in (0, 1) for line in expected(kind, codes))


def test_total_and_exclusion(service):
    result = service.answer("Hà Nội và Đà Nẵng có tổng cộng bao nhiêu phường?")
    assert result["answer"].startswith("Tổng cộng có 6 phường")
    ranked = service.answer("Ngoại trừ Hồ Chí Minh, hai tỉnh có nhiều xã nhất là gì?")
    assert len(ranked["claims"]) == 3
    assert all(line in ranked["answer"] for line in expected(1, ["31", "92", "46"]))
    assert "101 xã" not in ranked["answer"]


@pytest.mark.parametrize("question,expected_count", [
    ("Tỉnh nào có từ 99 đến 100 xã?", 3),
    ("Tỉnh nào có trên 99 xã và dưới 6 phường?", 1),
    ("Tỉnh nào có dưới 6 phường và trên 99 xã?", 1),
])
def test_intersect_bounds(service, question, expected_count):
    result = service.answer(question)
    assert result["status"] == "answered"
    assert len(result["claims"]) == expected_count
    assert "Hải Phòng" in result["answer"] and "Hồ Chí Minh" not in result["answer"]


def test_zero_result_is_verified(service):
    result = service.answer("Tỉnh nào có trên 500 xã?")
    assert result["answer"].split("Nguồn minh chứng")[0].count("500 xã") == 1
    assert result["claims"] and result["citations"] and result["cross_check"]["kg_rechecked"]
    assert not result["cross_check"]["rejected"]
