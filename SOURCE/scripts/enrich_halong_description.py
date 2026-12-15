"""Give "Vịnh Hạ Long" the official introduction text, not only its one-line location.

append_selected_destinations.py kept only the "Vị trí:" sentence, so questions such as
"Vịnh Hạ Long có gì tham quan" had nothing to answer from and retrieval fell back to pages
that merely mention Hạ Long (Vịnh Lan Hạ). The page is read from the HTTP cache saved on
2026-10-24; nothing is downloaded and the record id stays the same.
"""
from datetime import datetime, timezone
import json
from pathlib import Path

from vn_assistant.corpus_update import PublicCrawler, document_from_record, write_jsonl
from vn_assistant.dataio import iter_records

URL = "https://vietnamtourism.vn/index.php/tourism/items/1627/6"


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    soup = PublicCrawler(root / "data/raw/2026-10-24/http_cache").get(URL, check_robots=False)
    summary = soup.select_one(".tourism-summery .summery")
    intro = soup.select_one("#items-common .items-content-description")
    if summary is None or intro is None:
        raise ValueError("Cached official Hạ Long page lacks its summary or introduction")
    # The source writes "Ðặc điểm" with Icelandic Eth (U+00D0); the corpus uses Vietnamese Đ.
    summary_text = summary.get_text(" ", strip=True).replace("Ð", "Đ")
    intro_text = intro.get_text(" ", strip=True)
    if not summary_text.startswith("Vị trí:") or "Quảng Ninh" not in summary_text or "Sự tích vịnh Hạ Long" not in intro_text:
        raise ValueError("Unexpected Hạ Long page content")
    description = summary_text + "\n" + intro_text

    structured_path, documents_path = root / "data/structured_records.jsonl", root / "data/rag_dataset_final.jsonl"
    structured = list(iter_records(structured_path))
    targets = [r for r in structured if r["record_type"] == "tourism_place" and r["data"]["name"] == "Vịnh Hạ Long"
               and r["source_url"] == URL]
    if len(targets) != 1:
        raise ValueError(f"Expected one Vịnh Hạ Long record from {URL}, found {len(targets)}")
    record = targets[0]
    before = len(record["data"]["description"])
    record["data"]["description"] = description
    record["data"]["description_basis"] = "official page summary and introduction (Giới thiệu tab), cached 2026-10-24"

    documents = list(iter_records(documents_path))
    replaced = [i for i, d in enumerate(documents) if d["id"] == record["record_id"]]
    if len(replaced) != 1:
        raise ValueError("Expected exactly one RAG document for the Hạ Long record")
    documents[replaced[0]] = document_from_record(record)

    write_jsonl(structured_path, structured)
    write_jsonl(documents_path, documents)
    report = {"record_id": record["record_id"], "source_url": URL, "description_chars_before": before,
              "description_chars_after": len(description), "updated_at": datetime.now(timezone.utc).isoformat()}
    (root / "artifacts/maintenance/halong_description_2026-11-26.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
