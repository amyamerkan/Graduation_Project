from __future__ import annotations

import re

from .normalization import clean_text
from .address_conversion import parse_conversion
from .administrative_codes import recognize_administrative_code, fold_query


def resolve_question(question: str, history: list[dict]) -> dict:
    question = clean_text(question)
    # A complete former address is self-contained, even when a name folds to "no".
    if recognize_administrative_code(question).status != "none" or parse_conversion(question):
        return {"question": question, "resolved": False, "needs_context": False}
    reference = re.compile(r"\b(?:don vi do|phuong do|xa do|ma do|noi do|o do|di san do|dia diem do|no)\b")
    short = fold_query(question).strip(" ?.!") in {"o dau", "thuoc tinh nao", "co gia tri gi", "con lich su thi sao"}
    if not reference.search(fold_query(question)) and not short:
        return {"question": question, "resolved": False, "needs_context": False}
    previous_index = next((index for index in range(len(history) - 1, -1, -1) if history[index].get("role") == "user"), None)
    previous = clean_text(history[previous_index].get("content")) if previous_index is not None else ""
    if not previous:
        return {"question": question, "resolved": False, "needs_context": True}
    # Resolve a chain of user follow-ups without borrowing any entity or code
    # from assistant answers. Stop at an unresolved/ambiguous user turn.
    prior_resolution = resolve_question(previous, history[:previous_index])
    if prior_resolution["needs_context"]:
        return {"question": question, "resolved": False, "needs_context": True}
    previous = prior_resolution["question"]
    code = recognize_administrative_code(previous)
    quoted = re.search(r'[“"]([^”"]+)[”"]', previous)
    if code.status == "clarify":
        return {"question": question, "resolved": False, "needs_context": True}
    if code.code:
        topic = "đơn vị có mã " + code.code
        from .router import _dated_unit_plan, _extract_constraints
        if _extract_constraints(previous)["temporal"] and not _extract_constraints(question)["temporal"]:
            dated = _dated_unit_plan(previous, code.code)
            if not dated or not dated["params"].get("as_of"):
                return {"question": question, "resolved": False, "needs_context": True}
            topic += " ngày " + dated["params"]["as_of"]
    elif quoted:
        topic = quoted.group(1)
    else:
        from .router import _extract_entity_keyword

        topic = _extract_entity_keyword(previous)
    if not topic or len(topic) > 120:
        return {"question": question, "resolved": False, "needs_context": True}
    resolved = f"{topic} {question}" if short else question
    if not short:
        for match in reversed(list(reference.finditer(fold_query(question)))):
            resolved = resolved[:match.start()] + topic + resolved[match.end():]
    return {"question": resolved, "resolved": True, "needs_context": False}


_EXAMPLES = "Ví dụ: “00008 thuộc địa phương nào?”, “Tỉnh Hà Giang sau sáp nhập thuộc tỉnh nào?” hoặc “Giới thiệu Hồ Hoàn Kiếm”."
_SMALL_TALK = [
    (re.compile(r"(?:xin )?chao(?: ban| bot| viego| tri viet| ad)?(?: nhe| a)?|hi|hello|alo|hey"),
     "Chào bạn, mình là VieGo. Mình tra cứu địa giới hành chính trước và sau sắp xếp năm 2025, và các điểm du lịch trong nước. " + _EXAMPLES),
    (re.compile(r"(?:cam on|thank(?:s| you)|tks|ok cam on)(?: ban| nhieu| nhe| nha)*"),
     "Không có gì nha. Cần tra thêm nơi nào thì cứ hỏi mình."),
    (re.compile(r"(?:ban la ai|ban la gi|ban (?:co the )?lam (?:duoc )?gi|ban giup (?:duoc )?gi|viego la gi|tri viet la gi|huong dan|help)"),
     "Mình là VieGo. Mình tra được mã đơn vị hành chính, nơi một đơn vị cũ chuyển về sau sắp xếp, và thông tin điểm du lịch. "
     "Câu trả lời nào cũng có ghi nguồn để bạn xem lại. " + _EXAMPLES),
    (re.compile(r"(?:tam biet|bye|goodbye)(?: ban| nhe)*"), "Tạm biệt bạn nha."),
]


def small_talk_reply(question: str) -> str | None:
    """Canned replies for greetings/thanks so they skip retrieval and the LLM."""
    folded = " ".join(re.sub(r"[^\w\s]", " ", fold_query(clean_text(question))).split())
    return next((reply for pattern, reply in _SMALL_TALK if pattern.fullmatch(folded)), None)
