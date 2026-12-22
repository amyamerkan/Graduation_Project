"""Second sweep: ward, old-ward, district, code, tourism and per-province traps; ground truth from KG triples.
Usage: PYTHONPATH=src python scripts/verify_answers_ward.py out.json   (from SOURCE; seed 7; exits 1 on any wrong answer)"""
import json, random, re, sys, time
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
code = lambda s: str(next(g.objects(s, VN.code)))
current = lambda s: (s, VN.isCurrentSnapshot, Literal(True)) in g
MOVES = (VN.mergedInto, VN.reorganizedInto, VN.partlyMergedInto)
rnd = random.Random(7)

provinces = {s: name(s) for s in g.subjects(RDF.type, VN.Province) if current(s)}
cur_wards = [w for w in g.subjects(RDF.type, VN.Ward) if current(w)]
ward_count = defaultdict(int)
for w in cur_wards:
    ward_count[name(w)] += 1
ward_prov = {w: provinces[p] for w in cur_wards for p in g.objects(w, VN.locatedIn) if p in provinces}
unique_wards = sorted((w for w in cur_wards if ward_count[name(w)] == 1 and w in ward_prov), key=str)
old_units = list(g.subjects(RDF.type, VN.HistoricalAdministrativeUnit))
old_count = defaultdict(int)
for u in old_units:
    old_count[name(u)] += 1
old_single = sorted((u for u in old_units if old_count[name(u)] == 1 and len({t for p in MOVES for t in g.objects(u, p)}) == 1), key=str)
districts = list(g.subjects(RDF.type, VN.District))
dist_count = defaultdict(int)
for d in districts:
    dist_count[name(d)] += 1
places = defaultdict(set)
for t in g.subjects(RDF.type, VN.TourismPlace):
    for p in g.objects(t, VN.locatedIn):
        if p in provinces:
            places[provinces[p]].add(name(t))

proc = QuestionProcessor(api.get_router(), kg, NoFaiss())
svc = AnswerService(proc, NoLLM())
cases = []


def has_all(group, q, items, status=("answered",)):
    cases.append((group, q, lambda body, st: st in status and all(re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", body) for x in items), " | ".join(items)))


for w in rnd.sample(unique_wards, 120):
    has_all("ward_to_province", f"{name(w)} thuộc tỉnh nào?", [name(w), ward_prov[w]])
for w in rnd.sample(unique_wards, 60):
    has_all("ward_code", f"Mã của {name(w)} ({ward_prov[w]}) là gì?", [name(w), ward_prov[w], code(w)])
    has_all("code_to_ward", f"Mã {code(w)} là đơn vị nào?", [name(w)])
for u in rnd.sample(old_single, 80):
    t = next(t for p in MOVES for t in g.objects(u, p))
    has_all("old_ward_to_new", f"{name(u)} sau sắp xếp thuộc đơn vị nào?", [name(t)], status=("answered", "partial"))
for d in rnd.sample([d for d in districts if dist_count[name(d)] == 1], 25):
    targets = {name(t) for u in g.subjects(VN.locatedIn, d) for p in MOVES for t in g.objects(u, p)}
    if 0 < len(targets) <= 15:
        has_all("district_to_new", f"{name(d)} bây giờ là những phường xã nào?", sorted(targets), status=("answered", "partial"))
for p in sorted(places):
    cases.append(("tourism_in_province", f"Địa điểm du lịch ở {p}",
                  (lambda ps: lambda body, st: st in ("answered", "partial") and any(x in body for x in ps))(places[p]), "≥1 địa điểm của tỉnh"))
for q in ["Hà Nội có bao nhiêu phường ven sông?", "TP.HCM có bao nhiêu xã ven biển?", "Đà Nẵng có bao nhiêu phường ở trung tâm?",
          "Huế có bao nhiêu xã miền núi?", "Nghệ An có bao nhiêu xã biên giới?", "Hà Nội có bao nhiêu phường đông dân?",
          "Lào Cai có bao nhiêu xã vùng cao?", "Quảng Ninh có bao nhiêu phường du lịch?"]:
    cases.append(("per_province_trap", q, lambda body, st: st == "abstained", "abstained"))
for q, province, kind in [
    ("Hà Nội hiện có bao nhiêu phường?", "Thành phố Hà Nội", "Phường"),
    ("Số xã của Nghệ An là bao nhiêu?", "Tỉnh Nghệ An", "Xã"),
    ("Thành phố Hồ Chí Minh có tổng cộng bao nhiêu phường?", "Thành phố Hồ Chí Minh", "Phường"),
    ("Huế có mấy xã?", "Thành phố Huế", "Xã"),
]:
    n = sum(p == province and name(w).startswith(kind + " ") for w, p in ward_prov.items())
    has_all("per_province_ok", q, [str(n), province])

results, started = [], time.time()
for group, q, check, want in cases:
    try:
        r = svc.answer(q)
        body = str(r.get("answer", "")).split("Nguồn minh chứng")[0]
        ok = bool(check(body, r.get("status")))
        if group in {"ward_to_province", "ward_code"}:
            ok = ok and (r.get("plan", {}).get("kg") or {}).get("query") == "08_entity_facts"
        results.append({"group": group, "q": q, "ok": ok, "want": want, "status": r.get("status"),
                        "query": (r.get("plan", {}).get("kg") or {}).get("query"), "answer": body.strip()[:400]})
    except RuntimeError as e:
        if str(e) != "LLM disabled" or group != "ward_code":
            raise
        # Grade the exact name, province and code on a single current Ward record.
        p = proc.process(q)
        expected = want.split(" | ")
        matches = [row for row in p["kg_results"] if row.get("type") == str(VN.Ward)
                   and [row.get(k) for k in ("name", "provinceName", "code")] == expected]
        body = json.dumps(matches, ensure_ascii=False, default=str)
        st = "answered" if p.get("kg_results") else "abstained"
        results.append({"group": group, "q": q, "ok": len(matches) == 1 and p["plan"]["kg"]["query"] == "08_entity_facts" and bool(check(body, st)), "want": want, "status": st + " (evidence only)",
                        "query": (p.get("plan", {}).get("kg") or {}).get("query"), "answer": body[:400]})
    except Exception as e:
        results.append({"group": group, "q": q, "ok": False, "want": want, "status": "ERROR", "answer": f"{type(e).__name__}: {e}"})
    if not results[-1]["ok"]:
        print("FAIL", group, "|", q, "| want", want[:80], "|", results[-1]["status"], results[-1].get("query"), "|",
              results[-1]["answer"][:150].replace("\n", " "), flush=True)
summary = defaultdict(lambda: [0, 0])
for r in results:
    summary[r["group"]][0] += r["ok"]
    summary[r["group"]][1] += 1
print(json.dumps({k: f"{a}/{b}" for k, (a, b) in summary.items()}, ensure_ascii=False, indent=1))
print("TOTAL", sum(r["ok"] for r in results), "/", len(results), "in", round(time.time() - started), "s")
json.dump(results, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
sys.exit(0 if all(r["ok"] for r in results) else 1)
