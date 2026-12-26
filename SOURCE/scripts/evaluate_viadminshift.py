"""Evaluate untouched external questions. Only the question reaches VieGo."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/review_2026-12-26"
REV = "a2a50883400f7ca914c6cc3605b90092387a0bd5"
URL = f"https://raw.githubusercontent.com/LLaammTTeerr/ViAdminShift/{REV}/data/benchmark/items.jsonl"
SHA = "475032a87d1c5ac372a4cfa2aab20187b5b11e597602547ec3d06def8e99b2a8"


def norm(s):
    return " ".join(unicodedata.normalize("NFC", s).casefold().split()).strip(" .!?")


def sample(raw):
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Unexpected ViAdminShift release")
    cases = [json.loads(line) for line in raw.splitlines()]
    known = set()
    for file in [ROOT/"SOURCE/evaluation/official_questions.jsonl",
                 *[ROOT/"artifacts/research_expansion_2026-10-30"/x
                   for x in ["research_gold.jsonl","manual_development_gold.jsonl"]]]:
        known.update(norm(json.loads(line)["question"]) for line in file.read_text().splitlines())
    chosen = []
    wards = set()
    for kind in ["T6_reverse", "T5_ward_successor", "T4_address"]:
        eligible = [r for r in cases if r["format"] == "short" and r["qtype"] == kind and
                    (not r["id"].endswith("-nd") if kind == "T4_address" else r["id"].endswith("__reform"))]
        n = 0
        for r in sorted(eligible, key=lambda x: hashlib.sha256(("VieGo26|" + x["id"]).encode()).digest()):
            code = r["meta"]["old_ward_code"]
            if norm(r["question"]) in known or (code and code in wards):
                continue
            if code:
                wards.add(code)
            known.add(norm(r["question"]))
            chosen.append(r)
            n += 1
            if n == 50:
                break
        if n != 50:
            raise ValueError(kind)
    return chosen


def score(case, status, answer):
    expected, body = norm(case["answer"]), norm(answer)
    # Unambiguous string diagnostics only. Mentioning a place is not proof of correctness.
    responds = status in {"answered","partial"}
    code = case["meta"]["new_province_code"] if case["qtype"]=="T6_reverse" else None
    suffix = re.search(r" (?:thành|là|thuộc) ((?:Tỉnh|Thành phố) [^()]+) \(mã (\d{2})\)\. \[1\]$",answer)
    matches = bool(responds and suffix and norm(suffix[1])==expected and suffix[2]==code)
    return dict(province_changed=case["meta"].get("province_changed"), target_code=code, destination_match=matches if code else None, exact=responds and body == expected,
                mention=responds and bool(re.search(r"(?<!\w)"+re.escape(expected)+r"(?!\w)", body)))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--items", type=Path, help="Local unmodified ViAdminShift items.jsonl")
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    rows = sample(args.items.read_bytes() if args.items else urlopen(URL, timeout=90).read())
    from vn_assistant.api import get_answer_service, chat, ChatRequest
    service = get_answer_service()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf8") as f:
        for i, row in enumerate(rows):
            result = chat(ChatRequest(question=row["question"], history=[]), service=service)
            answer = result["answer"].split("Nguồn minh chứng")[0].strip()
            record = {k:row[k] for k in ("id","qtype","question","answer")}
            record.update(status=result["status"], response=answer, **score(row,result["status"],answer))
            print(json.dumps(record,ensure_ascii=False),file=f,flush=True)
            if i%10 == 0:
                print(i+1, row["qtype"], result["status"],flush=True)


if __name__ == "__main__":
    main()
