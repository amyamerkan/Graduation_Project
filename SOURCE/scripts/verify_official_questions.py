"""Score a warmed VieGo server on evaluation/official_questions.jsonl.

The expected answers come from resolutions, the Statistics Office list and official sites; two tourism questions can only
rely on the national tourism database, which VieGo also uses. The
questions were fixed before the system had answered any of them. Three outcomes are kept apart, because a refusal is
incomplete while a wrong answer misleads: correct, refused (or asked back), wrong.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen


def ask(url, question):
    payload = json.dumps({"question": question, "history": []}).encode()
    with urlopen(Request(url.rstrip("/") + "/v1/chat", payload, {"Content-Type": "application/json"}), timeout=150) as response:
        return json.load(response)


def judge(case, result):
    body = result["answer"].split("Nguồn minh chứng")[0]
    has = lambda term: re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", body, re.I) is not None
    answered = result["status"] in {"answered", "partial"}
    if case["refuse"]:
        return "wrong" if answered else "correct"
    if not answered:
        return "refused"
    good = all(map(has, case["expect"])) and (not case["any"] or any(map(has, case["any"]))) and not any(map(has, case["forbid"]))
    return "correct" if good else "wrong"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8001")
    parser.add_argument("--cases", type=Path, default=Path(__file__).parents[1] / "evaluation/official_questions.jsonl")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cases = [json.loads(line) for line in args.cases.read_text(encoding="utf-8").splitlines() if line.strip()]
    details = []
    for case in cases:
        result = ask(args.url, case["question"])
        details.append({**case, "outcome": judge(case, result), "status": result["status"],
                        "query": (result["plan"].get("kg") or {}).get("query"), "answer": result["answer"].split("Nguồn minh chứng")[0].strip()})
    groups = {name: dict(Counter(item["outcome"] for item in details if item["group"] == name)) for name in dict.fromkeys(c["group"] for c in cases)}
    report = {"cases": len(details), **Counter(item["outcome"] for item in details), "groups": groups, "details": details}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for item in details:
        if item["outcome"] != "correct":
            print(item["outcome"], "|", item["question"], "|", item["query"], "|", item["answer"][:160].replace("\n", " / "))
    print({key: value for key, value in report.items() if key != "details"})
