"""Turn the way people type ("tphcm", "HN", "phuong long bien thuoc tinh nao") into the names the KG uses."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from rdflib import Literal, Namespace, RDF

from .administrative_codes import fold_query
from .normalization import clean_text

VN = Namespace("https://w3id.org/vn-assistant/ontology#")
_PREFIX = re.compile(r"^(?:tỉnh|thành phố|phường|xã|thị trấn|đặc khu|quận|huyện|thị xã)\s+", re.I)
# Question words typed without accents. Only words whose accented form is unambiguous in this domain.
_WORDS = {
    "cap xa": "cấp xã", "khong bi": "không bị", "khong tinh": "không tính", "dan so": "dân số", "dien tich": "diện tích",
    "bao nhieu": "bao nhiêu", "may": "mấy", "thuoc": "thuộc", "tinh": "tỉnh", "thanh pho": "thành phố", "phuong": "phường",
    "xa": "xã", "nao": "nào", "co": "có", "la": "là", "gi": "gì", "sap nhap": "sáp nhập", "sap xep": "sắp xếp",
    "o dau": "ở đâu", "dau": "đâu", "o": "ở", "danh sach": "danh sách", "cac": "các", "nhung": "những",
    "du lich": "du lịch", "dia diem": "địa điểm", "hien nay": "hiện nay", "bay gio": "bây giờ", "gio": "giờ", "ma": "mã",
    "truoc": "trước", "gom": "gồm", "tu": "từ", "vao": "vào", "cua": "của", "tai": "tại", "viet nam": "Việt Nam",
    "di san": "di sản", "di tich": "di tích", "dac khu": "đặc khu", "don vi": "đơn vị", "hanh chinh": "hành chính",
    "tinh thanh": "tỉnh thành", "hop nhat": "hợp nhất", "cu": "cũ", "moi": "mới", "ca nuoc": "cả nước", "huyen": "huyện",
    "quan": "quận", "thi xa": "thị xã", "duoc": "được", "va": "và", "nam o": "nằm ở", "trung tam": "trung tâm",
    "so luong": "số lượng", "liet ke": "liệt kê", "hinh thanh": "hình thành", "tro thanh": "trở thành",
}
_ALIASES = [
    (re.compile(r"\b(?:tp\.?\s*hcm|tphcm|thành phố hcm|hcm)\b", re.I), "Thành phố Hồ Chí Minh"),
    # "Phường Sài Gòn" and "sông Sài Gòn" are real names; only the bare city nickname means the city.
    (re.compile(r"(?<!phường )(?<!xã )(?<!sông )\b(?:sài gòn|saigon|sai gon)\b", re.I), "Thành phố Hồ Chí Minh"),
    (re.compile(r"\bHN\b"), "Hà Nội"),
    (re.compile(r"\b(?:br\s*-?\s*vt)\b", re.I), "Bà Rịa - Vũng Tàu"),
    (re.compile(r"\btp\.?\s*(?=[A-ZÀ-Ỹ])", re.I), "Thành phố "),
    # "Vĩnh Phúc nhập vào đâu?", "Yên Bái gộp với tỉnh nào?", "Đắk Nông hợp nhất với …" all ask about the 2025 merger.
    (re.compile(r"\b(?:(?<!sáp )nhập|gộp|hợp nhất)(?:\s+(?:chung|lại))?\s+(?=(?:vào|với|về)\b)", re.I), "sáp nhập "),
    (re.compile(r"\bhuyện đảo\s+(?=[A-ZÀ-Ỹ])", re.I), "Huyện "),
]


@dataclass
class NameIndex:
    phrases: dict[str, str] = field(default_factory=dict)  # folded phrase -> accented phrase
    legacy_provinces: dict[str, str] = field(default_factory=dict)  # folded core name -> full old province name
    provinces: dict[str, str] = field(default_factory=dict)  # folded core name -> full current province name
    historical_provinces: dict[str, str] = field(default_factory=dict)  # folded core name -> full pre-2025 province name
    longest: int = 1


def build_name_index(graph) -> NameIndex:
    """Collect KG names; a folded form with two different accented spellings is left out rather than guessed."""
    seen: dict[str, set[str]] = {}

    def add(phrase: str) -> None:
        seen.setdefault(fold_query(phrase), set()).add(phrase)

    current, historical = {}, {}
    for cls in ("Province", "HistoricalProvince", "Ward", "HistoricalAdministrativeUnit", "TourismPlace"):
        for subject in graph.subjects(RDF.type, VN[cls]):
            for name in graph.objects(subject, VN.name):
                name = clean_text(name)
                add(name)
                core = _PREFIX.sub("", name)
                if core != name and len(core.split()) >= 2:
                    add(core)
                if cls == "Province" and (subject, VN.isCurrentSnapshot, Literal(False)) not in graph:
                    current[fold_query(core)] = name
                elif cls == "HistoricalProvince":
                    historical[fold_query(core)] = name
    index = NameIndex()
    index.phrases = {folded: forms.pop() for folded, forms in seen.items() if len(forms) == 1}
    for folded, accented in _WORDS.items():
        index.phrases.setdefault(folded, accented)
    index.longest = max(len(key.split()) for key in index.phrases)
    index.legacy_provinces = {core: name for core, name in historical.items() if core not in current}
    index.provinces = current
    index.historical_provinces = historical
    return index


def _restore_accents(question: str, index: NameIndex) -> str:
    words = question.split()
    out, i = [], 0
    while i < len(words):
        for size in range(min(index.longest, len(words) - i), 0, -1):
            chunk = words[i:i + size]
            tail = re.search(r"[?.!,]+$", chunk[-1])
            key = fold_query(" ".join(chunk)).rstrip("?.!,")
            if key in index.phrases:
                out.append(index.phrases[key] + (tail.group(0) if tail else ""))
                i += size
                break
        else:
            out.append(words[i])
            i += 1
    return " ".join(out)


def normalize_question(question: str, index: NameIndex | None) -> str:
    question = clean_text(question)
    if index and question and question.isascii():
        question = _restore_accents(question, index)
    for pattern, replacement in _ALIASES:
        question = pattern.sub(replacement, question)
    return clean_text(question)
