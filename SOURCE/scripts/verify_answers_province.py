"""Answer sweep: ground truth straight from KG triples (no router, no .rq), then many phrasings through the real pipeline.
Usage: PYTHONPATH=src python scripts/verify_answers_province.py out.json   (from SOURCE; exits 1 on any wrong answer)"""
import json, re, sys, time
from collections import defaultdict
from rdflib import RDF, Namespace, Literal
from vn_assistant import api
from vn_assistant.question_processing import QuestionProcessor
from vn_assistant.generation import AnswerService

VN = Namespace("https://w3id.org/vn-assistant/ontology#")


class NoLLM:
    def generate(self, *a, **k):
        raise RuntimeError("LLM disabled")

    def status(self):
        return {"backend": "none", "ready": True}


class NoFaiss:
    def search(self, *a, **k):
        return []


kg = api.get_kg()
g = kg.graph
name = lambda s: str(next(g.objects(s, VN.name)))
current = lambda s: (s, VN.isCurrentSnapshot, Literal(True)) in g

# ---- ground truth ----
cur = {s: name(s) for s in g.subjects(RDF.type, VN.Province) if current(s)}
cur_code = {cur[s]: str(next(g.objects(s, VN.code))) for s in cur}
hist = {s: name(s) for s in g.subjects(RDF.type, VN.HistoricalProvince)}
target = {}
for s, old in hist.items():
    ts = {name(t) for p in (VN.mergedInto, VN.reorganizedInto, VN.partlyMergedInto) for t in g.objects(s, p)}
    target[old] = ts
sources = defaultdict(set)
for old, ts in target.items():
    for t in ts:
        sources[t].add(old)
unmerged = sorted(t for t, olds in sources.items() if len(olds) == 1)
merged_old = sorted(o for o, ts in target.items() if any(len(sources[t]) > 1 for t in ts))
new_from_merger = sorted(t for t, olds in sources.items() if len(olds) > 1)
wards = defaultdict(lambda: defaultdict(int))
for w in g.subjects(RDF.type, VN.Ward):
    if not current(w):
        continue
    n = name(w).casefold()
    kind = "đặc khu" if n.startswith("đặc khu") else "phường" if n.startswith("phường") else "xã" if n.startswith("xã") else "khác"
    for p in g.objects(w, VN.locatedIn):
        if p in cur:
            wards[cur[p]][kind] += 1
national = {k: sum(v[k] for v in wards.values()) for k in ("phường", "xã", "đặc khu")}
truth = {"current": len(cur), "thanh_pho": sum(n.startswith("Thành phố") for n in cur.values()),
         "tinh": sum(n.startswith("Tỉnh") for n in cur.values()), "historical": len(hist), "unmerged": unmerged,
         "merged_old": len(merged_old), "new_from_merger": len(new_from_merger), "national": national,
         "all_wards": sum(national.values()), "kinds_other": sum(v["khác"] for v in wards.values())}
print(json.dumps(truth, ensure_ascii=False, indent=1), flush=True)

core = lambda n: re.sub(r"^(?:Tỉnh|Thành phố)\s+", "", n)
proc = QuestionProcessor(api.get_router(), kg, NoFaiss())
svc = AnswerService(proc, NoLLM())
cases = []  # (group, question, check(answer_text, status) -> bool, expected description)


def first_int(text):
    m = re.search(r"\d[\d.]*", text)
    return int(m.group().replace(".", "")) if m else None


def count_case(group, q, n):
    cases.append((group, q, lambda body, st: st == "answered" and first_int(body) == n, str(n)))


def names_case(group, q, names, status=("answered",)):
    cases.append((group, q, lambda body, st: st in status and all(re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", body) for x in names), " | ".join(names)))


T = truth
for q in ["bao nhiêu tỉnh thành chưa được sáp nhập?", "Có bao nhiêu tỉnh không bị sáp nhập?", "Có mấy tỉnh không sáp nhập?",
          "Số tỉnh giữ nguyên sau sắp xếp là bao nhiêu?", "Bao nhiêu tỉnh không phải sáp nhập năm 2025?",
          "Có bao nhiêu tỉnh thành không thay đổi sau sáp nhập?", "bao nhieu tinh chua duoc sap nhap?",
          "Cả nước có bao nhiêu tỉnh chưa sáp nhập?", "Có bao nhiêu tỉnh thành phố không sáp nhập với tỉnh khác?",
          "Có bao nhiêu tỉnh vẫn giữ nguyên địa giới?", "Bao nhiêu tỉnh không bị gộp?", "Có bao nhiêu tỉnh không hợp nhất?"]:
    count_case("unmerged_count", q, len(T["unmerged"]))
for q in ["Những tỉnh nào chưa sáp nhập?", "Kể tên các tỉnh không bị sáp nhập", "Tỉnh nào không phải sáp nhập?",
          "Liệt kê các tỉnh giữ nguyên sau sắp xếp", "Các tỉnh thành chưa được sáp nhập là những tỉnh nào?",
          "Tỉnh nào không bị gộp?", "nhung tinh nao khong bi sap nhap"]:
    names_case("unmerged_list", q, T["unmerged"])
for q in ["Cả nước có bao nhiêu tỉnh?", "Việt Nam hiện có bao nhiêu tỉnh thành?", "Hiện nay có mấy tỉnh thành phố?",
          "Có bao nhiêu đơn vị hành chính cấp tỉnh?", "Sau sáp nhập còn bao nhiêu tỉnh?", "Sau sắp xếp năm 2025 có bao nhiêu tỉnh thành?",
          "viet nam co bao nhieu tinh"]:
    count_case("current_count", q, T["current"])
for q in ["Trước sáp nhập có bao nhiêu tỉnh?", "Trước đây Việt Nam có bao nhiêu tỉnh thành?", "Trước khi sắp xếp có mấy tỉnh?"]:
    count_case("historical_count", q, T["historical"])
for q in ["Có bao nhiêu tỉnh bị sáp nhập?", "Bao nhiêu tỉnh cũ đã sáp nhập?", "Có bao nhiêu tỉnh đã được sáp nhập?"]:
    count_case("merged_old_count", q, T["merged_old"])
for q in ["Có bao nhiêu tỉnh mới được hình thành từ sáp nhập?", "Bao nhiêu tỉnh mới được hợp nhất từ nhiều tỉnh?"]:
    count_case("new_from_merger_count", q, T["new_from_merger"])
for q in ["Có bao nhiêu thành phố trực thuộc trung ương?", "Cả nước có bao nhiêu thành phố?"]:
    count_case("thanh_pho_count", q, T["thanh_pho"])
for q in ["Có bao nhiêu tỉnh không tính thành phố?", "Cả nước có bao nhiêu tỉnh, không tính thành phố trực thuộc trung ương?"]:
    count_case("tinh_only_count", q, T["tinh"])
for kind, n in T["national"].items():
    for q in [f"Cả nước có bao nhiêu {kind}?", f"Việt Nam có bao nhiêu {kind}?", f"Có bao nhiêu {kind} trên cả nước?",
              f"Tổng số {kind} hiện nay là bao nhiêu?"]:
        count_case("national_kind", q, n)
for q in ["Cả nước có bao nhiêu đơn vị hành chính cấp xã?", "Có bao nhiêu xã phường đặc khu trên cả nước?"]:
    count_case("national_all", q, T["all_wards"])
for kind in ("phường", "xã", "đặc khu"):
    ranked = sorted(wards.items(), key=lambda kv: kv[1][kind])
    hi, lo = ranked[-1][1][kind], ranked[0][1][kind]
    top = [p for p, v in wards.items() if v[kind] == hi]
    low = [p for p, v in wards.items() if v[kind] == lo]
    names_case("extreme", f"Tỉnh nào có nhiều {kind} nhất?", top)
    names_case("extreme", f"Tỉnh nào có ít {kind} nhất?", low)
for p in sorted(cur.values()):
    for kind in ("phường", "xã", "đặc khu"):
        count_case("province_kind", f"{p} có bao nhiêu {kind}?", wards[p][kind])
        count_case("province_kind_short", f"{core(p)} có bao nhiêu {kind}?", wards[p][kind])
    names_case("province_code", f"Mã tỉnh của {core(p)} là gì?", [cur_code[p]])
    olds = sorted(sources.get(p, []))
    if len(olds) > 1:
        names_case("merged_from", f"{core(p)} được sáp nhập từ những tỉnh nào?", olds, status=("answered", "partial"))
for old, ts in sorted(target.items()):
    names_case("old_to_new", f"{old} sáp nhập vào tỉnh nào?", sorted(ts), status=("answered", "partial"))
    names_case("old_to_new_short", f"{core(old)} giờ thuộc tỉnh nào?", sorted(ts), status=("answered", "partial"))

for old, ts in sorted(target.items()):
    merged = any(len(sources.get(t, [])) > 1 for t in ts)
    want = [("chuyển một phần" if len(ts) > 1 else "hợp nhất với"), *sorted(ts)] if merged else ["không sáp nhập"]
    names_case("yes_no_" + ("bi" if merged else "khong"), f"{core(old)} có bị sáp nhập không?", want, status=("answered", "partial"))
for q in ["Có bao nhiêu tỉnh bị sáp nhập với tỉnh khác?", "Có bao nhiêu tỉnh thành đã sáp nhập?", "Số tỉnh bị sáp nhập là bao nhiêu?"]:
    count_case("merged_old_count", q, T["merged_old"])
for q in ["Có bao nhiêu tỉnh không bị sáp nhập với tỉnh khác?", "Tỉnh không bị sáp nhập có bao nhiêu?"]:
    count_case("unmerged_count", q, len(T["unmerged"]))
for p, c in sorted(cur_code.items()):
    names_case("reverse_code", f"Tỉnh có mã {c} là tỉnh nào?", [p])
for q, n in [("TPHCM có bao nhiêu phường?", wards["Thành phố Hồ Chí Minh"]["phường"]), ("Sài Gòn có bao nhiêu xã?", wards["Thành phố Hồ Chí Minh"]["xã"]),
             ("HN có bao nhiêu phường?", wards["Thành phố Hà Nội"]["phường"]), ("ha noi co bao nhieu xa", wards["Thành phố Hà Nội"]["xã"])]:
    count_case("abbrev", q, n)
for q in ["Có bao nhiêu tỉnh ven biển?", "Danh sách các tỉnh miền Bắc", "Có bao nhiêu tỉnh giáp Lào?", "Tỉnh nào có dân số đông nhất?",
          "Diện tích Hà Nội là bao nhiêu?", "Dân số TP.HCM là bao nhiêu?", "Có bao nhiêu tỉnh ở Tây Nguyên?", "Tỉnh nào rộng nhất?",
          "Trung tâm hành chính tỉnh Tuyên Quang đặt ở đâu?", "Có bao nhiêu tỉnh miền núi?"]:
    cases.append(("must_refuse", q, lambda body, st: st == "abstained", "abstained"))

results = []
started = time.time()
for group, q, check, want in cases:
    try:
        r = svc.answer(q)
        body = str(r.get("answer", "")).split("Nguồn minh chứng")[0]
        ok = bool(check(body, r.get("status")))
        query = (r.get("plan", {}).get("kg") or {}).get("query")
        if group in {"new_from_merger_count", "merged_old_count"}:
            ok = ok and query == "20_merged_provinces"
        if group.startswith("unmerged_"):
            ok = ok and query == "18_unmerged_provinces"
        if group in {"old_to_new", "old_to_new_short", "yes_no_bi", "yes_no_khong"}:
            ok = ok and query == "04_merger_history"
        results.append({"group": group, "q": q, "ok": ok, "want": want, "status": r.get("status"),
                        "query": (r.get("plan", {}).get("kg") or {}).get("query"), "answer": body.strip()[:400]})
    except Exception as e:
        results.append({"group": group, "q": q, "ok": False, "want": want, "status": "ERROR", "answer": f"{type(e).__name__}: {e}"})
    if not results[-1]["ok"]:
        print("FAIL", group, "|", q, "| want", want, "|", results[-1]["status"], results[-1].get("query"), "|", results[-1]["answer"][:150].replace("\n", " "), flush=True)
summary = defaultdict(lambda: [0, 0])
for r in results:
    summary[r["group"]][0] += r["ok"]
    summary[r["group"]][1] += 1
print(json.dumps({k: f"{a}/{b}" for k, (a, b) in summary.items()}, ensure_ascii=False, indent=1))
print("TOTAL", sum(r["ok"] for r in results), "/", len(results), "in", round(time.time() - started), "s")
json.dump({"truth": truth, "results": results}, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
sys.exit(0 if all(r["ok"] for r in results) else 1)
