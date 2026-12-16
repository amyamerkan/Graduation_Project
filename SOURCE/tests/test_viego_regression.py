"""Regression tests use a tiny catalogue and never fetch a model."""
import json
from itertools import permutations
from pathlib import Path

import pytest
from fastapi import HTTPException

from vn_assistant import api
from vn_assistant.generation import AnswerService
from vn_assistant.question_processing import QuestionProcessor
from vn_assistant.router import QuestionRouter
from vn_assistant.sparql_service import SparqlService

ROOT = Path(__file__).resolve().parents[1]
PROVINCES = json.loads((ROOT / "src/vn_assistant/static/vn-map.json").read_text())["provinces"]


class Offline:
    def status(self):
        return {"ready": False}

    def generate(self, *_):
        pytest.fail("Catalogue questions must work without Qwen")


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    folder = tmp_path_factory.mktemp("catalogue")
    graph = folder / "catalogue.ttl"
    rows = ['@prefix vn: <https://w3id.org/vn-assistant/ontology#> .']
    for province in PROVINCES:
        rows.append(f'<urn:p{province["code"]}> a vn:Province ; vn:isCurrentSnapshot true ; vn:name "{province["name"]}" ; vn:code "{province["code"]}" .')
    for i, kind in enumerate(["Phường"] * 18 + ["Xã", "xã", "Đặc khu"]):
        code = "01" if i < 20 else "48"
        rows.append(f'<urn:w{i}> a vn:Ward ; vn:isCurrentSnapshot true ; vn:name "{kind} {i}" ; vn:locatedIn <urn:p{code}> .')
    rows.append('<urn:old> a vn:HistoricalProvince ; vn:mergedInto <urn:p01> .')
    graph.write_text("\n".join(rows))
    return AnswerService(QuestionProcessor(QuestionRouter(folder / "none"), SparqlService(graph, ROOT / "queries"), None), Offline())


@pytest.mark.parametrize("province", PROVINCES, ids=[p["code"] for p in PROVINCES])
def test_map_uses_exact_province(service, province):
    result = service.answer(province["name"] + " có mã hành chính là gì?")
    assert result["status"] == "answered"
    assert province["name"] in result["answer"] and province["code"] in result["answer"]
    assert len(result["citations"]) == 1


@pytest.mark.parametrize("join", [" và ", ", ", "/", " hoặc "])
@pytest.mark.parametrize("types", list(permutations(["xã", "phường", "đặc khu"], 2)))
def test_count_exact_union(service, join, types):
    expected = sum({"xã": 2, "phường": 18, "đặc khu": 1}[k] for k in types)
    answer = service.answer("Cả nước có bao nhiêu " + join.join(types) + "?")
    assert answer["status"] == "answered"
    assert answer["answer"].startswith(f"Có {expected} ")


@pytest.mark.parametrize("n", range(1, 20))
def test_list_limit_and_completeness(service, n):
    result = service.answer(f"Liệt kê {n} phường của Hà Nội")
    assert len(result["citations"]) == min(n, 15)
    assert result["status"] == ("answered" if n <= 15 else "partial")


@pytest.mark.parametrize("q,expected", [
    ("Hà Nội có bao nhiêu đặc khu?", 0), ("Hà Nội có bao nhiêu xã?", 2),
    ("Hà Nội có bao nhiêu đơn vị cấp xã?", 20), ("ha noi co bao nhieu don vi cap xa?", 20),
    ("Hà Nội có bao nhiêu đơn vị hành chính cấp xã?", 20),
    ("Việt Nam có bao nhiêu tỉnh không tính thành phố?", sum(p["name"].startswith("Tỉnh ") for p in PROVINCES)),
    ("Cả nước có bao nhiêu tỉnh không bị sáp nhập?", 1),
    ("Cả nước có bao nhiêu tỉnh?", 34), ("Cả nước có bao nhiêu xã và phường và đặc khu?", 21),
])
def test_count_semantics(service, q, expected):
    assert service.answer(q)["answer"].startswith(f"Có {expected} ")


def test_all_minimum_ties_including_zero(service):
    result = service.answer("Tỉnh nào có ít đặc khu nhất?")
    assert len(result["citations"]) == 33
    assert result["answer"].count("Có 0 đặc khu") == 33


def test_unknown_province_is_not_a_zero(service):
    assert service.answer("Atlantis có bao nhiêu đặc khu?")["status"] == "abstained"


@pytest.mark.parametrize("topic", ["dân số", "diện tích", "thời tiết", "giá vé", "đặc sản"])
def test_unavailable_part_is_visible(service, topic):
    result = service.answer(f"Hà Nội có bao nhiêu phường và {topic} bao nhiêu?")
    assert result["status"] == "partial" and topic in result["answer"]


@pytest.mark.parametrize("warning", ["RAG search failed: OSError", "KG query failed: OSError", "KG chưa được nạp", "FAISS chưa được lập chỉ mục"])
def test_recovery_after_transient_error(warning):
    class Service:
        attempts = 0

        def answer(self, question, top_k):
            self.attempts += 1
            return {"warnings": [warning] if self.attempts == 1 else [], "timings_ms": {"generation": 50}}

    s = Service()
    for _ in range(3):
        result = api.cached_answer(s, "Huế", 5)
    assert s.attempts == 2 and result["cached"]
    assert "generation" not in result["timings_ms"]
    assert result["original_timings_ms"]["generation"] == 50


@pytest.mark.parametrize("exc", [RuntimeError, ImportError, OSError])
def test_offline_search_is_service_unavailable(exc):
    class Missing:
        def search(self, *_):
            raise exc("offline")
    with pytest.raises(HTTPException) as caught:
        api.rag_search(api.RagRequest(question="Hội An"), Missing())
    assert caught.value.status_code == 503
