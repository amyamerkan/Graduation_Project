# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Two audiences, both confirmed:

- The graduation defense committee (hội đồng bảo vệ), watching a live demo on a laptop or projector. They judge first-screen impression and whether answers are correct and traceable.
- Vietnamese residents and travellers who look up the new administrative boundaries (after the 01/07/2025 reorganisation into 34 provinces/cities) or tourist destinations, on desktop and phone.

## Product Purpose

VieGo is a Vietnamese text Q&A assistant about old-to-new administrative boundaries and Vietnamese tourism. It answers from a knowledge graph (RDF/SPARQL) and a retrieval index (E5 + FAISS), with Qwen3-0.6B selecting claims, and it shows its sources. Success means a correct, cited answer, or an honest refusal when the data does not support one.

## Positioning

Every answer is checked against stored facts. Administrative-code questions are answered by structured lookup with code, province and snapshot-date checks, not by free LLM generation. Each claim carries a citation to its source.

## Operating Context

- A local FastAPI server (`vn_assistant.cli serve`) serves the static chat UI at `/`. The API is `/v1/chat`, `/health` and `/v1/system/warmup`.
- It runs on a CPU-only Windows laptop. Code lookups are instant; RAG/LLM answers take about 15–50 s.
- A conversation keeps its context: follow-up questions use the previous 12 turns.

## Capabilities and Constraints

- Chat responses can have these statuses: answered, partial, abstained, needs_clarification, small_talk.
- The UI must keep:
  - suggestions and the pending indicator with elapsed seconds;
  - retry and error states (timeout, offline, 503, 422, 429, malformed JSON);
  - copy answer and a sources list;
  - localStorage history (key `triviet.chat.v2`, 60 messages);
  - XSS-safe rendering (text only, http/https links only).
- `SOURCE/scripts/verify_ui.py` checks the UI against the real backend, so DOM changes must keep it passing or update it.
- **Map (confirmed):** the UI shows an interactive map of Vietnam divided into the **34 new provinces/cities**, which must always include the **Hoàng Sa** and **Trường Sa** archipelagos.
  - Clicking a province sends a question about it.
  - Provinces mentioned in an answer are highlighted.

## Brand Commitments

- The product name is "VieGo".
- The user asked for a design with strong Vietnamese cultural character.
- Any map of Vietnam must show Hoàng Sa and Trường Sa as part of Vietnam.

## Evidence on Hand

- Real data:
  - `data/structured_records.jsonl` (31,949 records);
  - the knowledge graph and FAISS metadata in `artifacts/`;
  - UI screenshots in `artifacts/ui_chatbot_2026-11-19/`.
- There are no testimonials, user counts or external benchmarks, and none may be invented.

## Product Principles

1. Be correct before being fluent. Show sources, and show refusals honestly.
2. Administrative facts are date-bound. Always say which snapshot an answer comes from.
3. The demo must work offline-tolerant on a CPU laptop. Never block the chat on decoration.
4. The interface is in Vietnamese first and uses Vietnamese place names exactly as the data gives them.

## Accessibility & Inclusion

- Chat must work by keyboard and screen reader (aria-live answers, labelled controls).
- The map must have a non-map path: every province action is also reachable as text or a button.
