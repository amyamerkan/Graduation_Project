"""Small invented graph for the address resolver. No benchmark labels or models."""
import pytest
from rdflib import Literal, URIRef

from vn_assistant.address_conversion import VN, parse_conversion
from vn_assistant.dialogue import resolve_question
from vn_assistant.generation import AnswerService
from vn_assistant.question_processing import QuestionProcessor
from vn_assistant.router import QuestionRouter
from vn_assistant.sparql_service import SparqlService


class NoGeneration:
    def status(self):
        return {}

    def generate(self, *args, **kwargs):
        pytest.fail("Address conversion must use verified graph records")


@pytest.fixture()
def service(tmp_path):
    path = tmp_path / "test.ttl"
    path.write_text("""
        @prefix v: <https://w3id.org/vn-assistant/ontology#> .
        @prefix u: <urn:test:> .
        u:old a v:HistoricalAdministrativeUnit ; v:name "Xã An Bình" ; v:code "00001" ;
              v:locatedIn u:d ; v:reorganizedInto u:new ; v:sourceRecordId "old" .
        u:d a v:District ; v:name "Huyện Krông Nô" ; v:locatedIn u:p .
        u:p a v:HistoricalProvince ; v:name "Tỉnh Sơn La" ; v:reorganizedInto u:q .
        u:q a v:Province ; v:name "Tỉnh Miền Núi" ; v:code "11" ; v:snapshotDate "2025-07-01" .
        u:new a v:Ward ; v:name "Xã Bình Minh" ; v:locatedIn u:q ;
              v:code "00003" ; v:snapshotDate "2025-07-01" ; v:sourceRecordId "new" .
    """)
    kg = SparqlService(path, tmp_path)
    return AnswerService(QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg), NoGeneration())


QUERY = "Xã An Bình, huyện Krông Nô, tỉnh Sơn La giờ thuộc xã nào?"
OLD, NEW = URIRef("urn:test:old"), URIRef("urn:test:new")


def test_name_and_provenance(service):
    assert not resolve_question(QUERY, [])["needs_context"]
    result = service.answer(QUERY)
    assert result["status"] == "answered"
    assert "Xã Bình Minh, Tỉnh Miền Núi (mã 00003)" in result["answer"]
    assert {"new", "old"} <= set(result["citations"][0]["source_record_ids"])
    assert result["cross_check"]["status"] == "supported"


def test_multilevel_without_accents(service):
    result = service.answer("Dia chi cu: so 25, xa An Binh, huyen Krong No, tinh Son La. Doi thanh gi?")
    assert "Xã Bình Minh" in result["answer"]


@pytest.mark.parametrize("wrong", ["Huyện Đông", "Tỉnh Đông"])
def test_conflicting_parent_never_guesses(service, wrong):
    text = QUERY.replace("huyện Krông Nô" if wrong.startswith("Huyện") else "tỉnh Sơn La", wrong)
    assert service.answer(text)["status"] == "needs_clarification"


def test_split_or_changed_parent_blocks_unique_answer(service):
    g = service.processor.kg_service.graph
    assert service.answer(QUERY)["status"] == "answered"
    g.add((OLD, VN.partlyMergedInto, URIRef("urn:test:other")))
    assert service.answer(QUERY)["status"] == "needs_clarification"
    g.remove((OLD, VN.partlyMergedInto, None))
    g.remove((OLD, VN.locatedIn, None))
    assert service.answer(QUERY)["status"] == "needs_clarification"


def test_partial_requires_matching_key_and_caveat(service):
    g = service.processor.kg_service.graph
    g.remove((OLD, VN.reorganizedInto, NEW))
    g.add((OLD, VN.partlyMergedInto, NEW))
    assert service.answer(QUERY)["status"] == "needs_clarification"
    g.set((NEW, VN.code, Literal("00001")))
    g.set((NEW, VN.name, Literal("Xã An Bình")))
    assert "chưa xác nhận ranh giới" in service.answer(QUERY)["answer"]


def test_ambiguous_accentless_query(service):
    g = service.processor.kg_service.graph
    extra = URIRef("urn:test:other")
    for pred, obj in list(g.predicate_objects(OLD)):
        g.add((extra, pred, Literal("Xã An Bính") if pred == VN.name else obj))
    assert service.answer(QUERY)["status"] == "answered"
    assert service.answer(QUERY.replace("An Bình", "An Binh"))["status"] == "needs_clarification"


@pytest.mark.parametrize("text", [
    "Tỉnh Hà Giang hiện nay thuộc tỉnh nào?",
    "Dân số xã An Bình, huyện Krông Nô, tỉnh Sơn La sau sáp nhập?",
    "Địa chỉ cũ: xã An Bình, huyện Krông Nô, tỉnh Sơn La năm 2022?",
    "Mã hành chính xã An Bình, huyện Krông Nô, tỉnh Sơn La sau sáp nhập?",
    "Sau sáp nhập, xã An Bình, huyện Krông Nô, tỉnh Sơn La và xã An Phú, huyện Lạc, tỉnh Mây?",
])
def test_do_not_ignore_other_requests(text):
    assert parse_conversion(text) is None
