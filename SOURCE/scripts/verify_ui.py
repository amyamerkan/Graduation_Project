from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import traceback

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", default=None, help="Ví dụ chrome để dùng Chrome đã cài")
    parser.add_argument("--url", default="http://127.0.0.1:8001")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[2] / "artifacts/system_tests")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    screenshots = args.output / "screenshots"
    screenshots.mkdir(exist_ok=True)
    report = {"created_at": datetime.now(timezone.utc).isoformat(), "scope": "Chromium UI with live lookup, follow-up and map selection; explicit network fault simulation for exception tests.", "checks": []}
    def check(name, condition):
        report["checks"].append({"name": name, "passed": bool(condition)})
        if not condition:
            raise AssertionError(name)
        print(name, "PASS", flush=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, channel=args.channel)
        context = browser.new_context(viewport={"width": 1440, "height": 1000}, permissions=["clipboard-read", "clipboard-write"], reduced_motion="reduce")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(12000)
        try:
            page.goto(args.url, wait_until="networkidle", timeout=90000)
            check("greeting_visible", page.locator(".message.assistant").first.is_visible())
            page.locator("#vn-map .province").first.wait_for()
            check("map_has_34_provinces", page.locator("#vn-map .province").count() == 34)
            map_text = page.locator("#vn-map").inner_html()
            check("map_shows_hoang_sa_truong_sa", "Quần đảo Hoàng Sa" in map_text and "Quần đảo Trường Sa" in map_text
                  and page.locator("#vn-map .islet").count() > 0)
            page.screenshot(path=str(screenshots / "desktop-welcome.png"), full_page=True)
            field = page.get_by_label("Câu hỏi của bạn")
            send = page.get_by_role("button", name="Gửi câu hỏi", exact=True)
            check("empty_send_disabled", send.is_disabled())
            field.fill("00008 thuộc địa phương nào")
            send.click()
            page.locator(".answer-status").first.wait_for(timeout=90000)
            answer = page.locator(".answer-text").last.inner_text()
            check("real_kg_response", "00008" in answer and "Ngọc Hà" in answer and "Hà Nội" in answer and "Mường Ảng" not in answer)
            check("verified_code_badge", page.locator(".answer-status").last.inner_text() == "Đã kiểm tra mã và điều kiện tra cứu")
            check("answer_postmarked_and_mapped", page.locator(".message.assistant").last.locator(".postmark").count() == 1
                  and page.locator("#vn-map .province.focus").count() == 1)
            page.locator(".sources summary").last.click()
            check("real_sources_visible", page.locator(".source-card").count() > 0)
            field.fill("Đơn vị đó thuộc tỉnh nào?")
            field.press("Enter")
            page.locator(".answer-status").nth(1).wait_for(timeout=90000)
            check("real_conversational_context", "00008" in page.locator(".answer-text").last.inner_text())
            check("context_resolution_displayed", page.get_by_text("Đã liên kết ngữ cảnh", exact=True).last.is_visible())
            page.screenshot(path=str(screenshots / "desktop-answer.png"), full_page=True)
            report["mobile_widths"] = {}
            for width in (320, 360, 375, 412, 430, 768, 390):
                page.set_viewport_size({"width": width, "height": 844})
                report["mobile_widths"][width] = page.evaluate("document.documentElement.scrollWidth")
            check("mobile_no_horizontal_overflow", all(actual <= width for width, actual in report["mobile_widths"].items()))
            check("mobile_send_visible", page.locator("#send").is_visible())
            page.screenshot(path=str(screenshots / "mobile-answer.png"), full_page=True)
            page.set_viewport_size({"width": 1440, "height": 1000})
            page.reload(wait_until="networkidle")
            check("history_persisted", page.locator(".answer-text").count() == 2)
            check("verified_code_badge_persisted", page.locator(".answer-status").first.inner_text() == "Đã kiểm tra mã và điều kiện tra cứu")
            requests = []
            page.route("**/v1/chat", lambda route: requests.append(route))
            field.fill("Câu hỏi đang xử lý")
            field.press("Shift+Enter")
            check("shift_enter_newline", "\n" in field.input_value() and len(requests) == 0)
            field.press("Enter")
            page.locator("#pending").wait_for()
            page.wait_for_timeout(200)
            check("pending_prevents_duplicate", page.locator("#send").is_disabled() and len(requests) == 1)
            field.fill("Gửi thêm khi đang chờ")
            field.press("Enter")
            page.wait_for_timeout(100)
            check("enter_does_not_duplicate_pending", len(requests) == 1)
            for route in requests:
                try:
                    route.abort()
                except Exception:
                    pass
            page.locator("#pending").wait_for(state="detached")
            page.unroute("**/v1/chat")
            page.route("**/v1/chat", lambda route: route.fulfill(status=503, content_type="application/json", body='{"detail":"unavailable"}'))
            field.fill("Thử lỗi máy chủ")
            field.press("Enter")
            page.locator(".message.assistant").last.locator(".error-text").filter(has_text="chưa sẵn sàng").wait_for()
            check("server_503_is_explained", "chưa sẵn sàng" in page.locator(".error-text").last.inner_text())
            page.get_by_role("button", name="Thử lại câu hỏi").last.click()
            check("retry_restores_question", field.input_value() == "Thử lỗi máy chủ")
            page.unroute("**/v1/chat")
            page.route("**/v1/chat", lambda route: route.fulfill(status=200, content_type="text/html", body="<html>bad gateway</html>"))
            field.press("Enter")
            page.locator(".message.assistant").last.locator(".error-text").filter(has_text="chưa đọc được").wait_for()
            check("malformed_json_is_explained", "chưa đọc được" in page.locator(".error-text").last.inner_text())
            page.unroute("**/v1/chat")
            context.set_offline(True)
            field.fill("Thử khi mất mạng")
            field.press("Enter")
            page.locator(".message.assistant").last.locator(".error-text").filter(has_text="Không kết nối được").wait_for()
            check("offline_is_explained", "Không kết nối được" in page.locator(".error-text").last.inner_text())
            context.set_offline(False)
            payload = {"status": "answered", "answer": '<img src=x onerror="window.__xss=1"> Hồ Hoàn Kiếm', "citations": [
                {"number": 1, "kind": "rag", "title": '<script>window.__xss=1</script>', "source": "test", "source_url": "javascript:alert(1)"}], "timings_ms": {"total": 10}}
            page.route("**/v1/chat", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(payload)))
            field.fill("Thử hiển thị văn bản an toàn")
            field.press("Enter")
            page.get_by_text("Có minh chứng trích dẫn").last.wait_for()
            page.locator(".sources summary").last.click()
            check("html_is_text_not_executed", page.evaluate("window.__xss === undefined") and page.locator(".answer-text img").count() == 0)
            check("unsafe_source_link_rejected", page.locator(".message.assistant").last.locator(".source-card a").count() == 0)
            check("generic_answer_does_not_claim_question_verified", page.locator(".answer-status").last.inner_text() == "Có minh chứng trích dẫn")
            page.unroute("**/v1/chat")
            page.get_by_role("button", name="Trò chuyện mới").click()
            check("new_chat_clears_conversation", page.locator(".message").count() == 1)
            page.reload(wait_until="networkidle")
            check("cleared_chat_stays_cleared", page.locator(".message").count() == 1)
            page.locator("#province-select").select_option(label="Thành phố Đà Nẵng")
            page.get_by_role("button", name="Hỏi", exact=True).click()
            page.locator(".answer-status").first.wait_for(timeout=90000)
            check("province_list_asks_about_province", "Đà Nẵng" in page.locator(".message.user").last.inner_text()
                  and "Đà Nẵng" in page.locator(".answer-text").last.inner_text())
            check("no_browser_javascript_errors", not errors)
        except Exception as error:
            report["error"] = {"type": type(error).__name__, "message": str(error), "trace": traceback.format_exc()}
            page.screenshot(path=str(screenshots / "failure.png"), full_page=True)
        finally:
            report["browser_errors"] = errors
            report["passed"] = "error" not in report and all(item["passed"] for item in report["checks"])
            report["check_count"] = len(report["checks"])
            (args.output / "ui_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
            browser.close()
    print(json.dumps({"passed": report["passed"], "checks": report["check_count"], "report": str(args.output / "ui_report.json")}), flush=True)
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
