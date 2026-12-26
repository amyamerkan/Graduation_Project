from __future__ import annotations

import json
import math
import re
from typing import Any
from urllib.parse import urlparse

from .cross_check import SUPPORTED_FACT_FIELDS, render_fact_claim
from .normalization import clean_text


# Queries whose rows are all part of the answer, shown in full up to LIST_SHOWN rows.
LIST_QUERIES = {"01_list_provinces", "02_wards_in_province", "04_merger_history", "05_heritage_in_province",
                "06_entity_search", "07_kg_statistics", "10_tourism_in_province", "14_merged_from",
                "15_district_conversion", "18_unmerged_provinces", "20_merged_provinces"}
# Answers are shown in Vietnamese only; the package name stays in the citation's URL.
_SOURCE_LABELS = {"vietnam-provinces": "Bảng chuyển đổi đơn vị hành chính năm 2025"}
LIST_SHOWN = 15
ASKS_ADDRESS = re.compile(r"\bđịa chỉ\b|\bở đâu\b|\bnằm ở\b|\bở chỗ nào\b", re.I)
_RECOGNISED = re.compile(r"(?=.*\b(?:1[89]|20)\d{2}\b).*\b(?:unesco|công nhận|ghi danh|xếp hạng)\b", re.I)


def list_size(rows: list) -> int:
    """Rows the answer can list: the source repeats some places under separate ids, and those are shown once."""
    return len({str(row.get("name") or row.get("wardName") or json.dumps(row, ensure_ascii=False, sort_keys=True)) for row in rows})
_LIST_STOP = {"các", "những", "danh", "sách", "địa", "điểm", "du", "lịch", "tham", "quan", "tại", "ở", "trong", "thuộc", "của",
              "có", "nào", "gì", "nổi", "tiếng", "đẹp", "nhất", "tỉnh", "thành", "phố", "tp", "kể", "tên", "liệt", "kê", "hãy", "cho", "biết"}


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", clean_text(str(text)).casefold()))


def _source_url(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    try:
        parsed = urlparse(value.strip())
        return value.strip() if parsed.scheme in {"http", "https"} and parsed.netloc and not parsed.username and not parsed.password else ""
    except ValueError:
        return ""


def _fact_fields(facts: dict[str, Any], question: str) -> list[str]:
    query = clean_text(question).casefold()
    focus = []
    if "mã" in query:
        focus.extend(["code", "newCode"])
    if "hiệu lực" in query or re.search(r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}", query):
        focus.extend(["snapshotDate", "validFrom", "validTo"])
    if any(term in query for term in ["sáp nhập", "sắp xếp", "đổi tên"]):
        focus.extend(["oldName", "newName", "transitionType", "newCode"])
    if ASKS_ADDRESS.search(query):
        focus.extend(["address", "addressNote", "currentAddress"])
    if any(term in query for term in ["bao nhiêu", "số lượng"]):
        focus.append("count")
    order = ["name", "wardName", *focus, "count", "oldName", "newName", "code", "newCode", "provinceName", "snapshotDate", "type"]
    fields = []
    for field in dict.fromkeys(order):
        value = facts.get(field)
        if field in SUPPORTED_FACT_FIELDS and isinstance(value, (str, int)) and not isinstance(value, bool) and str(value).strip() and len(str(value)) <= 300:
            fields.append(field)
        if len(fields) >= 5:
            break
    address = str(facts.get("address", "")).split(" — ")[0].strip().casefold()
    if address and address in str(facts.get("provinceName", "")).casefold():
        # "Quảng Ninh — địa danh theo trang nguồn" only repeats the province already named.
        fields = [field for field in fields if field not in {"address", "addressNote"}]
    return fields


_KIND_WORDS = re.compile(r"^(?:(?:khu|quần thể|cụm|di tích|danh thắng|di sản|văn h[oó][áa]|thiên nhiên|thế giới|lịch sử|đô thị cổ|phố cổ|đền tháp|thánh địa|cố đô|vườn quốc gia|du lịch|sinh thái|thành phố|vịnh|hồ)\s+)+", re.I)


def place_core(name: str) -> str:
    return _KIND_WORDS.sub("", clean_text(name).casefold().replace("–", "-"))


def _same_place(asked: str, title: str) -> bool:
    """"Đô thị cổ Hội An" and the page "Khu phố cổ Hội An" name one place under two kinds."""
    return asked in title.casefold() or place_core(asked) == place_core(title)


def _split(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", " ".join(text.split())) if part.strip()]


def _sentences(text: str, question: str) -> list[str]:
    sentences = _split(text)
    words = set(re.findall(r"\w+", clean_text(question).casefold())) - {"là", "và", "của", "ở", "có", "gì", "nào", "như", "thế"}
    eligible = [(index, sentence) for index, sentence in enumerate(sentences) if 20 <= len(sentence) <= 420 and not sentence.endswith("?")]
    eligible.sort(key=lambda item: (-len(words & set(re.findall(r"\w+", item[1].casefold()))), item[0]))
    return [sentence for _, sentence in eligible[:3]]


def build_evidence(processed: dict[str, Any], max_evidence: int = 6, min_rag_score: float = 0.70) -> list[dict[str, Any]]:
    if not 1 <= max_evidence <= 12 or not math.isfinite(min_rag_score) or not -1 <= min_rag_score <= 1:
        raise ValueError("Cấu hình minh chứng không hợp lệ")
    question = processed.get("question", "")
    kg_rows = processed.get("kg_results", [])
    rag_rows = processed.get("rag_results", [])
    recognised = processed.get("plan", {}).get("recognition_of", "").casefold()
    kg_plan = processed.get("plan", {}).get("kg") or {}
    anchor = clean_text(kg_plan.get("params", {}).get("keyword", "")).casefold() if kg_plan.get("query") == "08_entity_facts" and not kg_rows else ""
    listing = kg_plan.get("query") in LIST_QUERIES
    if listing:
        # "Các chùa ở Ninh Bình" lists places named "Chùa …" first, then rows the text search ranked high; the rest keep the KG order.
        place = str(kg_plan.get("params", {}).get("province", ""))
        wanted = _words(question) - _words(place) - _LIST_STOP
        rank: dict[str, int] = {}
        for index, row in enumerate(rag_rows):
            rank.setdefault(row.get("doc_id"), index)
        kg_rows = sorted(kg_rows, key=lambda row: (
            -len(wanted & _words(row.get("name") or row.get("wardName") or "")),
            min((rank[doc] for doc in row.get("source_record_ids", []) if doc in rank), default=len(rag_rows))))
    # The province catalogue is short and asked for whole ("Liệt kê 34 tỉnh thành").
    kg_limit = (len(kg_rows) if kg_plan.get("query") == "01_list_provinces" else LIST_SHOWN) if listing else max(1, max_evidence // 2) if rag_rows else max_evidence
    if kg_plan.get("query") in {"17_ward_count_extreme", "19_ward_count_by_province"}:
        kg_limit = len(kg_rows)
    if listing:
        kg_limit = min(kg_limit, processed.get("plan", {}).get("requested_limit", kg_limit))
    records: list[dict[str, Any]] = []
    seen = set()
    for row in kg_rows:
        fingerprint = json.dumps(row, ensure_ascii=False, sort_keys=True)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        fields = _fact_fields(row, question)
        if kg_plan.get("query") == "address_successor":
            fields = [key for key in ("oldName","newName","newCode","provinceName","snapshotDate","transitionType","mergedWith") if row.get(key)]
        elif kg_plan.get("query") == "14_merged_from":
            fields = [field for field in ("oldName", "transitionType") if row.get(field)]
        elif kg_plan.get("query") == "19_ward_count_by_province":
            fields = ["count", "type"]  # the type already names the province
        elif kg_plan.get("query") in {"04_merger_history", "15_district_conversion", "20_merged_provinces"} and "count" not in row:
            fields = [field for field in ("oldName", "newName", "newCode", "transitionType", "mergedWith") if row.get(field)]
        elif listing and "count" not in fields:
            # The list's opening line already names the province and the kind of place; a count row needs its type.
            fields = [field for field in fields if field not in {"type", "provinceName", "address", "snapshotDate"}] or fields
        if not fields:
            continue
        text = render_fact_claim(row, fields)
        if listing and any(record["text"] == text for record in records):
            continue  # the source lists some places twice under separate ids ("Đồi Vọng Cảnh" in Huế)
        evidence_id = f"E{len(records) + 1:02d}"
        records.append({
            "id": evidence_id, "kind": "kg", "text": text, "facts": dict(row),
            "title": str(row.get("name", row.get("wardName", row.get("oldName", "Phép đếm trên đồ thị tri thức" if "count" in row else "Kết quả tra cứu đồ thị tri thức")))),
            "source": "; ".join(_SOURCE_LABELS.get(name, name) for name in row.get("source_names", [])) or "Đồ thị tri thức VieGo",
            "source_url": next((valid for value in row.get("source_urls", []) if (valid := _source_url(value))), ""), "source_record_ids": list(row.get("source_record_ids", [])),
            "source_verified": False,
            "allowed_claims": [{
                "claim_id": f"{evidence_id}-C01", "mode": "fact", "text": text,
                "evidence_ids": [evidence_id], "fields": fields,
                "fact_checks": [{"evidence_id": evidence_id, "field": field, "value": row[field]} for field in fields],
            }],
        })
        if len(records) >= kg_limit:
            break
    seen_chunks = set()
    for row in rag_rows:
        if len(records) >= max_evidence:
            break
        score = row.get("score")
        # A recognition year is read from the named place's own page, so its title decides, not the similarity score.
        if not isinstance(score, (int, float)) or isinstance(score, bool) or not math.isfinite(score) or (score < min_rag_score and not recognised):
            continue
        fingerprint = row.get("chunk_id") or (row.get("doc_id"), row.get("text"))
        if fingerprint in seen_chunks:
            continue
        seen_chunks.add(fingerprint)
        text = row.get("text", "")
        if not isinstance(text, str):
            continue
        if anchor and anchor not in clean_text(text).casefold() and anchor not in clean_text(row.get("title", "")).casefold():
            continue
        if recognised:
            sentences = [part for part in _split(text) if _RECOGNISED.search(part)] if _same_place(recognised, str(row.get("title", ""))) else []
            sentences = [part for part in sentences if not any(part == claim["text"] for record in records for claim in record["allowed_claims"])]
        else:
            sentences = _sentences(text, question)
        if not sentences:
            continue
        evidence_id = f"E{len(records) + 1:02d}"
        records.append({
            "id": evidence_id, "kind": "rag", "text": text,
            "title": str(row.get("title") or "Đoạn văn được truy xuất"),
            "source": str(row.get("source") or "Tập văn bản cục bộ"),
            "source_url": _source_url(row.get("source_url")),
            "source_record_ids": [str(row["doc_id"])] if row.get("doc_id") else [],
            "chunk_id": row.get("chunk_id"), "score": score, "source_verified": False,
            "allowed_claims": [{"claim_id": f"{evidence_id}-C{index:02d}", "mode": "extractive", "text": sentence,
                                "evidence_ids": [evidence_id]} for index, sentence in enumerate(sentences, 1)],
        })
    return records
