"""Live HTTP regression cases from Table 4.14, plus independent checks.
Run against a warmed VieGo instance. Expected values are fixed, never read from the KG.
Province mergers follow Article 1, Resolution 202/2025/QH15.
"""
import argparse
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

CASES = [
    ("Có bao nhiêu tỉnh chưa được sáp nhập?", "18", "11", ""),
    ("Có bao nhiêu tỉnh bị sáp nhập?", "20", "52", ""),
    ("Có bao nhiêu tỉnh mới hình thành sau sáp nhập?", "20", "23", ""),
    ("Trước năm 2025 có bao nhiêu tỉnh?", "12", "63", ""),
    ("Có bao nhiêu thành phố trực thuộc trung ương?", "11", "9", ""),
    ("Hà Tĩnh có bị sáp nhập không?", "04", "Hà Tĩnh|không sáp nhập", ""),
    ("Bao nhiêu tỉnh cũ đã sáp nhập?", "20", "52", ""),
    ("Có bao nhiêu tỉnh ven biển?", None, "ven biển", ""),
    ("Hà Nội có bao nhiêu phường ven sông?", None, "ven sông", ""),
    ("Hà Nội hiện có bao nhiêu phường?", "13", "51|Hà Nội", ""),
    ("Quảng Ninh có bao nhiêu phường?", "13", "30|Quảng Ninh", "0 phường"),
    ("Phường V sau sắp xếp thuộc đơn vị nào?", "04", "Phường Vị Tân", ""),
    ("Thành phố Hải Dương bây giờ là những phường, xã nào?", "15", "9|Phường Hải Dương", ""),
    ("Phường Thái Bình thuộc tỉnh nào?", "08", "Phường Thái Bình|Tỉnh Hưng Yên", "Tỉnh Thái Bình"),
    ("Tỉnh Tiền Giang sáp nhập vào tỉnh nào?", "04", "Tiền Giang|Đồng Tháp", "Tây Ninh"),
    ("Trước khi sáp nhập có bao nhiêu tỉnh không sáp nhập?", "18", "11", ""),
    ("Có bao nhiêu tỉnh mới được hình thành từ sáp nhập?", "20", "23", ""),
    ("Có bao nhiêu tỉnh mới được thành lập sau sáp nhập?", "20", "23", ""),
    ("Có bao nhiêu tỉnh mới được tạo ra sau sáp nhập?", "20", "23", ""),
    ("Xã Phù Mỹ thuộc tỉnh nào?", "08", "Xã Phù Mỹ|Tỉnh Gia Lai", "Phù Mỹ Bắc"),
    ("Tây Ninh được sáp nhập từ những tỉnh nào?", "14", "Tây Ninh|Long An", "Tiền Giang"),
    ("Có bao nhiêu tỉnh hình thành từ hai tỉnh?", "20", "17", ""),
    ("Có bao nhiêu tỉnh hình thành từ ba tỉnh?", "20", "6", ""),
]


def verify(question, route, expected, forbidden, url):
    payload = json.dumps({"question": question, "history": []}).encode()
    request = Request(url.rstrip("/") + "/v1/chat", payload, {"Content-Type": "application/json"})
    with urlopen(request, timeout=150) as response:
        result = json.load(response)
    body = result["answer"].split("Nguồn minh chứng")[0].strip()
    query = (result["plan"].get("kg") or {}).get("query", "")
    ok = (result["status"] == "abstained" if not route else
          result["status"] in ("answered", "partial") and query.startswith(route + "_") and bool(result["citations"]))
    def contains(term):
        return re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", body, re.I) is not None
    ok = ok and all(contains(x) for x in expected.split("|")) and not (forbidden and contains(forbidden))
    return dict(question=question, query=query, status=result["status"], answer=body, passed=ok)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8001")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = [verify(*case, args.url) for case in CASES]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    for item in results:
        if not item["passed"]:
            print(item)
    print(sum(item["passed"] for item in results), "/", len(results))
    raise SystemExit(int(not all(item["passed"] for item in results)))
