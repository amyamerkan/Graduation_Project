"use strict";
const $ = (id) => document.getElementById(id);
const STORE = "triviet.chat.v2";
const GREETING =
  "Xin chào, mình là Tri Việt. Bạn hỏi mình về địa giới hành chính cũ–mới hoặc điểm đến du lịch Việt Nam nhé, hoặc bấm một gợi ý bên dưới.";
let messages = [];
let pending = false;
let pendingTimer = null;
const SUGGESTIONS = [
  "00008 thuộc địa phương nào?",
  "Tỉnh Hà Giang sau sáp nhập thuộc tỉnh nào?",
  "Giới thiệu các hoạt động tham quan tại Hồ Hoàn Kiếm.",
  "Phố cổ Hội An ở đâu?",
];
try {
  const saved = JSON.parse(localStorage.getItem(STORE) || "[]");
  if (Array.isArray(saved))
    messages = saved
      .filter((m) => m && ["user", "assistant"].includes(m.role) && typeof m.content === "string")
      .slice(-60);
} catch (_) {}

const make = (tag, className, text) => {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text; // always text, never HTML
  return el;
};
function persist() {
  try {
    localStorage.setItem(STORE, JSON.stringify(messages.slice(-60)));
  } catch (_) {}
}
function safeUrl(value) {
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) && !url.username && !url.password ? url.href : null;
  } catch (_) {
    return null;
  }
}
const STATUS = {
  partial: "Có thông tin cần làm rõ",
  abstained: "Chưa đủ căn cứ để kết luận",
  needs_clarification: "Cần thêm thông tin",
};
function sources(citations) {
  const details = make("details", "sources");
  details.append(make("summary", "", `${citations.length} nguồn minh chứng`));
  citations.forEach((s, i) => {
    const card = make("div", "source-card");
    card.append(
      make("small", "", `[${s.number || i + 1}] ${s.kind === "kg" ? "Đồ thị tri thức" : "Văn bản truy xuất"}`),
      make("strong", "", s.title || "Minh chứng trong bộ dữ liệu"),
    );
    const url = safeUrl(s.source_url);
    if (url) {
      const link = make("a", "", s.source || "Mở tài liệu gốc");
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      card.append(link);
    } else card.append(make("span", "", s.source || "Dữ liệu cục bộ"));
    details.append(card);
  });
  return details;
}
function view(m) {
  const el = make("div", "message " + m.role);
  if (m.role === "user" || m.greeting) {
    el.textContent = m.content;
    return el;
  }
  if (m.error) {
    el.append(make("div", "error-text", m.content));
    const retry = make("button", "retry", "Thử lại câu hỏi");
    retry.type = "button";
    retry.onclick = () => {
      $("question").value = m.question || "";
      inputState();
      $("question").focus();
    };
    el.append(retry);
    return el;
  }
  const r = m.result || {};
  el.append(make("div", "answer-text", m.content.split("\n\nNguồn minh chứng:")[0]));
  const verified = r.generation_mode === "structured_kg" && r.cross_check?.question_constraints_checked === true;
  const label = r.status === "answered" ? (verified ? "Đã kiểm tra mã và điều kiện tra cứu" : "Có minh chứng trích dẫn") : STATUS[r.status];
  const meta = make("div", "meta");
  if (label) meta.append(make("span", "answer-status " + r.status, label));
  const copy = make("button", "link-button", "Sao chép");
  copy.type = "button";
  copy.onclick = async () => {
    try {
      await navigator.clipboard.writeText(m.content);
      copy.textContent = "Đã sao chép";
    } catch (_) {
      copy.textContent = "Chưa sao chép được";
    }
  };
  if (r.context_resolution?.resolved) meta.append(" · ", make("span", "", "Đã liên kết ngữ cảnh"));
  if (Number.isFinite(r.timings_ms?.total)) meta.append(` · ${(r.timings_ms.total / 1000).toFixed(2)} giây`);
  meta.append(copy);
  el.append(meta);
  if (Array.isArray(r.citations) && r.citations.length) el.append(sources(r.citations));
  return el;
}
function render() {
  const all = [{ role: "assistant", content: GREETING, greeting: true }, ...messages];
  $("messages").replaceChildren(...all.map(view));
  if (!messages.length) {
    const chips = make("div", "suggestions");
    for (const text of SUGGESTIONS) {
      const chip = make("button", "chip", text);
      chip.type = "button";
      chip.onclick = () => submit(text);
      chips.append(chip);
    }
    $("messages").append(chips);
  }
  clearInterval(pendingTimer);
  if (pending) {
    const wait = make("div", "message assistant");
    wait.id = "pending";
    const dots = make("span", "typing");
    dots.append(make("i"), make("i"), make("i"));
    const label = make("span", "pending-label", "Đang tra cứu…");
    wait.append(dots, label);
    const started = Date.now();
    // Answers can take 10–30 s on CPU; show progress so the wait does not look frozen.
    pendingTimer = setInterval(() => {
      label.textContent = `Đang tra cứu và đối chiếu nguồn… ${Math.round((Date.now() - started) / 1000)} giây`;
    }, 1000);
    $("messages").append(wait);
  }
  $("messages").scrollTop = $("messages").scrollHeight;
  inputState();
}
function inputState() {
  const input = $("question");
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight + 2, 160) + "px"; // +2: border-box borders
  $("send").disabled = pending || input.value.trim().length < 2;
}
async function connect() {
  const label = $("connection-label");
  try {
    let res = await fetch("/health", { signal: AbortSignal.timeout(10000) });
    if (!res.ok) throw new Error();
    const s = await res.json();
    if (!s.llm?.ready || !s.kg_ready || !s.faiss_ready) {
      label.textContent = "Đang chuẩn bị mô hình…";
      res = await fetch("/v1/system/warmup", { method: "POST", signal: AbortSignal.timeout(90000) });
      if (!res.ok) throw new Error();
    }
    label.textContent = "Sẵn sàng";
  } catch (_) {
    label.textContent = "Mô hình chưa sẵn sàng";
  }
}
function errorText(status) {
  if (status === 503) return "Mô hình hoặc dữ liệu đang chưa sẵn sàng. Bạn thử lại sau nhé.";
  if (status === 422 || status === 400) return "Câu hỏi chưa phù hợp hoặc quá dài. Bạn thử diễn đạt ngắn hơn nhé.";
  if (status === 429) return "Hệ thống đang xử lý nhiều câu hỏi. Bạn thử lại sau ít giây nhé.";
  return "Máy chủ gặp lỗi khi xử lý. Bạn có thể thử lại câu hỏi.";
}
async function submit(text) {
  text = text.trim();
  if (pending || text.length < 2 || text.length > 2000) return;
  const history = messages
    .filter((m) => !m.error)
    .slice(-12)
    .map((m) => ({ role: m.role, content: m.content.slice(0, 12000) }));
  messages.push({ role: "user", content: text });
  pending = true;
  $("question").value = "";
  render();
  try {
    const res = await fetch("/v1/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text, top_k: 3, history }),
      signal: AbortSignal.timeout(90000),
    });
    let result;
    try {
      result = await res.json();
    } catch (_) {
      throw new Error("Phản hồi từ máy chủ chưa đọc được. Bạn thử lại nhé.");
    }
    if (!res.ok) throw new Error(errorText(res.status));
    messages.push({
      role: "assistant",
      content: result.answer || "Mình chưa có đủ dữ liệu cho câu hỏi này.",
      result: {
        status: result.status,
        generation_mode: result.generation_mode,
        cross_check: { question_constraints_checked: result.cross_check?.question_constraints_checked === true },
        citations: result.citations?.map(({ number, kind, title, source, source_url }) => ({ number, kind, title, source, source_url })),
        timings_ms: result.timings_ms,
        context_resolution: result.context_resolution,
      },
    });
  } catch (error) {
    const content =
      error.name === "TimeoutError"
        ? "Đã hết thời gian chờ phản hồi. Bạn có thể thử lại câu hỏi."
        : error instanceof TypeError
          ? "Không kết nối được backend. Bạn kiểm tra máy chủ và thử lại nhé."
          : error.message;
    messages.push({ role: "assistant", content, error: true, question: text });
  } finally {
    pending = false;
    messages = messages.slice(-60);
    persist();
    render();
    $("question").focus();
  }
}

$("chat-form").addEventListener("submit", (e) => {
  e.preventDefault();
  submit($("question").value);
});
$("question").addEventListener("input", inputState);
$("question").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    submit($("question").value);
  }
});
$("new-chat").onclick = () => {
  if (pending) return;
  messages = [];
  persist();
  render();
  $("question").focus();
};
render();
connect();
addEventListener("load", inputState); // re-measure the textarea once fonts/CSS are applied
