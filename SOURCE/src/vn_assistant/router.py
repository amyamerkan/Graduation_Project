from __future__ import annotations

import csv
import json
import re
from datetime import date
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report
from sklearn.pipeline import FeatureUnion, Pipeline

from .normalization import clean_text, expand_domain_terms
from .domain_scope import contains_intangible
from .administrative_codes import (recognize_administrative_code, clarification_for_code,
                                   code_location_constraint, code_location_constraints, fold_query)


_TEMPORAL_LITERAL = r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|(?:năm|giai đoạn)\s+\d{4}(?:\s*[-–]\s*\d{4})?)\b"
# "Now" names the latest catalogue, which every name/code KG query already restricts to; it is not an open time constraint.
_COUNTRY = {"viet nam", "nuoc viet nam", "nuoc ta", "ca nuoc", "dat nuoc", "toan quoc"}
_PREFIX_WORDS = re.compile(r"^(?:huyện|thành phố|đảo)\s+", re.I)
_PRESENT_TIME = re.compile(r"\b(?:hiện nay|hiện tại|bây giờ|(?<!mấy )giờ(?! (?:mở|đóng))|hiện(?= (?:ở|nằm|thuộc|tọa lạc)\b))\b", re.I)
# The archipelagos exist in the data only as administrative units (đặc khu); no tourism page describes them.
_ARCHIPELAGO = re.compile(r"\b(?:Hoàng Sa|Trường Sa)\b", re.I)
# The year or date a place was recognised is a fact of its description, not a time filter on administrative data.
# "Trước sáp nhập Nghệ An có…": when the count was taken, not part of the name that follows.
_TIME_PHRASE = re.compile(r"\b(?:trước đây|(?:trước|sau)\s+(?:khi\s+|đợt\s+)?(?:(?:được|bị)\s+)?(?:sáp nhập|sắp xếp|gộp|hợp nhất)(?!\s+(?:với|vào|từ|thành)\b)(?:\s+năm\s+2025)?"
                          r"|(?:trước|sau)\s+(?:năm\s+)?2025|(?:(?:tính đến|đến|vào|tại|từ)\s+)?(?:ngày\s+)?0?1/0?7/2025)(?!\w)\s*,?", re.I)
_RECOGNITION_YEAR = re.compile(r"(?=.*\b(?:năm nào|khi nào|năm bao nhiêu|ngày nào)\b).*\b(?:unesco|công nhận|ghi danh|xếp hạng|di sản[^?]*thế giới)\b", re.I)
_AFTER_REFORM = re.compile(r"\bsau\s+(?:khi\s+|đợt\s+)?(?:(?:được|bị)\s+)?(?:sáp nhập|sắp xếp|gộp|hợp nhất)|\bsau\s+(?:năm\s+)?2025\b", re.I)
_REFORM_DATE = re.compile(r"\b(?:năm\s+2025|0?1/0?7/2025|(?:tháng\s+)?0?7/2025|2025-07-01|sau\s+2025)\b", re.I)
_RELATIVE_TIME_TERMS = ("hôm qua", "hôm nay", "ngày mai", "tuần trước", "tuần sau", "tháng trước", "tháng sau", "năm trước", "năm sau", "năm ngoái", "gần đây", "mới đây", "hiện nay", "hiện tại", "bây giờ")


@dataclass
class Classification:
    question: str
    route: str
    domain: str
    route_confidence: float
    domain_confidence: float
    method: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _features() -> FeatureUnion:
    return FeatureUnion([
        ("word", TfidfVectorizer(ngram_range=(1, 2), min_df=1, max_features=25000, sublinear_tf=True)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, max_features=25000, sublinear_tf=True)),
    ])


def _pipeline() -> Pipeline:
    return Pipeline([
        ("features", _features()),
        ("classifier", LogisticRegression(max_iter=2500, class_weight="balanced", random_state=42)),
    ])


def _read_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def train_router(train_path: str | Path, model_path: str | Path, report_path: str | Path | None = None) -> dict[str, Any]:
    rows = _read_csv(train_path)
    questions = [expand_domain_terms(row["question"]) for row in rows]
    route_model = _pipeline().fit(questions, [row["route"] for row in rows])
    domain_model = _pipeline().fit(questions, [row["domain"] for row in rows])
    artifact = {"route_model": route_model, "domain_model": domain_model, "version": "1.1.0",
                "supported_domains": sorted({row["domain"] for row in rows})}
    output = Path(model_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, output)
    report = {"training_rows": len(rows), "route_labels": sorted({row["route"] for row in rows}), "domain_labels": sorted({row["domain"] for row in rows})}
    if report_path:
        Path(report_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def evaluate_router(model_path: str | Path, test_path: str | Path, report_path: str | Path) -> dict[str, Any]:
    router = QuestionRouter(model_path)
    rows = _read_csv(test_path)
    details = []
    route_ok = domain_ok = joint_ok = 0
    expected_routes: list[str] = []
    predicted_routes: list[str] = []
    expected_domains: list[str] = []
    predicted_domains: list[str] = []
    for row in rows:
        result = router.classify(row["question"])
        current_route_ok = result.route == row["route"]
        current_domain_ok = result.domain == row["domain"]
        route_ok += int(current_route_ok)
        domain_ok += int(current_domain_ok)
        joint_ok += int(current_route_ok and current_domain_ok)
        expected_routes.append(row["route"])
        predicted_routes.append(result.route)
        expected_domains.append(row["domain"])
        predicted_domains.append(result.domain)
        details.append({**result.to_dict(), "expected_route": row["route"], "expected_domain": row["domain"]})
    n = max(len(rows), 1)
    report = {
        "cases": len(rows), "route_accuracy": route_ok / n, "domain_accuracy": domain_ok / n,
        "joint_accuracy": joint_ok / n,
        "route_metrics": classification_report(expected_routes, predicted_routes, output_dict=True, zero_division=0),
        "domain_metrics": classification_report(expected_domains, predicted_domains, output_dict=True, zero_division=0),
        "details": details,
    }
    if router.artifact:
        questions = [expand_domain_terms(row["question"]) for row in rows]
        raw_routes = router.artifact["route_model"].predict(questions)
        raw_domains = router.artifact["domain_model"].predict(questions)
        report["model_without_rules"] = {
            "route_accuracy": sum(a == b for a,b in zip(expected_routes, raw_routes)) / n,
            "domain_accuracy": sum(a == b for a,b in zip(expected_domains, raw_domains)) / n,
            "scope": "Raw Logistic Regression predictions before deterministic routing rules",
        }
    output = Path(report_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


class QuestionRouter:
    def __init__(self, model_path: str | Path):
        self.model_path = Path(model_path)
        self.artifact = joblib.load(self.model_path) if self.model_path.exists() else None

    def match_tourism_places(self, question: str) -> list[str]:
        artifact = self.artifact or {}
        lowered = question.casefold()
        names = [name for name in artifact.get("tourism_entities", []) if name.casefold() in lowered]
        for alias, destinations in artifact.get("tourism_aliases", {}).items():
            # "Vịnh Hạ Long" named in full must not pull in every other place whose name contains "Hạ Long".
            if alias.casefold() in lowered and not any(alias.casefold() in name.casefold() for name in names):
                names.extend(destinations)
        return sorted(set(names))

    def classify(self, question: str) -> Classification:
        question = clean_text(question)
        if not question:
            raise ValueError("Câu hỏi không được để trống")
        reference = recognize_administrative_code(question)
        if reference.status != "none":
            route = "hybrid" if reference.descriptive and re.search(r"\bmô tả\b", question, re.I) else "kg"
            return Classification(question, route, "administration", 1.0, 1.0, "administrative_code_rule")
        if self.artifact:
            expanded = expand_domain_terms(question)
            route_model = self.artifact["route_model"]
            domain_model = self.artifact["domain_model"]
            route = str(route_model.predict([expanded])[0])
            domain = str(domain_model.predict([expanded])[0])
            route_conf = float(route_model.predict_proba([expanded]).max())
            domain_conf = float(domain_model.predict_proba([expanded]).max())
            rule_route, rule_domain = self._rules(question)
            supported = set(self.artifact.get("supported_domains", ("law", "administration", "heritage", "tourism")))
            if rule_domain not in supported:
                rule_domain = "tourism" if rule_domain == "heritage" and "tourism" in supported else "administration" if rule_domain == "law" and "administration" in supported else None
            if "tourism" in supported and self.match_tourism_places(question) and not re.search(r"\b(?:phường|xã|mã|sáp nhập|đặc khu)\b", question, re.I):
                rule_domain = "tourism"
            if _ARCHIPELAGO.search(question) and "administration" in supported:
                rule_domain = "administration"
            if rule_route:
                route, route_conf = rule_route, 0.70
            if rule_domain:
                domain, domain_conf = rule_domain, 0.70
            return Classification(question, route, domain, route_conf, domain_conf, "tfidf_logistic_regression")
        route, domain = self._rules(question)
        if _ARCHIPELAGO.search(question):
            domain = "administration"
        return Classification(question, route or "rag", domain or "tourism", 0.55, 0.55, "rule_fallback")

    @staticmethod
    def _rules(question: str) -> tuple[str | None, str | None]:
        lowered = expand_domain_terms(question).lower()
        law = any(term in lowered for term in ("luật", "điều luật", "quy định", "pháp luật", "thẩm quyền"))
        heritage = any(term in lowered for term in ("di sản", "di tích", "bảo tàng", "unesco", "ca trù", "nhã nhạc", "mỹ sơn", "hội an", "cố đô huế"))
        tourism = any(term in lowered for term in ("du lịch", "tham quan", "điểm đến", "lịch trình", "mùa nào", "tháng mấy"))
        administration = any(term in lowered for term in ("địa giới", "đơn vị hành chính", "danh mục hành chính", "sáp nhập", "sắp xếp", "đặc khu", "phường", "xã", "tỉnh", "huyện", "quận", "mã hành chính", "cư trú", "tạm trú", "dịch vụ công", "thủ tục", "ủy ban nhân dân"))
        administration = administration or bool(re.search(r"\bmã(?:\s+(?:số|hành chính))?\s*[:#]?\s*\d{2,6}\b", lowered))
        domain = "law" if law else "heritage" if heritage else "tourism" if tourism else "administration" if administration else None
        hard_fact = any(term in lowered for term in ("mã ", "thuộc", "nằm ở", "ở đâu", "địa chỉ", "năm nào", "bao nhiêu", "sáp nhập", "sắp xếp", "danh sách", "cơ quan nào", "loại di sản", "điều luật nào", "văn bản nào"))
        hard_fact = hard_fact or bool(re.search(r"\bcó\s+(?:những\s+)?(?:điểm\s+(?:tham quan|du lịch)|di sản|di tích).+?\bnào\b", lowered))
        descriptive = any(term in lowered for term in ("như thế nào", "ý nghĩa", "mô tả", "giới thiệu", "nguồn gốc", "lịch sử", "hướng dẫn", "cần gì", "gồm những gì", "đặc sắc", "gợi ý", "giá trị", "nội dung", "ra sao", "đáng chú ý"))
        route = "hybrid" if hard_fact and descriptive else "kg" if hard_fact else "rag"
        if not hard_fact and not descriptive:
            route = None
        return route, domain


def _ward_filter(kinds):
    # Only allow catalogue types, never user-supplied regex fragments.
    selected = list(dict.fromkeys(kinds))
    return {"kind": "|".join(k + " " for k in selected),
            "label": " và ".join(filter(None, [", ".join(selected[:-1]), *selected[-1:]])) or "đơn vị hành chính cấp xã"}


_NATIONAL_QUERIES = {"01_list_provinces", "11_province_count", "12_legacy_province_count", "16_ward_count_national", "18_unmerged_provinces", "20_merged_provinces"}
_GUARDED_QUERIES = _NATIONAL_QUERIES | {"02_wards_in_province", "13_ward_count_in_province", "17_ward_count_extreme"}
_NATIONAL_WORDS = set("""thi tran dia ban toan bo it nhat hien thuoc tai co bao nhieu may so luong tong cong la gi nao nhung cac danh sach liet ke ke ten cho biet hay vui long minh toi em ban
    duoc khong a vay the nhi oi giup voi ca nuoc da dang se roi lai nua het tat thi viet nam ta dat toan quoc tren hien nay tai bay gio theo danh muc hanh chinh don vi cap
    tinh thanh pho tp xa phuong dac khu truc thuoc trung uong sau truoc khi sap nhap sap xep hop nhat gop bi chua phai can tu tung he
    giu nguyen van thay doi rieng doc lap moi cu day hinh tao nhieu hoac va gom bao ke tru chi con lai ra o cua trong dot nam thang hien hanh
    voi khac nhau dia gioi""".split())
_KIND = r"(phường|xã|đặc khu|đơn vị (?:hành chính )?cấp xã)"
_PLACE = r"(?:tỉnh(?:\s+thành)?|thành phố|địa phương)"
_UNIT_PREFIX = r"(?:(?:tỉnh|thành phố|tp\.?)\s+)?"
_PLACE_WORDS = r"địa điểm|điểm đến|điểm du lịch|điểm tham quan|địa danh|danh lam|danh thắng|thắng cảnh|nơi|chỗ|di tích|bảo tàng|chùa|bãi biển"
# The name may follow "Tỉnh"/"Thành phố"; a question about "tỉnh nào", "các tỉnh mới" or "bao nhiêu tỉnh" names none.
_NAMED_MERGER = re.compile(r"^(?:tỉnh|thành phố|tp\.?)\s+((?!(?:nào|mới|cũ|hiện|nay|trên|của|trong|được|bị|đã|có|không|chưa|thành|trực thuộc)\b).+?)"
                           r"\s+(?:(?:hiện nay|nay|có|đã|bị|được|phải|vừa|từng|không|chưa)\s+)*(?:sáp nhập|gộp|hợp nhất)(?!\s+(?:lại\s+)?(?:từ|bởi)\b)", re.I)
_NUMBER_WORDS = {"hai": 2, "ba": 3, "bốn": 4, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9, "mười": 10}


def _province_count_plan(lowered: str, subject: str | None) -> dict[str, Any] | None:
    """Counts over several named provinces, a difference, a top-N, a threshold or an exclusion (query 19)."""
    def plan(kind_text, **extra):
        kinds = [] if kind_text.startswith("đơn vị") else [kind_text]
        filters = _ward_filter(kinds)
        return {"query": "19_ward_count_by_province", "params": {**filters, "sign": 1, **extra}}

    def names(text):
        parts = re.split(r"\s*(?:,|\bvà\b|\bvới\b)\s*", text)
        # The plan is read from the lowered question; title case only restores the display form.
        return [re.sub(r"^" + _UNIT_PREFIX, "", part).strip().title() for part in parts if part.strip()]

    compare = re.match(_UNIT_PREFIX + r"(.+?)\s+(nhiều|ít)\s+hơn\s+" + _UNIT_PREFIX + r"(.+?)\s+(?:bao nhiêu|mấy)\s+" + _KIND, lowered)
    if compare:
        return plan(compare[4], names=names(compare[1]) + names(compare[3]), compare=compare[2])
    many = re.search(r"\b(?:bao nhiêu|mấy|số lượng|số)\s+" + _KIND, lowered)
    if many and subject and len(names(subject)) > 1:
        kinds = re.findall(r"phường|xã|đặc khu", lowered[many.start(1):])
        extra = {"total": True} if "tổng cộng" in lowered else {}
        if len(set(kinds)) > 1:
            extra["separate"] = list(dict.fromkeys(kinds))
        return plan(many[1], names=list(dict.fromkeys(names(subject))), **extra)
    extreme = re.search(r"\b(nhiều|ít)\s+" + _KIND + r"\s+nhất\b", lowered)
    sign = 1 if extreme and extreme[1] == "nhiều" else -1
    excluded = re.search(r"\b(?:ngoại trừ|trừ|không tính|ngoài)\s+" + _UNIT_PREFIX + r"(?!các\b)(.+?)\s*(?:,|\bra\b|\bthì\b)", lowered)
    top = re.search(r"\b(\d+|" + "|".join(_NUMBER_WORDS) + r")\s+" + _PLACE + r"\b", lowered)
    if extreme and (top or excluded) and re.search(r"\b" + _PLACE + r"\b", lowered):
        count = (int(top[1]) if top[1].isdigit() else _NUMBER_WORDS[top[1]]) if top else 1
        extra = {"exclude": names(excluded[1])} if excluded else {}
        return plan(extreme[2], sign=sign, top=count, extreme=extreme[1], **extra)
    if not re.search(r"\b" + _PLACE + r"\b", lowered):
        return None
    interval = re.search(r"\btừ\s+(\d+)\s+đến\s+(\d+)\s+" + _KIND, lowered)
    if interval:
        return plan(interval[3], threshold=f"từ {interval[1]} đến {interval[2]}",
                    gt=int(interval[1])-1, lt=int(interval[2])+1)
    filters = []
    for match in re.finditer(r"\b(trên|hơn|nhiều hơn|dưới|ít hơn|từ|ít nhất|tối thiểu|tối đa|không quá)\s+(\d+)\s+" + _KIND, lowered):
        word, value = match[1], int(match[2])
        bound = {"trên": {"gt": value}, "hơn": {"gt": value}, "nhiều hơn": {"gt": value}, "dưới": {"lt": value},
                 "ít hơn": {"lt": value}, "tối đa": {"lt": value + 1}, "không quá": {"lt": value + 1}}.get(word, {"gt": value - 1})
        filters.append(plan(match[3], threshold=f"{word} {value}", **bound)["params"])
    if filters:
        primary, *others = filters
        if others:
            primary["conditions"] = others
        return {"query": "19_ward_count_by_province", "params": primary}
    return None


def extract_query_plan(question: str, classification: Classification) -> dict[str, Any]:
    question = clean_text(question)
    lowered = question.lower()
    reference = recognize_administrative_code(question)
    code = reference.code
    quoted = re.findall(r'["“](.*?)["”]', question)
    province = _extract_province(question)
    present = bool(_PRESENT_TIME.search(question))
    constraints = _extract_constraints(_PRESENT_TIME.sub(" ", question) if present else question)
    warnings = list(constraints["unsupported"])
    temporal_plan = _dated_unit_plan(question, code)
    if temporal_plan and not constraints["spatial"]:
        constraints["unsupported"] = []
        warnings = []
    out_of_scope = bool(re.search(r"\b(?:bitcoin|giá (?:vàng|xăng|dầu|đô|usd)|tỷ giá|chứng khoán|xổ số|lập trình python|viết code|viết mã nguồn|chẩn đoán bệnh|giải phương trình|thời tiết ngày mai)\b", lowered))
    if contains_intangible(question):
        out_of_scope = True
    if reference.status == "clarify":
        return {"route": "kg", "kg": None, "rag": None, "intent": "logical", "constraints": constraints,
                "warnings": warnings, "scope": "supported", "administrative_code": reference.to_dict(),
                "clarification": clarification_for_code(reference)}
    # "Hà Nội có những phường nào?" names the province before the verb, which _extract_province does not read.
    # "Trên địa bàn tỉnh Nghệ An hiện có bao nhiêu xã?": the filler before the name and "hiện/nay" after it are not part of it.
    timeless = _TIME_PHRASE.sub(" ", _PRESENT_TIME.sub(" ", question))
    subject = re.match(r"(?:(?:trên địa bàn|tại|ở)\s+)?(?:(?:tỉnh|thành phố|tp\.?)\s+)?(.+?)\s+(?:(?:hiện|nay|đang)\s+)*(?:có|(?:bao )?gồm)\s+(?:tổng cộng\s+)?(?:bao nhiêu|mấy|những|các)\b",
                       clean_text(timeless).lstrip(", "), flags=re.I)
    subject = subject.group(1).strip() if subject else None
    # "Hà Giang sáp nhập vào đâu và có bao nhiêu xã?": the merger is the first question and the count has no place of its own.
    merger_first = bool(subject and re.search(r"\s(?:sáp nhập|sắp xếp|hợp nhất|gộp)\b", subject, flags=re.I))
    if merger_first:
        subject = None
    amount = r"(\d{1,4}|" + "|".join(_NUMBER_WORDS) + ")"
    requested = re.search(r"\b(?:liệt kê|kể|kể tên|nêu|nêu tên|danh sách|gợi ý|giới thiệu|đề xuất|chỉ|cho (?:tôi|mình|em)(?: xin| biết)?)\s+(?:ra\s+|tên\s+)?" + amount.replace("(", "(một|", 1)
                          + r"\s+(?:xã|phường|đặc khu|tỉnh|thành phố|" + _PLACE_WORDS + r")\b", lowered) \
        or re.search(r"\b" + amount + r"\s+(?:" + _PLACE_WORDS + r")\b", lowered)
    asks_list = requested or re.search(r"\b(?:danh sách|các|những|nào|bao nhiêu|liệt kê|kể tên|gợi ý|có gì|địa điểm du lịch)\b", lowered)
    # A province listing must come from the KG even when the classifier guessed "rag", or FAISS returns places from other provinces.
    tourism_listing = classification.domain == "tourism" and bool(province) and bool(asks_list)
    province_list = not code and not province and bool(re.search(
        r"\b(?:danh sách|liệt kê|kể tên)\b.*\btỉnh|^(?:các|những|34)\s+tỉnh(?:\s+thành)?(?:\s+(?:hiện nay|hiện tại|của việt nam|ở việt nam|việt nam|trên cả nước))?\s*[?.!]*$", lowered))
    # "Cả nước có bao nhiêu tỉnh?" is answered by a count the KG computes, never by the model counting rows.
    folded = fold_query(lowered)
    # Folded "tinh" also matches "Hà Tĩnh"; trust it only when the whole question is written without accents.
    has_tinh = bool(re.search(r"\btỉnh\b", lowered) or (lowered.isascii() and re.search(r"\btinh\b", folded)))
    province_count = has_tinh and not code and not province and not re.search(r"\bmã\b|^(?:dân số|diện tích)\b", lowered) and bool(re.search(
        r"\b(?:bao nhieu|may|so luong)\s+(?:don vi hanh chinh cap\s+)?tinh\b|\btinh\b.*\b(?:bao nhieu|may)\s*[?.!]*$", fold_query(lowered)))
    # "Cả nước có bao nhiêu thành phố (trực thuộc trung ương)?" counts the province-level cities only.
    city_count = not code and not province and (not subject or fold_query(subject) in _COUNTRY) and bool(
        re.search(r"\b(?:bao nhiêu|mấy|số lượng)\s+thành phố\b", lowered))
    # "Hiện nay có bao nhiêu tỉnh và bao nhiêu thành phố?" asks for two numbers, not for the total.
    split_count = not code and not province and (not subject or fold_query(subject) in _COUNTRY) and bool(re.search(
        r"\b(?:bao nhiêu|mấy)\s+tỉnh\s*(?:,|và|còn)+\s*(?:bao nhiêu|mấy)\s+thành phố\b|\b(?:bao nhiêu|mấy)\s+thành phố(?:\s+trực thuộc trung ương)?\s*(?:,|và|còn)+\s*(?:bao nhiêu|mấy)\s+tỉnh\b", lowered))
    # Three provinces and 22 communes changed type between 01/07/2025 and the current catalogue, so the date asked about changes the number.
    after_reform = not present and bool(_AFTER_REFORM.search(lowered) or _REFORM_DATE.search(lowered))
    snapshots = {"snapshots": ["2025", "current"] if _REFORM_DATE.search(lowered) else ["current", "2025"]} if after_reform else {}
    legacy = re.search(r"\btrước\s+(?:khi\s+)?(?:(?:được|bị)\s+)?(?:sáp nhập|sắp xếp|gộp|hợp nhất)|\btrước\s+(?:năm\s+)?2025\b|\btrước đây\b|\bcũ\b", lowered)
    ward_kind = re.search(r"\b(?:bao nhiêu|mấy|số lượng|số)\s+(đơn vị (?:hành chính )?cấp xã|(?:phường|xã|đặc khu)(?:\s*(?:/|,|và|hoặc)\s*(?:phường|xã|đặc khu)|\s+(?:phường|xã|đặc khu))*)\b", lowered)
    ward_count = None
    if ward_kind and not code and not legacy and not merger_first:
        where = province or subject
        kinds = [] if ward_kind[1].startswith("đơn vị") else re.findall(r"phường|xã|đặc khu", ward_kind[1])
        params = _ward_filter(kinds)
        if not where or fold_query(where) in _COUNTRY:
            # "Việt Nam có bao nhiêu xã?", "Có bao nhiêu đặc khu trên cả nước?"
            ward_count = {"query": "16_ward_count_national", "params": params}
        else:
            ward_count = {"query": "13_ward_count_in_province", "params": {"province": where, **params}}
    legacy_kind = re.search(r"\b(?:bao nhiêu|mấy|số lượng|số)\s+(đơn vị (?:hành chính )?cấp (?:xã|huyện)|(?:phường|xã|thị trấn|huyện|quận|thị xã)(?:\s*(?:/|,|và|hoặc)\s*(?:phường|xã|thị trấn|huyện|quận|thị xã))*)\b", lowered)
    legacy_units = None
    if legacy_kind and legacy and not code and not merger_first:
        # "Trước sáp nhập cả nước có bao nhiêu xã?" is counted on the catalogue dated 30/06/2025.
        kinds = [] if legacy_kind[1].startswith("đơn vị") else re.findall(r"phường|thị xã|xã|thị trấn|huyện|quận", legacy_kind[1])
        district_level = "cấp huyện" in legacy_kind[1] or bool({"huyện", "quận", "thị xã"} & set(kinds))
        where = province or subject or ""
        where = "" if fold_query(where) in _COUNTRY else where
        legacy_units = {"query": "21_legacy_unit_count", "params": {
            **_ward_filter(kinds), **({} if kinds else {"label": legacy_kind[1]}), "province": where,
            "class": "District" if district_level else "HistoricalAdministrativeUnit"}}
    extreme = re.search(r"\b(nhiều|ít)\s+(phường|xã|đặc khu|đơn vị hành chính cấp xã)\s+nhất\b", lowered)
    ward_extreme = None
    if extreme and not code and re.search(r"\b(?:tỉnh|thành phố|địa phương)\b", lowered):
        # "Tỉnh nào có nhiều xã nhất?" is ranked by the KG; ties are all returned.
        kind = "" if extreme.group(2).startswith("đơn vị") else extreme.group(2)
        ward_extreme = {"query": "17_ward_count_extreme", "params": {
            "kind": f"{kind} " if kind else "", "label": kind or "đơn vị hành chính cấp xã",
            "extreme": f"{extreme.group(1)} nhất", "sign": 1 if extreme.group(1) == "nhiều" else -1}}
    # Matched without accents so "chua duoc sap nhap" (11 unmerged) is never read as "được sáp nhập" (52 merged).
    unmerged = not code and has_tinh and bool(
        re.search(r"\b(?:khong|chua)\s+(?:(?:bi|phai|can|duoc|tung|he|co|la)\s+)*(?:sap nhap|sap xep|gop|hop nhat|thay doi|(?:hinh thanh|thanh lap|tao thanh|tao ra) (?:tu|do|sau|nho)\b)"
                  r"|\bgiu nguyen\b|\bvan giu\b|\bdung rieng\b|\bdoc lap\b", folded))
    # "Tỉnh Hà Giang có bị sáp nhập không?" asks about that province, not about every merged or unmerged one.
    named_merger = None if code else _NAMED_MERGER.match(question)
    if named_merger:
        unmerged = False
    merged_from = None if code or unmerged or named_merger else _merged_from_plan(question, lowered)
    # "Có bao nhiêu tỉnh bị sáp nhập?" asks about every merged province, not the 34 current ones (query 20).
    merged_all = None
    if not (code or unmerged or merged_from or named_merger or province) and not re.search(r"\btruoc\b", folded) and has_tinh and re.search(
            r"\b(?:bi|da|duoc)\s+(?:(?:bi|duoc)\s+)?(?:sap nhap|gop|hop nhat)\b|\b(?:hinh thanh|thanh lap|tao thanh|tao ra) (?:tu|sau)\b|\bhop nhat tu\b|\b(?:sap nhap|gop)(?: lai)? tu\s+(?:dung\s+)?(?:nhieu|hai|ba|\d)", folded):
        side = "new" if re.search(r"\btinh(?:\s+thanh)?(?:\s+pho)?\s+moi\b|\b(?:hinh thanh|thanh lap|tao thanh|tao ra)\b|\bhop nhat tu\b|\btu\s+(?:nhieu|hai|ba|\d)", folded) else "old"
        counting = bool(re.search(r"\b(?:bao nhieu|may|so luong)\b", folded))
        merged_all = {"query": "20_merged_provinces", "params": {"side": side, **({"count_only": True} if counting else {})}}
    ward_list = not code and not re.match(r"(?:quận|huyện|thị xã)\s", lowered) and bool(province or subject) and bool(re.search(r"\b(?:phường|xã|đặc khu)\b", lowered)) and bool(
        re.search(r"\b(?:danh sách|các|những|liệt kê|kể tên)\b", lowered))
    province_counts = None if code or legacy or merger_first else _province_count_plan(lowered, subject)
    if ward_count and not province_counts and subject and fold_query(subject) not in _COUNTRY:
        separate = re.findall(r"\b(?:bao nhiêu|mấy)\s+(phường|xã|đặc khu)\b", lowered)
        if len(set(separate)) > 1:
            province_counts = {"query": "19_ward_count_by_province", "params": {
                **_ward_filter(separate), "names": [subject], "sign": 1, "separate": list(dict.fromkeys(separate))}}
    if city_count and not (split_count or province_count) and re.search(r"\b(?:khong|chua|bi|da|duoc)\s+(?:(?:bi|duoc|phai)\s+)?(?:sap nhap|gop|hop nhat)", folded) and not (legacy or after_reform):
        constraints["unsupported"].append("điều kiện chưa hỗ trợ: thành phố đã hoặc chưa sáp nhập")
        warnings = list(constraints["unsupported"])
    if merged_all:
        source = re.search(r"\b(?:từ|bởi|do)\s+(?:đúng\s+)?(\d+|" + "|".join(_NUMBER_WORDS) + r")\s+tỉnh\b", lowered)
        if source:
            merged_all["params"]["source_count"] = int(source[1]) if source[1].isdigit() else _NUMBER_WORDS[source[1]]
    if unmerged and province_count and any(re.search(r"\btinh (?:da |bi |duoc )*(?:sap nhap|hop nhat|gop)\b", part)
                                          for part in folded.split(" va ")):
        merged_all = {"query": "20_merged_provinces", "params": {"side": "old", "count_only": True, "both": True}}
    structured = bool(code or city_count or split_count or legacy_units or named_merger or merged_all or province_counts or province_count or ward_count or ward_extreme or unmerged or merged_from or province_list or ward_list)
    # Districts (abolished in 2025) and special zones are administrative units even when the classifier guesses text search.
    names_unit = not code and bool(re.search(r"^(?:quận|huyện|thị xã)\s+\S|\bđặc khu\b", lowered))
    if (structured or names_unit or classification.route in {"kg", "hybrid"} or tourism_listing) and not constraints["unsupported"]:
        if temporal_plan:
            kg = temporal_plan
        elif code:
            kg = {"query": "03_unit_by_code", "params": {"code": code}}
        elif merged_all:
            kg = merged_all
        elif unmerged and province_count:
            kg = {"query": "18_unmerged_provinces", "params": {"count_only": True}}
        elif (split_count or city_count) and not unmerged:
            kind = {"split": True} if split_count else {"city_only": True}
            kg = {"query": "12_legacy_province_count", "params": kind} if legacy else {"query": "11_province_count", "params": {**kind, **snapshots}}
        elif province_count:
            params = {} if legacy else dict(snapshots)
            if not legacy and re.search(r"\b(?:không (?:tính|gồm|bao gồm|kể)|trừ) (?:các )?thành phố\b|\bchỉ (?:tính )?tỉnh\b", lowered):
                params["province_only"] = True
            kg = {"query": "12_legacy_province_count" if legacy else "11_province_count", "params": params}
        elif province_counts:
            kg = province_counts
        elif legacy_units:
            kg = legacy_units
        elif ward_count:
            kg = {**ward_count, "params": {**ward_count["params"], **snapshots}}
        elif ward_extreme:
            kg = ward_extreme
        elif unmerged:
            kg = {"query": "18_unmerged_provinces", "params": {}}
        elif named_merger:
            kg = {"query": "04_merger_history", "params": {"old_name": named_merger[1][0].upper() + named_merger[1][1:]}}
        elif merged_from:
            kg = merged_from
        elif "sáp nhập" in lowered or "sắp xếp" in lowered or "trước đây" in lowered or re.search(r"\bcũ\b", lowered):
            name = quoted[0] if quoted else _extract_entity_keyword(question)
            kg = {"query": "04_merger_history", "params": {"old_name": name}}
        elif ward_list:
            kinds = re.findall(r"\b(phường|xã|đặc khu)\b", lowered)
            kg = {"query": "02_wards_in_province", "params": {"province": province or subject, **_ward_filter(kinds)}}
        elif tourism_listing:
            kg = {"query": "10_tourism_in_province", "params": {"province": province, "limit": 30}}
        elif province and any(t in lowered for t in ("di sản", "di tích", "bảo tàng")) and asks_list:
            kg = {"query": "05_heritage_in_province", "params": {"province": province}}
        elif province_list or ("danh sách" in lowered and "tỉnh" in lowered and not province):
            kg = {"query": "01_list_provinces", "params": {}}
        else:
            archipelago = None if re.match(r"huyện\s", lowered) else _ARCHIPELAGO.search(question)
            # "Quần đảo Hoàng Sa có phải của Việt Nam" names the unit, not "Việt Nam không"; the KG unit is "Đặc khu Hoàng Sa".
            special_zone = re.search(r"\bđặc khu\s+([^?.,]+?)(?:\s+(?:thuộc|là|ở|nằm|của|có|hiện|bây giờ|giờ)\b|\s*[?.,!]|$)|^(.+?)\s+(?:là|thuộc)\s+đặc khu\b", question, flags=re.I)
            # "Xã Sảng Mộc (Tỉnh Thái Nguyên)": the bracketed hint is not part of the unit's name.
            keyword = quoted[0] if quoted else archipelago.group(0) if archipelago else re.sub(r"\s*\([^)]*\)", "", _extract_entity_keyword(question)).strip()
            if special_zone and not quoted and not archipelago:
                # "Phú Quốc là đặc khu của tỉnh nào?" names "Đặc khu Phú Quốc"; the bare name also matches tourism places.
                keyword = "Đặc khu " + _PREFIX_WORDS.sub("", (special_zone.group(1) or special_zone.group(2)).strip())
            # "Thủ đô của Việt Nam" names the country, which matches any entity with "Việt Nam" in its name.
            generic = fold_query(keyword) in _COUNTRY
            kg = None if generic else {"query": "08_entity_facts", "params": {"keyword": keyword, "limit": 10}}
    else:
        kg = None
    kg_fallback = None
    if kg and kg["query"] == "08_entity_facts" and classification.domain == "administration":
        # A name gone from the current catalogue ("Hà Giang hiện nay…", "Phường Hàng Trống thuộc tỉnh nào?") is answered by its official conversion record.
        kg_fallback = {"query": "04_merger_history", "params": {"old_name": kg["params"]["keyword"]}}
    district = re.match(r"(?:quận|huyện|thị xã)\s+\S", (kg or {}).get("params", {}).get("keyword") or (kg or {}).get("params", {}).get("old_name") or "", flags=re.I)
    if district and kg["query"] in {"04_merger_history", "08_entity_facts"}:
        # Districts were abolished in 2025; "Quận 1 bây giờ là phường nào?" is answered by where its wards went.
        name = kg["params"].get("keyword") or kg["params"]["old_name"]
        kg_fallback, kg = kg, {"query": "15_district_conversion", "params": {"district": name[0].upper() + name[1:]}}
    if kg and kg["query"] in {"17_ward_count_extreme", "19_ward_count_by_province"} and (dated := re.search(r"\b0?1/0?7/2025\b", lowered)):
        # Rankings and comparisons read the current catalogue only.
        constraints["unsupported"].append("điều kiện chưa hỗ trợ: ngày " + dated.group())
        warnings = list(constraints["unsupported"])
        kg = None
    if kg and kg["query"] == "19_ward_count_by_province":
        # A ranking cannot qualify the population by geography or demographics.
        qualifier = re.search(r"\b(?:ven biển|ven sông|miền (?:bắc|trung|nam|núi)|biên giới|đông dân|vùng cao|du lịch)\b", lowered)
        if qualifier:
            constraints["unsupported"].append("điều kiện chưa hỗ trợ: " + qualifier.group())
            warnings = list(constraints["unsupported"])
            kg = None
    if kg and kg["query"] in _GUARDED_QUERIES and not kg["params"].get("exact_name"):
        # A count or list must not silently drop a condition it cannot read ("tỉnh ven biển", "phường ven sông").
        allowed = _NATIONAL_WORDS | set(fold_query(str(kg["params"].get("province", ""))).split())
        # Only clauses about units are read; "… và dân số bao nhiêu?" is a separate aspect the answer reports as missing.
        clauses = [c for c in re.split(r"\s*(?:[,;]|\bvà\b|\bcòn\b)\s*", _TIME_PHRASE.sub(" ", question))
                   if re.search(r"\b(?:tinh|thanh pho|phuong|xa|dac khu|sap nhap|sap xep|gop|hop nhat|don vi)\b", fold_query(c))]
        words = [word.strip("?.,!:;\"“”()") for word in " ".join(clauses).replace("/", " ").split()]
        if "source_count" in kg["params"]:
            words = [w for w in words if w.lower() not in {*_NUMBER_WORDS, "đúng"}]
        unread = [word for word in words if word and fold_query(word) not in allowed and not word.isdigit()]
        if unread:
            constraints["unsupported"].append("điều kiện chưa hỗ trợ: " + " ".join(unread))
            warnings = list(constraints["unsupported"])
            kg = None
    route = "rag" if classification.route in {"kg", "hybrid"} and kg is None else classification.route
    if (structured or names_unit or district) and kg:
        route = "kg"
    elif kg is None and re.search(r"\b(?:bao nhiêu|mấy|số lượng)\b", lowered) and fold_query(question).count("viet nam") + fold_query(question).count("ca nuoc"):
        # A nationwide count with no counting query must be refused; text passages would answer it with unrelated facts.
        route = "kg"
    elif kg and kg["query"] == "10_tourism_in_province" and route == "rag":
        route = "hybrid"  # FAISS is then restricted to the province's places
    rag = {"domain": classification.domain, "top_k": 5} if route in {"rag", "hybrid"} and not code else None
    intent = {"kg": "logical", "rag": "textual", "hybrid": "hybrid"}[classification.route]
    plan = {"route": route, "kg": kg, "rag": rag, "intent": "logical" if code else intent,
            "administrative_code": reference.to_dict(), "constraints": constraints, "warnings": warnings,
            "scope": "out_of_scope" if out_of_scope else "supported"}
    if _RECOGNITION_YEAR.search(lowered) and classification.domain != "administration" and not constraints["unsupported"]:
        # The year stands in the place's own description, so the text search answers it and the KG lookup is skipped.
        plan.update(route="rag", kg=None, rag={"domain": "tourism", "top_k": 5}, recognition_of=_recognised_place(question))
        kg_fallback = None
    if requested:
        number = {"một": 1, **_NUMBER_WORDS}.get(requested[1]) or int(requested[1])
        if number:
            plan["requested_limit"] = number
        else:
            plan["clarification"] = "Bạn muốn xem bao nhiêu kết quả? Hãy chọn một số lớn hơn 0."
    if kg_fallback:
        plan["kg_fallback"] = kg_fallback
    return plan


def _recognised_place(question: str) -> str:
    """"Khi nào UNESCO công nhận Vịnh Hạ Long?" and "Vịnh Hạ Long được UNESCO công nhận năm nào?" both name Vịnh Hạ Long."""
    text = re.sub(r"^(?:năm nào|khi nào|ngày nào|unesco|năm bao nhiêu)\b", "", clean_text(question).strip(" ?.!"), flags=re.I).strip()
    before = re.match(r"(.+?)\s+(?:đã\s+|được\s+|là\s+)*(?:unesco|công nhận|ghi danh|xếp hạng|(?:trở\s+)?thành di sản|vào\s|năm nào|khi nào)", text, flags=re.I)
    after = re.search(r"(?:công nhận|ghi danh|xếp hạng)\s+(.+?)(?:\s+(?:là|vào|năm|khi|trở thành)\b|$)", text, flags=re.I)
    name = before[1] if before and not re.match(r"(?:unesco|được|đã)\b", before[1], re.I) else after[1] if after else text
    return clean_text(re.sub(r"\s+(?:được|đã|là)$", "", name, flags=re.I))


def _dated_unit_plan(question: str, code: str | None) -> dict | None:
    if not code:
        return None
    dates = re.findall(r"\b(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}/\d{4})\b", question)
    lowered = fold_query(question)
    other_dates = re.findall(r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|(?:nam|giai doan)\s+\d{4}(?:\s*[-–]\s*\d{4})?)\b", lowered)
    if len(dates) > 1 or other_dates != dates:
        return None
    if any(fold_query(term) in lowered for term in _RELATIVE_TIME_TERMS) or re.search(r"\b(?:giai doan|nam nao|khi nao|truoc ngay|sau ngay|tu ngay|den ngay|(?:truoc|sau|tu|den)\s+\d)", lowered):
        return None
    as_of = ""
    if dates:
        parts = dates[0].replace("/", "-").split("-")
        try:
            as_of = (date(*map(int, parts)) if len(parts[0]) == 4 else date(int(parts[2]), int(parts[1]), int(parts[0]))).isoformat()
        except ValueError:
            return None
    province = code_location_constraint(question)
    return {"query": "09_unit_at_time", "params": {"code": code, "as_of": as_of, "province": province}} if as_of or province else None


def _extract_constraints(question: str) -> dict[str, list[str]]:
    lowered = question.lower()
    if re.search(r"\b(?:sáp nhập|sắp xếp)\b", lowered):
        # "Sau sắp xếp năm 2025…" names the reform the conversion data records, not an open date to verify.
        lowered = re.sub(r"\b(?:(?:vào\s+)?năm\s+2025|(?:(?:từ\s+|vào\s+)?ngày\s+)?0?1/0?7/2025|(?:tháng\s+)?0?7/2025)\b", " ", lowered)
    elif re.search(r"\b(?:bao nhiêu|mấy|số lượng)\s+(?:tỉnh|thành phố|phường|xã|đặc khu|đơn vị)\b", lowered):
        # A count on 01/07/2025 is read from the catalogue of that day.
        lowered = re.sub(r"\b(?:(?:tính đến|đến|vào|tại|từ)\s+)?(?:ngày\s+)?0?1/0?7/2025\b", " ", lowered)
    # "Trước/sau năm 2025" is the before/after of the 2025 reform, which the two catalogue snapshots record.
    lowered = re.sub(r"\b(?:trước|sau)\s+(?:năm\s+)?2025\b", " ", lowered)
    temporal = re.findall(_TEMPORAL_LITERAL, lowered)
    if any(term in lowered for term in (*_RELATIVE_TIME_TERMS, "vào thời điểm", "tại thời điểm", "trước năm", "sau năm", "trước ngày", "sau ngày", "vào ngày")):
        temporal.append("thời điểm hoặc khoảng thời gian được yêu cầu")
    spatial = [term for term in ("bán kính", "tọa độ", "vĩ độ", "kinh độ", "giao nhau", "giáp ranh", "gần nhất", "cách bao xa") if term in lowered]
    if re.search(r"\bgần\s+(?!đây\b)", lowered):
        spatial.append("quan hệ gần về không gian")
    if re.search(r"\b\d+(?:[.,]\d+)?\s*(?:km|kilômét|ki lô mét|mét)\b", lowered):
        spatial.append("khoảng cách theo đơn vị đo")
    if re.search(r"\bcách\s+.+?\s+(?:bao nhiêu|mấy)\s*(?:km|mét|kilômét)", lowered):
        spatial.append("tính khoảng cách")
    if re.search(r"\bcách\s+(?:bao nhiêu|mấy)\s*(?:km|mét|kilômét)", lowered):
        spatial.append("tính khoảng cách")
    unsupported = []
    if temporal:
        unsupported.append("Chưa xác minh được đầy đủ ràng buộc thời gian bằng KG; cần mã đơn vị, ngày cụ thể được hỗ trợ và mốc hiệu lực trong dữ liệu.")
    if spatial:
        unsupported.append("KG hiện tại chưa có truy vấn hình học hoặc khoảng cách; kết quả RAG không tự xác nhận ràng buộc không gian.")
    if any(term in lowered for term in ("năm nào", "khi nào")) and "sáp nhập" not in lowered and not _RECOGNITION_YEAR.search(lowered):
        unsupported.append("KG chưa có truy vấn năm công nhận hoặc sự kiện đầy đủ; cần minh chứng văn bản.")
    if recognize_administrative_code(question).status == "lookup":
        # Unaccented code questions receive the same temporal/spatial guards.
        folded = fold_query(question)
        if not temporal and (re.search(r"\b(?:nam|ngay|thang|giai doan)\b", folded) or re.search(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}", folded)):
            temporal.append("điều kiện thời gian cần xác nhận")
        if not temporal and any(fold_query(term) in folded for term in _RELATIVE_TIME_TERMS):
            temporal.append("điều kiện thời gian tương đối cần xác nhận")
        if temporal and not unsupported:
            unsupported.append("Cần ngày cụ thể và mốc thời gian được ghi nhận trong KG.")
        if not spatial and any(term in folded for term in ("ban kinh", "toa do", "giap ranh", "gan nhat", "cach bao xa")):
            spatial.append("ràng buộc không gian cần xác nhận")
            unsupported.append("KG chưa hỗ trợ xác nhận ràng buộc không gian này.")
        if len(code_location_constraints(question)) > 1:
            spatial.append("nhiều địa phương trong cùng câu hỏi")
            unsupported.append("Hãy chọn một tỉnh/thành phố cho mỗi lần tra mã.")
    return {"temporal": temporal, "spatial": spatial, "unsupported": unsupported}


_MERGE_VERB = r"(?:sáp nhập|hợp nhất|sắp xếp|hình thành|thành lập|tạo thành|gộp)"
_UNIT_WORD = r"(?:tỉnh|thành phố|phường|xã|đơn vị)"


def _merged_from_plan(question: str, lowered: str) -> dict[str, Any] | None:
    """'Tỉnh Tuyên Quang được sáp nhập từ những tỉnh nào?' asks for the old units that formed a current one."""
    text = clean_text(_PRESENT_TIME.sub(" ", question))
    # "Những tỉnh nào sáp nhập vào/thành X?" names the new unit after the verb.
    after = re.search(rf"\b{_UNIT_WORD}\s+nào\b.*?\b{_MERGE_VERB}\s+(?:lại\s+)?(?:vào|thành|với)\s+(.+?)(?:\s+(?:sau|năm|vào năm)\b|[?.!]|$)", text, flags=re.I)
    # "X được sáp nhập từ …", "X gồm những tỉnh nào", "X hình thành từ tỉnh nào" name it first.
    # "Đặc khu Bạch Long Vĩ trước đây là huyện nào?" asks for the same old units.
    before = re.match(rf"(.+?)\s+(?:trước đây|trước kia)\s+là\s+(?:những\s+|các\s+)?(?:{_UNIT_WORD}|huyện|quận)\b", text, flags=re.I) or \
        re.match(rf"(.+?)\s+(?:(?:được|đã|do)\s+)*(?:{_MERGE_VERB}\s+(?:lại\s+)?từ\b|gồm\s+(?:những|các)\s+{_UNIT_WORD}\b|{_MERGE_VERB}\s+(?:lại\s+)?(?:bởi|từ)\s)", text, flags=re.I)
    if not (after or before):
        return None
    name = (after or before).group(1).strip(" \"“”")
    name = re.sub(r"\s+(?:mới|sau (?:khi\s+)?(?:sáp nhập|sắp xếp))$", "", name, flags=re.I)
    name = re.sub(r"^(?:trước đây|cho (?:tôi|mình) (?:biết|hỏi)|cho biết)\s+", "", name, flags=re.I).strip()
    # "Có bao nhiêu tỉnh mới được hình thành từ…" asks about all merged provinces, not one named unit.
    if not name or re.match(rf"{_UNIT_WORD}\s+nào\b|(?:(?:kể tên|liệt kê|danh sách|nêu(?: tên)?)\s+)?(?:các|những)\s+{_UNIT_WORD}\b", name, flags=re.I) or re.search(r"\b(?:bao nhiêu|mấy)\b", name, flags=re.I):
        return None
    if re.search(r"\bgồm\s+(?:những|các)\s+(?:phường|xã)\b", lowered) and not re.match(r"(?:phường|xã|đặc khu)\b", name, flags=re.I):
        return None  # "Hà Nội gồm những phường nào?" lists the wards it has now; "Huyện Sóc Sơn nay gồm…" is a district conversion
    level = "province" if re.search(r"\b(?:tỉnh|thành phố)\s+nào\b|\b(?:những|các)\s+(?:tỉnh|thành phố)\b", lowered) else \
        "ward" if re.search(r"\b(?:phường|xã)\s+nào\b|\b(?:những|các)\s+(?:phường|xã)\b", lowered) else ""
    return {"query": "14_merged_from", "params": {"new_name": name, "old_level": level}}


def _extract_province(question: str) -> str | None:
    match = re.search(r"(?:thuộc|tại|ở|của|trong)\s+(?:(?:tỉnh|thành phố|tp\.?)\s+)?(.+?)(?:[?.!]|$)", question, flags=re.I)
    if not match:
        return None
    value = re.split(r"\s+(?:và|có|được|trước|sau|năm|để|hiện nay|là)\b", match.group(1), maxsplit=1, flags=re.I)[0]
    value = value.strip(' \"“”')
    if re.match(r"(?:loại|nhóm|danh mục|phân loại|hạng|mức|diện|hệ|ngành|đối tượng|đợt|cuộc|lần)\b", value, flags=re.I):
        return None
    return value if value and not re.match(r"(?:(?:dia phuong|don vi|tinh thanh|tinh|thanh pho|dia chi|cho|noi|vi tri|khu vuc)\s+)?(?:dau|nao|gi|bao nhieu)\b|trung uong\b", fold_query(value)) else None


def _extract_entity_keyword(question: str) -> str:
    question = clean_text(_PRESENT_TIME.sub(" ", question))
    question = re.sub(r"^(?:(?:hãy|vui lòng)\s+)?(?:cho (?:tôi|mình|em) biết|cho biết|giới thiệu|mô tả|thông tin|tóm tắt)\s+(?:về\s+)?", "", question, flags=re.I)
    patterns = [r"(?:của|về)\s+([^?.,]+)", r"^(.+?)\s+(?:nằm|thuộc|được|có|là|ở đâu|(?:ở\s+)?địa chỉ|sáp nhập|hiện nay|hiện tại|bây giờ|nay|còn (?:là|tồn tại))\b",
                r"((?:thành phố|tỉnh|phường|xã|thị trấn|huyện|quận|di sản|di tích|bảo tàng|vịnh|phố cổ|cố đô|thánh địa)\s+[^?.,]+)"]
    for pattern in patterns:
        match = re.search(pattern, question, flags=re.I)
        if match:
            value = match.group(1)
            value = re.split(r"\s+(?:hiện nay|hiện tại|bây giờ|là|ở|thuộc|có|được|nằm|năm|mã|sau|trước|nay|sáp nhập|trở thành|cũ|giờ|và)\b", value, maxsplit=1, flags=re.I)[0]
            value = re.sub(r"^(?:hãy|cho biết|các|danh sách|địa chỉ)\s+", "", value, flags=re.I).strip()
            if value:
                return value
    stop = {"là", "gì", "nào", "ở", "đâu", "có", "cho", "biết", "hãy", "được", "thuộc", "về"}
    tokens = [token for token in re.findall(r"[0-9A-Za-zÀ-ỹ]+", question) if token.lower() not in stop]
    return " ".join(tokens[-5:]) or question.rstrip("? .")
