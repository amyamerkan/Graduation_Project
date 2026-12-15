"""Ask in-domain questions phrased the way real users write them; record how each is handled."""
import json, sys, time, urllib.request

QUESTIONS = {
    "viết tắt / không dấu / chữ thường": [
        "TP.HCM được sáp nhập từ những tỉnh nào?",
        "TPHCM có bao nhiêu phường?",
        "HN có bao nhiêu xã?",
        "Sài Gòn sau sáp nhập gồm những tỉnh nào?",
        "ha noi co bao nhieu phuong?",
        "phuong long bien thuoc tinh nao",
        "tỉnh hà giang sáp nhập vào đâu",
        "Bình dương giờ thuộc tỉnh nào?",
    ],
    "hành chính – cách hỏi khác": [
        "Quận 1 bây giờ là phường nào?",
        "Huyện Côn Đảo giờ là gì?",
        "Côn Đảo thuộc tỉnh nào?",
        "Phú Quốc là đặc khu của tỉnh nào?",
        "Việt Nam có bao nhiêu đặc khu?",
        "Thủ đô của Việt Nam là gì?",
        "Trung tâm hành chính của tỉnh Ninh Bình mới đặt ở đâu?",
        "Tỉnh Bắc Giang cũ giờ thuộc tỉnh nào?",
        "Mã tỉnh của Đà Nẵng là bao nhiêu?",
        "Liệt kê 34 tỉnh thành hiện nay",
        "Những tỉnh nào không bị sáp nhập?",
        "Tỉnh nào có nhiều xã nhất?",
        "Hà Nội có những phường nào?",
        "Phường Bến Thành thuộc quận nào?",
        "Xã Bát Tràng có mã bao nhiêu?",
        "Diện tích tỉnh Lâm Đồng sau sáp nhập là bao nhiêu?",
        "Dân số Thành phố Hồ Chí Minh là bao nhiêu?",
        "Việt Nam có bao nhiêu xã?",
        "Sau sắp xếp năm 2025 cả nước có mấy tỉnh?",
    ],
    "du lịch": [
        "Đà Lạt có gì chơi?",
        "Đi Ninh Bình nên tham quan những đâu?",
        "Gợi ý địa điểm du lịch ở Huế",
        "Phú Quốc có bãi biển nào đẹp?",
        "Hội An có gì đặc biệt?",
        "Vịnh Hạ Long có gì nổi tiếng?",
        "Sa Pa ở tỉnh nào?",
        "Mùa nào nên đi Đà Lạt?",
        "Giá vé tham quan Tràng An bao nhiêu?",
        "Đặc sản Huế là gì?",
        "Các bãi biển đẹp ở Khánh Hòa?",
        "Du lịch Hà Giang có gì?",
        "Địa điểm du lịch tâm linh ở Ninh Bình",
    ],
    "di sản": [
        "Việt Nam có những di sản thế giới nào?",
        "Mỹ Sơn được UNESCO công nhận năm nào?",
        "Hoàng thành Thăng Long nằm ở đâu?",
        "Phong Nha - Kẻ Bàng thuộc tỉnh nào?",
        "Danh sách di sản ở Quảng Nam",
        "Di sản văn hóa phi vật thể của Việt Nam gồm những gì?",
        "Cố đô Huế có giá trị gì?",
    ],
}


def ask(question):
    req = urllib.request.Request("http://127.0.0.1:8001/v1/answer", json.dumps({"question": question}).encode(),
                                 {"Content-Type": "application/json"})
    started = time.time()
    try:
        r = json.load(urllib.request.urlopen(req, timeout=300))
    except Exception as exc:  # keep going; a failure is itself a finding
        return {"question": question, "status": "http_error", "error": str(exc), "seconds": round(time.time() - started, 1)}
    plan = r.get("plan") or {}
    return {"question": question, "status": r.get("status"), "seconds": round(time.time() - started, 1),
            "route": plan.get("route"), "domain": (r.get("classification") or {}).get("domain"),
            "kg": plan.get("kg"), "reason": (r.get("cross_check") or {}).get("reason"),
            "warnings": r.get("warnings", [])[:3], "answer": (r.get("answer") or "").split("\n\nNguồn minh chứng:")[0]}


results = {group: [ask(q) for q in qs] for group, qs in QUESTIONS.items()}
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    json.dump(results, fh, ensure_ascii=False, indent=1)
for group, rows in results.items():
    print(f"\n## {group}")
    for row in rows:
        kg = (row.get("kg") or {}).get("query")
        print(f"[{row['status']}] {row['question']} | {row.get('domain')}/{row.get('route')}/{kg} | {row.get('reason') or ''} | {row['seconds']}s\n    {row.get('answer', row.get('error', ''))[:230]!r}")
