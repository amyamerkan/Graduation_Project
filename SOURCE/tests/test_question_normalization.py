import pytest
from rdflib import Graph, Literal, Namespace, RDF, URIRef

from vn_assistant.question_normalization import build_name_index, normalize_question
from vn_assistant.question_processing import QuestionProcessor
from vn_assistant.router import QuestionRouter

VN = Namespace("https://w3id.org/vn-assistant/ontology#")


def graph():
    g = Graph()
    for n, (cls, name) in enumerate([("Province", "Thành phố Hà Nội"), ("Province", "Thành phố Hồ Chí Minh"),
                                     ("Ward", "Phường Long Biên"), ("Ward", "Phường Sài Gòn"),
                                     ("HistoricalProvince", "Tỉnh Bình Dương"), ("HistoricalProvince", "Thành phố Hà Nội")]):
        g.add((URIRef(f"urn:u:{n}"), RDF.type, VN[cls]))
        g.add((URIRef(f"urn:u:{n}"), VN.name, Literal(name)))
    return g


@pytest.mark.parametrize("typed, expected", [
    ("ha noi co bao nhieu phuong?", "Hà Nội có bao nhiêu phường?"),
    ("phuong long bien thuoc tinh nao", "Phường Long Biên thuộc tỉnh nào"),
    ("TPHCM có bao nhiêu phường?", "Thành phố Hồ Chí Minh có bao nhiêu phường?"),
    ("TP.HCM được sáp nhập từ những tỉnh nào?", "Thành phố Hồ Chí Minh được sáp nhập từ những tỉnh nào?"),
    ("HN có bao nhiêu xã?", "Hà Nội có bao nhiêu xã?"),
    ("Sài Gòn gồm những tỉnh nào?", "Thành phố Hồ Chí Minh gồm những tỉnh nào?"),
    ("Phường Sài Gòn thuộc tỉnh nào?", "Phường Sài Gòn thuộc tỉnh nào?"),  # a real ward, not the city nickname
])
def test_typed_questions_become_kg_names(typed, expected):
    assert normalize_question(typed, build_name_index(graph())) == expected


def test_only_provinces_that_no_longer_exist_are_legacy():
    assert build_name_index(graph()).legacy_provinces == {"binh duong": "Tỉnh Bình Dương"}


class KG:
    def __init__(self):
        self.graph = graph()
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))
        if query == "04_merger_history":
            return [{"oldName": "Tỉnh Bình Dương", "newName": "Thành phố Hồ Chí Minh"}]
        return [{"name": "Nơi A", "type": str(VN.TourismPlace)}] if params.get("province") == "Thành phố Hồ Chí Minh" else []


def test_gone_province_named_as_an_entity_uses_its_conversion_record(tmp_path):
    kg = KG()
    result = QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg).process("Bình Dương giờ thuộc tỉnh nào?")
    assert kg.calls[0] == ("04_merger_history", {"old_name": "Tỉnh Bình Dương"})
    assert result["kg_results"][0]["newName"] == "Thành phố Hồ Chí Minh"


def test_list_for_a_gone_province_lists_its_successor_with_a_note(tmp_path):
    class RAG:
        def search(self, question, **kwargs):
            raise AssertionError("an empty KG list must not be filled from text search")
    kg = KG()
    result = QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg, RAG()).process("Các địa điểm du lịch tại Tỉnh Bình Dương?")
    assert result["plan"]["kg"]["params"]["province"] == "Thành phố Hồ Chí Minh"
    assert result["plan"]["notes"] == ["Tỉnh Bình Dương đã được sắp xếp vào Thành phố Hồ Chí Minh từ năm 2025; dưới đây là thông tin của Thành phố Hồ Chí Minh."]
    assert result["kg_results"]


def test_tourism_question_naming_a_province_without_a_preposition_lists_its_places(tmp_path):
    kg = KG()
    kg.graph.add((URIRef("urn:u:p"), RDF.type, VN.Province))
    kg.graph.add((URIRef("urn:u:p"), VN.name, Literal("Tỉnh Ninh Bình")))
    result = QuestionProcessor(QuestionRouter(tmp_path / "missing"), kg).process("Đi Ninh Bình nên tham quan những đâu?")
    assert kg.calls[0] == ("10_tourism_in_province", {"province": "Tỉnh Ninh Bình", "limit": 30})
