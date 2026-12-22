"""Answer evaluation/official_questions.jsonl with text search and Qwen only, scored by the same rules as the full system.

The graph, the query templates and the refusals that depend on them are switched off; the text search, the model and the
citation check stay. The gap to verify_official_questions.py is what the graph contributes.
Usage (from SOURCE): PYTHONPATH=src python scripts/compare_text_only.py --output out.json
"""
import argparse
from collections import Counter
import json
from pathlib import Path

from verify_official_questions import judge
from vn_assistant import api, question_processing
from vn_assistant.generation import AnswerService

full_plan = question_processing.extract_query_plan


def text_only_plan(question, classification):
    plan = full_plan(question, classification)
    for key in ("kg_fallback", "recognition_of", "clarification", "requested_limit"):
        plan.pop(key, None)
    plan.update(route="rag", kg=None, rag={"domain": classification.domain, "top_k": 5}, scope="supported", warnings=[],
                constraints={key: [] for key in plan["constraints"]})
    return plan


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=Path(__file__).parents[1] / "evaluation/official_questions.jsonl")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    question_processing.extract_query_plan = text_only_plan
    processor = question_processing.QuestionProcessor(api.get_router(), None, api.get_faiss())
    service = AnswerService(processor, api.get_generator())
    details = []
    for line in args.cases.read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        result = service.answer(case["question"])
        details.append({**case, "outcome": judge(case, result), "status": result["status"],
                        "answer": result["answer"].split("Nguồn minh chứng")[0].strip()})
        print(details[-1]["outcome"], "|", case["question"], "|", details[-1]["answer"][:120].replace("\n", " / "), flush=True)
    groups = {name: dict(Counter(item["outcome"] for item in details if item["group"] == name)) for name in dict.fromkeys(d["group"] for d in details)}
    report = {"cases": len(details), **Counter(item["outcome"] for item in details), "groups": groups, "details": details}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print({key: value for key, value in report.items() if key != "details"})
