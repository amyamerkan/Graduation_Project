from __future__ import annotations

import copy
import json
import math
import re
from time import perf_counter
from urllib.parse import urlsplit

from .cross_check import CrossChecker, render_administrative_lookup
from .administrative_codes import recognize_administrative_code, validate_code_facts, clarification_for_code, province_matches
from .evidence import ASKS_ADDRESS, LIST_QUERIES as _LIST_QUERIES, build_evidence, list_size
from .prompts import build_messages
from .sparql_service import threshold_label


_IDENTITY_FIELDS = ("entity", "unit", "ward", "heritage", "oldUnit", "newUnit", "province", "type")
# Every KG row of these queries is part of the answer, so the model has nothing to choose.
_KG_ONLY_QUERIES = _LIST_QUERIES | {"address_successor", "11_province_count", "12_legacy_province_count", "13_ward_count_in_province",
                                     "16_ward_count_national", "17_ward_count_extreme", "19_ward_count_by_province", "21_legacy_unit_count"}


def _list_intro(kg_plan: dict, rows: list, shown: int) -> str:
    total = list_size(rows)
    query, where = kg_plan.get("query"), kg_plan.get("params", {}).get("province", "")
    new_names = {row.get("newName") for row in rows}
    if query == "14_merged_from" and total and len(new_names) == 1:
        # Even one row needs this line: the bullet alone only names the old unit.
        new_name = new_names.pop()
        if total == 1 and rows[0].get("oldName") == new_name:
            return f"{new_name} không sáp nhập với đơn vị khác trong đợt sắp xếp năm 2025; đơn vị trước sắp xếp là:\n"
        return f"{new_name} được hình thành từ {total} đơn vị trước sắp xếp năm 2025:\n"
    if query == "15_district_conversion" and total:
        district = kg_plan.get("params", {}).get("district", "")
        if len(new_names) == 1 and rows[0].get("oldName") == district:
            return ""  # the whole district became one special zone; the row itself says so
        head = (f"{district} không còn là đơn vị hành chính sau sắp xếp năm 2025; các phường/xã cũ của {district} nay thuộc "
                f"{len(new_names)} đơn vị: {', '.join(sorted(new_names))}. Chi tiết chuyển đổi")
        return head + (f" ({shown} trong {total} bản ghi)" if shown < total else "") + ":\n"
    if query == "20_merged_provinces" and kg_plan["params"].get("count_only"):
        return ""
    if query == "20_merged_provinces" and total > 1:
        olds, news = {row.get("oldName") for row in rows}, {row.get("newName") for row in rows}
        head = f"Có {len(olds)} tỉnh/thành phố cũ đã sáp nhập thành {len(news)} tỉnh/thành phố mới trong đợt sắp xếp năm 2025"
        if total > len(olds):
            head += f". Có {total} liên kết vì một tỉnh cũ có thể chuyển một phần địa bàn sang nhiều nơi"
        return head + (f", mình liệt kê {shown} trong {total} chuyển đổi" if shown < total else "") + ":\n"
    if total <= 1:
        return ""
    # A capped page cannot prove the size of the complete catalogue.
    if query == "10_tourism_in_province" and len(rows) >= kg_plan.get("params", {}).get("limit", len(rows) + 1):
        return f"{where} có nhiều địa điểm hơn số mình lấy được trong một lần tra. Đây là {shown} địa điểm trong số đó.\n"
    head = {
        "18_unmerged_provinces": f"Có {total} tỉnh/thành phố giữ nguyên, không sáp nhập với tỉnh khác trong đợt sắp xếp năm 2025",
        "01_list_provinces": f"Danh mục hiện hành có {total} tỉnh/thành phố",
        "02_wards_in_province": f"{where} có {total} {kg_plan.get('params', {}).get('label', 'phường/xã')} theo danh mục hiện hành",
        "05_heritage_in_province": f"Dữ liệu có {total} di sản tại {where}",
        "10_tourism_in_province": f"Dữ liệu có {total} địa điểm du lịch tại {where}",
    }.get(query)
    old_names = {row.get("oldName") for row in rows}
    if query == "04_merger_history" and len(old_names) == 1:
        units = len({row.get("oldUnit") for row in rows})
        # Two communes can share a name; they are different units, not one unit split in two.
        head = f"{old_names.pop()} được chuyển về {total} đơn vị sau sắp xếp" if units == 1 else f"Có {units} đơn vị cũ cùng tên {old_names.pop()}"
    head = head or f"Có {total} kết quả"
    if shown < total:
        head += f", mình liệt kê {shown} " + ("địa điểm sát với câu hỏi nhất" if query == "10_tourism_in_province" else "kết quả đầu")
    return head + ":\n"


def _unknown_provinces(kg_plan: dict, rows: list, known: dict | None = None) -> list[str]:
    """Names with no count; `known` maps pre-2025 provinces to their successor and only drops them from the "not found" line."""
    return [name for name in kg_plan.get("params", {}).get("names", [])
            if not any(province_matches(name, row.get("provinceName", "")) for row in rows) and name not in (known or {})]


def _count_intro(kg_plan: dict, rows: list, legacy: dict | None = None) -> str:
    """Opening line for query 19. Every number in it comes from the verified rows listed below it."""
    params = kg_plan.get("params", {})
    label = params.get("label", "đơn vị hành chính cấp xã")
    unknown = _unknown_provinces(kg_plan, rows, legacy)
    head = f"Không tìm thấy {', '.join(unknown)} trong danh mục tỉnh/thành hiện hành.\n" if unknown else ""
    if params.get("total") and not unknown and not legacy and not params.get("separate"):
        counts = {row["provinceName"]: int(row["count"]) for row in rows}
        return f"Tổng cộng có {sum(counts.values())} {label}.\n"
    if params.get("compare"):
        if len(rows) != 2:
            return head + "Chưa đủ số liệu của cả hai địa phương nên mình không tính chênh lệch.\n"
        first, second = rows
        diff = int(first["count"]) - int(second["count"])
        if not diff:
            return head + f"{first['provinceName']} và {second['provinceName']} có cùng số {label} ({first['count']}):\n"
        more = "nhiều" if diff > 0 else "ít"
        note = "" if more == params["compare"] else f" (không phải {params['compare']} hơn như câu hỏi giả định)"
        return head + f"{first['provinceName']} {more} hơn {second['provinceName']} {abs(diff)} {label}{note}:\n"
    if params.get("exclude") and params.get("top", 1) > 1:
        head += f"Không tính {', '.join(params['exclude'])}, "
    elif params.get("exclude"):
        return head + f"Không tính {', '.join(params['exclude'])}, địa phương có {params.get('extreme', '')} {label} nhất là:\n"
    if params.get("top"):
        ties = f"; có {len(rows)} kết quả vì đồng hạng ở vị trí thứ {params['top']}" if len(rows) > int(params["top"]) else ""
        return head + f"{params['top']} tỉnh/thành có {params.get('extreme', '')} {label} nhất{ties}:\n"
    if params.get("threshold"):
        if len(rows) == 1 and "provinceName" not in rows[0] and rows[0]["count"] == "0":
            return ""
        return head + f"Có {len(rows)} tỉnh/thành có {threshold_label(params)} theo danh mục hiện hành:\n"
    return head


def _identity(row: dict) -> tuple:
    return tuple((key, str(row[key])) for key in _IDENTITY_FIELDS if row.get(key))


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("nonfinite_json_constant")


def _parse_selection(raw: str, registry: dict) -> list[dict]:
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 8192:
        raise ValueError("invalid_output_size")
    text = raw.strip()
    if text.startswith("```"):
        match = re.fullmatch(r"```(?:json)?\s*\n(.*?)\n```", text, re.DOTALL | re.IGNORECASE)
        if match is None:
            raise ValueError("invalid_json_fence")
        text = match.group(1).strip()
    # Small local models may append sentence punctuation to an otherwise exact
    # JSON object. Strip only one final full stop; arbitrary prose stays invalid.
    if text.endswith("}."):
        text = text[:-1]
    try:
        data = json.loads(text, object_pairs_hook=_strict_object, parse_constant=_reject_constant)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("invalid_json") from exc
    if not isinstance(data, dict) or set(data) != {"claim_ids"}:
        raise ValueError("invalid_output_schema")
    ids = data["claim_ids"]
    if not isinstance(ids, list) or len(ids) > 3 or any(not isinstance(item, str) or not item for item in ids):
        raise ValueError("invalid_claim_ids")
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate_claim_id")
    if any(item not in registry for item in ids):
        raise ValueError("unknown_claim_id")
    return [copy.deepcopy(registry[item]) for item in ids]


def _check_result(status: str, reason: str) -> dict:
    rejected = [{"index": None, "claim": None, "reasons": [reason]}] if status == "invalid_output" else []
    return {
        "status": status,
        "supported": [],
        "rejected": rejected,
        "checked_count": 0,
        "supported_count": 0,
        "rejected_count": len(rejected),
        "verification_scope": "extractive_text_and_structured_kg_facts",
        "reason": reason,
    }


def _safe_url(value) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = urlsplit(value.strip())
        if parsed.scheme in {"http", "https"} and parsed.netloc and not parsed.username and not parsed.password:
            return value.strip()
    except ValueError:
        pass
    return None


def _display(value, limit=200) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _asks_count(question: str) -> bool:
    question = question.casefold()
    # "mã (số) bao nhiêu", "Mã tỉnh của Đà Nẵng là bao nhiêu?" ask for a code, not a count.
    if re.search(r"\bmã\b[^?]*\bbao nhiêu\s*[?.!]*$", question):
        return False
    return bool(re.search(r"(?<!mã )(?<!mã số )(?<!năm )\bbao nhiêu\b|\bsố lượng\b", question))


# Topics the datasets do not record; a refusal should name them instead of asking for a fuller name.
_MISSING_TOPICS = [("dân số", "dân số"), ("diện tích", "diện tích"), ("giá vé|vé vào|vé tham quan|bao nhiêu tiền|chi phí", "giá vé, chi phí"),
                   ("đặc sản|món ăn|ẩm thực", "đặc sản, ẩm thực"), ("thời tiết|khí hậu|mùa nào|tháng nào", "thời tiết, mùa du lịch"),
                   ("giờ mở cửa|mấy giờ", "giờ mở cửa"), ("trung tâm hành chính|trụ sở", "trung tâm hành chính, trụ sở cơ quan")]


def _missing_topic(question: str) -> str | None:
    question = question.casefold()
    return next((label for pattern, label in _MISSING_TOPICS if re.search(rf"\b(?:{pattern})\b", question)), None)


_ASKS_DESCRIPTION = re.compile(r"\b(?:giới thiệu|mô tả|kể về|có gì|đáng|nổi bật|đặc điểm|lịch sử|ý nghĩa|hoạt động|kiến trúc)\b", re.I)
_CLAUSE_CUE = re.compile(r"\b(?:bao nhiêu|mấy|gì|nào|đâu|không)\b")
_COUNT_QUERIES = {"11_province_count": "tỉnh", "12_legacy_province_count": "tỉnh", "13_ward_count_in_province": None,
                  "16_ward_count_national": None, "17_ward_count_extreme": None, "19_ward_count_by_province": None, "21_legacy_unit_count": None}


def _clause_aspect(clause: str):
    count = re.search(r"\b(?:bao nhiêu|mấy|số lượng)\s+(tỉnh|phường|xã|đặc khu|đơn vị)", clause)
    if count:
        return ("count", count[1])
    if re.search(r"\bmã\b", clause):
        return ("code",)
    if re.search(r"\b(?:sáp nhập|sắp xếp|trước đây|cũ)\b", clause):
        return ("merger",)
    if re.search(r"\b(?:du lịch|tham quan|địa điểm|di sản|di tích)\b", clause):
        return ("tourism",)
    if re.search(r"\bthuộc\s+(?:tỉnh|thành phố)?\s*(?:nào|đâu)\b", clause):
        return ("province",)
    return None


def _asked_clauses(question: str) -> list[str]:
    clauses = [part.strip(" ?.!") for part in re.split(r"\s*(?:,|;|\bvà\b|\bcòn\b)\s*", question.casefold())]
    return [part for part in clauses if _CLAUSE_CUE.search(part)]


def _count_required(question: str, kg_plan: dict) -> bool:
    """A compound question answered by a non-count query ("sáp nhập vào đâu và có bao nhiêu xã") is checked clause by clause instead."""
    if kg_plan.get("query") == "07_kg_statistics":
        return True
    return _asks_count(question) and (kg_plan.get("query") in _COUNT_QUERIES or len(_asked_clauses(question)) < 2)


def _uncovered_clauses(question: str, kg_plan: dict, supported_fields: set, supported: list) -> list[str]:
    """Each asked part of "X có bao nhiêu phường và bao nhiêu xã?" must be backed by a checked claim."""
    asked = [(part, _clause_aspect(part)) for part in _asked_clauses(question)]
    if len(asked) < 2:
        return []
    query, params = kg_plan.get("query"), kg_plan.get("params", {})
    kinds = str(params.get("kind", ""))
    rag_used = any(claim.get("mode") != "fact" for claim in supported)

    def covered(aspect) -> bool:
        if aspect[0] == "count":
            if params.get("both") and aspect[1] == "tỉnh":
                return len(supported) >= 2
            if params.get("separate"):
                return any(aspect[1] + " thuộc " in claim["text"] for claim in supported)
            if query not in _COUNT_QUERIES or "count" not in supported_fields:
                return False
            if _COUNT_QUERIES[query] or aspect[1] == "tỉnh":
                return _COUNT_QUERIES[query] == aspect[1]
            return not kinds or aspect[1] == "đơn vị" or f"{aspect[1]} " in kinds.split("|")
        if aspect[0] == "code":
            return bool({"code", "newCode"} & supported_fields)
        if aspect[0] == "merger":
            return query in {"04_merger_history", "14_merged_from", "15_district_conversion", "18_unmerged_provinces"} or {"oldName", "newName"} <= supported_fields
        if aspect[0] == "tourism":
            return query in {"05_heritage_in_province", "10_tourism_in_province"} or rag_used
        return "provinceName" in supported_fields or query in {"03_unit_by_code", "09_unit_at_time", "04_merger_history", "14_merged_from"}

    return [part for part, aspect in asked if aspect and not covered(aspect)]


class AnswerService:
    def __init__(self, processor, generator, max_evidence=6, min_rag_score=.70, checker=None):
        if type(max_evidence) is not int or not 1 <= max_evidence <= 12:
            raise ValueError("max_evidence phải nằm trong [1, 12]")
        if type(min_rag_score) not in {float, int} or not math.isfinite(min_rag_score) or not -1 <= min_rag_score <= 1:
            raise ValueError("min_rag_score phải nằm trong [-1, 1]")
        self.processor = processor
        self.generator = generator
        self.max_evidence = max_evidence
        self.min_rag_score = min_rag_score
        self.checker = checker or CrossChecker()

    def _refresh_kg(self, processed: dict, evidence: list[dict]) -> None:
        plan = processed.get("plan", {}).get("kg")
        if not plan:
            return
        service = getattr(self.processor, "kg_service", None)
        if service is None:
            raise ValueError("kg_service_unavailable")
        rows = service.execute(plan["query"], plan.get("params", {}))
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError("invalid_refreshed_kg_rows")
        filter_rows = getattr(self.processor, "filter_kg_rows", None)
        if callable(filter_rows):
            rows = filter_rows(rows, processed.get("classification", {}).get("domain", ""), plan["query"])
        previous = processed.get("kg_results", [])
        before = {_identity(row) for row in previous}
        after = {_identity(row) for row in rows}
        if before != after:
            raise ValueError("kg_snapshot_membership_changed")
        current = {}
        for row in rows:
            identity = _identity(row)
            if identity:
                current.setdefault(identity, []).append(row)
        for entry in evidence:
            if entry.get("kind") != "kg":
                continue
            facts = entry.get("facts", {})
            identity = _identity(facts) if isinstance(facts, dict) else ()
            candidates = current.get(identity, []) if identity else []
            if len(candidates) == 1:
                entry["current_facts"] = dict(candidates[0])
            else:
                entry["current_facts"] = {}

    def answer(self, question: str, top_k: int = 5) -> dict:
        started = perf_counter()
        processed = self.processor.process(question, top_k=top_k)
        question = processed.get("question", question)
        warnings = list(processed.get("warnings", []))
        timings = {
            "question_processing": round((perf_counter() - started) * 1000, 3),
            "generation": 0.0,
            "kg_refresh": 0.0,
            "cross_check": 0.0,
            "total": 0.0,
        }
        base = {
            "question": question,
            "classification": processed.get("classification", {}),
            "plan": processed.get("plan", {}),
            "effective_route": processed.get("effective_route"),
            "retrieval_status": processed.get("status"),
        }

        topic = _missing_topic(question)

        def abstain(reason: str, check_status="insufficient_evidence", cross_check=None):
            timings["total"] = round((perf_counter() - started) * 1000, 3)
            return {
                **base,
                "status": "abstained",
                "answer": {
                    "unsupported_constraints": "Dữ liệu không đủ để kiểm tra điều kiện thời gian hay khoảng cách trong câu này. Bạn có thể hỏi mã đơn vị, tỉnh trực thuộc, hoặc tra mã theo một ngày cụ thể. Tìm theo bán kính thì cần tọa độ, mà dữ liệu hiện chưa có.",
                    "out_of_scope": "Câu này nằm ngoài phần mình tra được. Mình chỉ có dữ liệu về địa giới hành chính trước và sau đợt sắp xếp năm 2025, cùng các điểm du lịch trong nước.",
                    "missing_verified_code": "Không có bản ghi nào khớp mã và điều kiện bạn đưa. Bạn xem lại mã, hoặc đổi ngày hay tỉnh cần tra nhé.",
                    "no_eligible_evidence": "Mình không tìm thấy dữ liệu khớp với câu này. Bạn thử ghi rõ tên đơn vị kèm tỉnh, hoặc hỏi theo mã nhé.",
                }.get(reason, "Mình chưa đủ dữ liệu để trả lời chắc câu này.")
                if not (topic and reason in {"no_eligible_evidence", "missing_verified_count"}) else
                f"Dữ liệu của mình chưa có thông tin về {topic}. Mình chỉ tra được tỉnh, phường xã, lịch sử sáp nhập và điểm du lịch.",
                "citations": [],
                "claims": [],
                "cross_check": cross_check or _check_result(check_status, reason),
                "warnings": list(dict.fromkeys([*warnings, reason])),
                "llm": self.generator.status(),
                "timings_ms": dict(timings),
            }

        reference = recognize_administrative_code(question)
        if processed.get("plan", {}).get("clarification") or reference.status == "clarify":
            result = abstain("ambiguous_identifier")
            result.update(status="needs_clarification", answer=processed.get("plan", {}).get("clarification") or clarification_for_code(reference))
            return result
        if processed.get("status") == "out_of_scope":
            return abstain("out_of_scope")
        unsupported = processed.get("plan", {}).get("constraints", {}).get("unsupported") or []
        unread = [item.split(": ", 1)[1] for item in unsupported if str(item).startswith("điều kiện chưa hỗ trợ: ")] \
            if isinstance(unsupported, list) else []
        if unread:
            result = abstain("unsupported_condition")
            result["answer"] = (f"Dữ liệu không có điều kiện “{unread[0]}”, nên mình không đưa ra con số kẻo sai. "
                                "Mình đếm được số tỉnh hiện nay hoặc trước sắp xếp, tỉnh đã hay chưa sáp nhập, "
                                "tách riêng tỉnh với thành phố, và số phường, xã, đặc khu.")
            return result
        if processed.get("status") == "unsupported_constraints" or unsupported:
            return abstain("unsupported_constraints")
        planned_kg = processed.get("plan", {}).get("kg") or {}
        structured_code = planned_kg.get("query") in {"03_unit_by_code", "09_unit_at_time"}
        if reference.code and (not structured_code or planned_kg.get("params", {}).get("code") != reference.code):
            return abstain("missing_verified_code")
        if planned_kg.get("params", {}).get("code") and not processed.get("kg_results"):
            return abstain("missing_verified_code")
        if structured_code:
            rows = processed.get("kg_results", [])
            if any(validate_code_facts(row, planned_kg.get("params", {})) for row in rows):
                return abstain("missing_verified_code")
            if len(rows) != 1:
                result = abstain("ambiguous_code_records")
                result.update(status="needs_clarification", answer="Mã này khớp nhiều bản ghi. Bạn thêm ngày và tỉnh cần tra để mình tìm đúng đơn vị nhé.")
                return result
        if planned_kg and _count_required(question, planned_kg):
            if not any(isinstance(row, dict) and str(row.get("count", "")).isdigit() for row in processed.get("kg_results", [])):
                return abstain("missing_verified_count")
        # Only direct, exact ward lookups can reuse the deterministic fact renderer.
        # A name shared by multiple provinces requires clarification.
        if planned_kg.get("query") == "08_entity_facts":
            keyword = planned_kg["params"].get("keyword", "")
            direct = re.fullmatch(r"((?:phường|xã|đặc khu) .+?) thuộc (?:tỉnh|thành phố) nào[?.!]*", question.strip(), re.I)
            if direct and direct[1].casefold() == keyword.casefold():
                matches = [row for row in processed.get("kg_results", [])
                           if str(row.get("name", "")).casefold() == keyword.casefold()
                           and str(row.get("type", "")).endswith("#Ward")]
                if len(matches) > 1:
                    result = abstain("ambiguous_ward_name")
                    result.update(status="needs_clarification", answer="Có nhiều đơn vị trùng tên. Bạn cho biết thêm tỉnh hoặc mã hành chính nhé.")
                    return result
                if len(matches) == 1 and matches[0].get("code") and matches[0].get("provinceName"):
                    processed = {**processed, "kg_results": matches}
                    structured_code = True
        evidence_input = {**processed, "rag_results": []} if structured_code else processed
        evidence = build_evidence(evidence_input, max_evidence=self.max_evidence, min_rag_score=self.min_rag_score)
        if not evidence:
            return abstain("no_eligible_evidence")
        if structured_code:
            entry = evidence[0]
            facts = entry["facts"]
            fields = [field for field in ("name", "code", "provinceName", "snapshotDate", "validFrom", "validTo") if facts.get(field)]
            text = render_administrative_lookup(facts, fields)
            entry["text"] = text
            entry["allowed_claims"] = [{
                "claim_id": entry["id"] + "-C01", "mode": "fact", "template": "administrative_code_lookup",
                "text": text, "evidence_ids": [entry["id"]], "fields": fields,
                "fact_checks": [{"evidence_id": entry["id"], "field": field, "value": facts[field]} for field in fields],
            }]
        registry = {}
        for entry in evidence:
            for claim in entry.get("allowed_claims", []):
                claim_id = claim.get("claim_id") if isinstance(claim, dict) else None
                if not isinstance(claim_id, str) or not claim_id or claim_id in registry:
                    return abstain("invalid_claim_registry", "invalid_output")
                registry[claim_id] = claim
        if not registry:
            return abstain("no_eligible_claims")
        kg_claims = [claim for entry in evidence if entry.get("kind") == "kg" for claim in entry.get("allowed_claims", [])]
        kg_only = not structured_code and planned_kg.get("query") in _KG_ONLY_QUERIES and bool(kg_claims)
        addressed = []
        if planned_kg.get("query") == "08_entity_facts" and ASKS_ADDRESS.search(question):
            # The address is a recorded field; the model may otherwise pick a descriptive sentence instead.
            addressed = kg_claims = [claim for claim in kg_claims if {"address", "currentAddress"} & set(claim["fields"])]
            kg_only = bool(addressed) and len(_asked_clauses(question)) < 2 and not _ASKS_DESCRIPTION.search(question)
        if structured_code:
            claims = list(registry.values())
        elif kg_only:
            claims = kg_claims
        elif processed.get("plan", {}).get("recognition_of"):
            claims = list(registry.values())[:3]  # every sentence here names the recognition and its year
        else:
            generation_started = perf_counter()
            raw = self.generator.generate(build_messages(question, evidence))
            timings["generation"] = round((perf_counter() - generation_started) * 1000, 3)
            try:
                claims = _parse_selection(raw, registry)
            except ValueError as exc:
                return abstain(str(exc), "invalid_output")
            claims = addressed + [claim for claim in claims if claim not in addressed]
        if not claims:
            return abstain("model_selected_no_claims")
        refresh_started = perf_counter()
        try:
            self._refresh_kg(processed, evidence)
        except Exception as exc:
            timings["kg_refresh"] = round((perf_counter() - refresh_started) * 1000, 3)
            warnings.append("KG không thể xác nhận lại cùng tập minh chứng trước khi trả lời.")
            reason = str(exc) if isinstance(exc, ValueError) and str(exc) in {"kg_service_unavailable", "invalid_refreshed_kg_rows", "kg_snapshot_membership_changed"} else "kg_refresh_failed:" + type(exc).__name__
            return abstain(reason)
        timings["kg_refresh"] = round((perf_counter() - refresh_started) * 1000, 3)
        check_started = perf_counter()
        checked = self.checker.verify(claims, evidence, question=question, plan=processed.get("plan"))
        checked["kg_rechecked"] = bool(processed.get("plan", {}).get("kg"))
        timings["cross_check"] = round((perf_counter() - check_started) * 1000, 3)
        supported = checked.get("supported", [])
        if not supported:
            return abstain("cross_check_rejected_all_claims", cross_check=checked)
        supported_fields = {
            check["field"]
            for claim in supported if claim.get("mode") == "fact"
            for check in claim.get("fact_checks", [])
            if isinstance(check, dict) and isinstance(check.get("field"), str)
        }
        requested_code = planned_kg.get("params", {}).get("code")
        if requested_code is not None and not any(
            check.get("field") in {"code", "newCode"} and str(check.get("value")) == str(requested_code)
            for claim in supported if claim.get("mode") == "fact"
            for check in claim.get("fact_checks", []) if isinstance(check, dict)
        ):
            return abstain("missing_requested_fact(code)")
        if planned_kg and _count_required(question, planned_kg):
            if "count" not in supported_fields:
                return abstain("missing_requested_fact(count)")
        query_text = question.casefold()
        requested_fields = {}
        if re.search(r"\bloại\s+di\s+sản\b", query_text):
            requested_fields["type"] = "loại di sản"
        # "Tỉnh có mã 01 là tỉnh nào?": a two-digit code names the province itself, so its name is the answer.
        names_province = len(str(requested_code or "")) == 2 and any(
            check.get("field") == "name" and re.match(r"(?:Tỉnh|Thành phố) ", str(check.get("value", "")))
            for claim in supported if claim.get("mode") == "fact" for check in claim.get("fact_checks", []) if isinstance(check, dict))
        if not names_province and any(term in query_text for term in ("thuộc tỉnh", "thuộc thành phố", "tỉnh nào", "thành phố nào")):
            requested_fields["provinceName"] = "tỉnh/thành phố trực thuộc"
        if any(term in query_text for term in ("hiệu lực từ", "bắt đầu hiệu lực", "ngày có hiệu lực")):
            requested_fields["validFrom"] = "mốc bắt đầu hiệu lực"
        if any(term in query_text for term in ("hết hiệu lực", "kết thúc hiệu lực", "hiệu lực đến")):
            requested_fields["validTo"] = "mốc kết thúc hiệu lực"
        if {"oldName", "newName"} <= supported_fields or planned_kg.get("query") in {"14_merged_from", "17_ward_count_extreme", "18_unmerged_provinces", "19_ward_count_by_province", "20_merged_provinces"}:
            # "Tỉnh X sau sáp nhập thuộc tỉnh nào?" / "X sáp nhập từ tỉnh nào?" are answered by the unit names themselves.
            requested_fields.pop("provinceName", None)
        missing_fields = {field: label for field, label in requested_fields.items() if field not in supported_fields}
        if topic:
            missing_fields["unavailable_topic"] = topic
        uncovered = [] if topic else _uncovered_clauses(question, planned_kg, supported_fields, supported)
        if uncovered:
            missing_fields["clause"] = "ý " + ", ".join(f"“{part}”" for part in uncovered)
        if planned_kg.get("query") == "10_tourism_in_province" and re.search(r"\b(bãi biển|chùa|bảo tàng|tâm linh|thác nước)\b", query_text):
            missing_fields["category"] = "loại địa điểm yêu cầu (danh sách chỉ lọc theo tỉnh)"
        if structured_code and reference.descriptive:
            missing_fields["description"] = "phần mô tả hoặc thông tin mở rộng ngoài tra cứu mã"
        if structured_code and missing_fields:
            checked["question_constraints_checked"] = False
        for field in missing_fields:
            warnings.append(f"missing_requested_fact({field})")
        if checked.get("rejected"):
            warnings.append("Một số mệnh đề đã bị loại vì không khớp minh chứng hoặc KG hiện tại.")
        records = {entry["id"]: entry for entry in evidence}
        numbers = {}
        rendered = []
        citations = []
        for claim in supported:
            markers = []
            for evidence_id in claim["evidence_ids"]:
                entry = records[evidence_id]
                url = _safe_url(entry.get("source_url"))
                # Several passages of one web page share a citation number; KG rows stay separate.
                key = ("rag", url) if entry.get("kind") == "rag" and url else evidence_id
                if key not in numbers:
                    number = len(numbers) + 1
                    numbers[key] = number
                    citations.append({
                        "number": number,
                        "evidence_id": evidence_id,
                        "evidence_ids": [evidence_id],
                        "kind": entry.get("kind"),
                        "title": entry.get("title", ""),
                        "source": entry.get("source", ""),
                        "source_url": _safe_url(entry.get("source_url")),
                        "source_record_ids": entry.get("source_record_ids", []),
                        "source_verified": entry.get("source_verified") is True,
                    })
                elif evidence_id not in citations[numbers[key] - 1]["evidence_ids"]:
                    # Keep every merged passage traceable from its shared citation.
                    citations[numbers[key] - 1]["evidence_ids"].append(evidence_id)
                markers.append(f"[{numbers[key]}]")
            rendered.append(claim["text"] + " " + "".join(markers))
        partial = bool(checked.get("rejected")) or processed.get("status") == "partial" or bool(missing_fields)
        kg_plan = processed.get("plan", {}).get("kg") or {}
        entities = {
            str(row.get("entity") or row.get("unit") or row.get("heritage") or row.get("ward"))
            for row in processed.get("kg_results", [])
            if row.get("entity") or row.get("unit") or row.get("heritage") or row.get("ward")
        }
        ambiguous = kg_plan.get("query") == "08_entity_facts" and len(entities) > 1
        if ambiguous:
            partial = True
            warnings.append("ambiguous_entity")
            warnings.append("Tên được hỏi khớp với nhiều thực thể; cần thêm địa phương hoặc mã để xác định thực thể mong muốn.")
        referenced_kg = {item["evidence_id"] for item in citations if item["kind"] == "kg"}
        available = list_size(processed.get("kg_results", []))
        requested = processed.get("plan", {}).get("requested_limit", available)
        if kg_plan.get("query") in _LIST_QUERIES and len(referenced_kg) < requested:
            partial = True
            warnings.append("Đây chưa phải danh sách đầy đủ, chỉ gồm các bản ghi được chọn.")
            warnings.append("evidence_truncated")
        sources = []
        for citation in citations:
            title = _display(citation["title"] or citation["source"] or "Minh chứng truy xuất")
            if citation["source_url"]:
                location = citation["source_url"]
            elif citation["kind"] == "kg":
                source = _display(citation["source"] or "Đồ thị tri thức cục bộ")
                count = len(citation["source_record_ids"])
                location = f"dữ liệu tra cứu; {source}" + (f" ({count} bản ghi nguồn)" if count else "")
            else:
                location = "tài liệu trong bộ dữ liệu cục bộ"
            sources.append(f"[{citation['number']}] {title} — {location}")
        introduction = "Tên bạn hỏi trùng với nhiều nơi. Bạn cho mình thêm tỉnh hoặc mã để tìm đúng nhé. Các kết quả tìm được:\n" if ambiguous else ""
        if kg_plan.get("query") in _LIST_QUERIES and not ambiguous:
            introduction = _list_intro(kg_plan, processed.get("kg_results", []), len(referenced_kg))
        elif kg_plan.get("query") == "19_ward_count_by_province":
            legacy = processed.get("plan", {}).get("legacy_names", {})
            introduction = _count_intro(kg_plan, processed.get("kg_results", []), legacy)
            if _unknown_provinces(kg_plan, processed.get("kg_results", [])):
                partial = True
                warnings.append("unknown_province")
        introduction = "".join(note + "\n" for note in processed.get("plan", {}).get("notes", [])) + introduction
        capped = kg_plan.get("query") == "10_tourism_in_province" and len(processed.get("kg_results", [])) >= kg_plan.get("params", {}).get("limit", float("inf"))
        if capped:
            partial = True
            warnings.append("tourism_query_limit")
        if requested > available and kg_plan.get("query") in _LIST_QUERIES and not capped:
            introduction = f"Dữ liệu chỉ có {available} kết quả, ít hơn {requested} như bạn hỏi.\n" + introduction
        if missing_fields:
            introduction = "Mình chưa xác nhận được " + ", ".join(missing_fields.values()) + " từ dữ liệu. Phần tra được:\n" + introduction
        body = rendered[0] if len(rendered) == 1 else "\n".join("• " + line for line in rendered)
        text = introduction + body + "\n\nNguồn minh chứng:\n" + "\n".join(sources)
        timings["total"] = round((perf_counter() - started) * 1000, 3)
        return {
            **base,
            "status": "partial" if partial else "answered",
            "answer": text,
            "citations": citations,
            "claims": supported,
            "cross_check": checked,
            "generation_mode": "structured_kg" if structured_code or kg_only else "llm_claim_selection",
            "warnings": list(dict.fromkeys(warnings)),
            "llm": self.generator.status(),
            "timings_ms": timings,
        }
