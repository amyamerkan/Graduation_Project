"use strict";
const $ = (id) => document.getElementById(id);
const SVG = "http://www.w3.org/2000/svg";
const STORE = "triviet.chat.v2";
const GREETING_TITLE = "Xin chào, mình là VieGo";
const GREETING =
  "Bạn hỏi mình về địa giới hành chính cũ–mới hoặc điểm đến du lịch Việt Nam, bấm một tỉnh trên bản đồ, hoặc chọn một gợi ý bên dưới.";
const SUGGESTIONS = [
  "00008 thuộc địa phương nào?",
  "Tỉnh Hà Giang sau sáp nhập thuộc tỉnh nào?",
  "Giới thiệu các hoạt động tham quan tại Hồ Hoàn Kiếm.",
  "Phố cổ Hội An ở đâu?",
];
const STATUS = {
  partial: "Có thông tin cần làm rõ",
  abstained: "Chưa đủ căn cứ để kết luận",
  needs_clarification: "Cần thêm thông tin",
};
let messages = [];
let pending = false;
let pendingTimer = null;
let freshAnswer = null; // the answer that just arrived gets the stamp-press motion once
let stampCount = 0;
const map = { provinces: [], byCode: new Map(), names: [], focus: null };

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
const svg = (tag, attrs = {}) => {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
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

/* ---------- Map: 34 provinces/cities with Hoàng Sa and Trường Sa ---------- */

const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
function placesIn(text) {
  // Provinces named in a text, by current name or by a pre-2025 name merged into them; first mention first.
  if (!map.names.length) return [];
  const re = new RegExp(`(?<!\\p{L})(${map.names.map((n) => escapeRe(n.label)).join("|")})(?!\\p{L})`, "gu");
  const found = [];
  for (const m of text.matchAll(re)) {
    const hit = map.names.find((n) => n.label === m[1]);
    found.push({ index: m.index, label: m[1], code: hit.code });
  }
  return found;
}
function setHint(province) {
  const hint = $("map-hint");
  if (!province) {
    hint.textContent = "Bấm một tỉnh, thành để hỏi về nơi đó.";
    return;
  }
  const others = province.merged.filter((m) => m !== province.short);
  hint.replaceChildren(
    make("strong", "", province.name),
    others.length
      ? ` · sáp nhập từ ${province.merged.map((m) => (province.partial.includes(m) ? `${m} (một phần)` : m)).join(", ")}`
      : " · không sáp nhập với tỉnh, thành khác",
  );
}
function setFocus(code) {
  map.focus = code;
  const root = $("vn-map");
  root.querySelector(".focus-ring")?.remove();
  for (const el of root.querySelectorAll(".province")) el.classList.toggle("focus", el.dataset.code === code);
  const target = root.querySelector(`.province[data-code="${code}"]`);
  if (target) root.append(svg("path", { d: target.getAttribute("d"), class: "focus-ring", "aria-hidden": "true" }));
}
function markMentioned(codes) {
  for (const el of $("vn-map").querySelectorAll(".province")) el.classList.toggle("mentioned", codes.has(el.dataset.code));
}
function askProvince(province) {
  setFocus(province.code);
  $("map-hint").replaceChildren("Đang hỏi về ", make("strong", "", province.name), "…");
  closeMapOnPhone();
  submit(`${province.name} có mã hành chính là gì?`);
}
function closeMapOnPhone() {
  if (!$("map-toggle").offsetParent) return; // the toggle only shows on narrow screens
  $("map-toggle").setAttribute("aria-expanded", "false");
  $("map-toggle").textContent = "Xem bản đồ";
  document.querySelector(".stamp").classList.remove("open");
}
async function loadMap() {
  let data;
  try {
    const res = await fetch("/assets/vn-map.json");
    if (!res.ok) throw new Error();
    data = await res.json();
  } catch (_) {
    $("map-hint").textContent = "Chưa tải được bản đồ. Bạn vẫn có thể hỏi trực tiếp trong khung trò chuyện.";
    return;
  }
  const root = $("vn-map");
  root.setAttribute("viewBox", data.viewBox);
  const land = svg("g");
  for (const p of data.provinces) {
    map.byCode.set(p.code, p);
    const path = svg("path", { d: p.d, class: `province ink-${p.ink}`, "data-code": p.code });
    path.addEventListener("click", () => askProvince(p));
    path.addEventListener("mouseenter", () => setHint(p));
    path.addEventListener("mouseleave", () => setHint(map.byCode.get(map.focus)));
    land.append(path);
    for (const label of new Set([p.short, ...p.merged])) map.names.push({ label, code: p.code });
  }
  map.names.sort((a, b) => b.label.length - a.label.length);
  const sea = svg("g", { "aria-hidden": "true" });
  for (const group of ["Hoàng Sa", "Trường Sa"]) {
    for (const d of data.islands.filter((i) => i.group === group))
      sea.append(svg("circle", { cx: d.x, cy: d.y, r: 1.4, class: "islet" }));
    const [lx, ly] = data.labels[group];
    const label = svg("text", { x: lx, y: ly, class: "sea-label", "text-anchor": "middle" });
    label.textContent = `Quần đảo ${group}`;
    sea.append(label);
  }
  const [bx, by] = data.labels["Biển Đông"];
  const big = svg("text", { x: bx, y: by, class: "sea-label big", "text-anchor": "middle" });
  big.textContent = "BIỂN ĐÔNG";
  sea.append(big);
  root.replaceChildren(sea, land);
  // The folded phone strip still shows the whole country, archipelagos included.
  $("mini-map").setAttribute("viewBox", data.viewBox);
  $("mini-map").replaceChildren(...[...root.childNodes].map((n) => n.cloneNode(true)));
  const select = $("province-select");
  for (const p of [...data.provinces].sort((a, b) => a.short.localeCompare(b.short, "vi"))) {
    const option = make("option", "", p.name);
    option.value = p.code;
    select.append(option);
  }
  map.provinces = data.provinces;
  render();
}

/* ---------- Answers ---------- */

function postmark(place, date, fresh) {
  // A round postmark: ĐÃ KIỂM TRA on top, the province along the bottom, the data date across the middle.
  const id = `pm-${++stampCount}`;
  const mark = svg("svg", {
    viewBox: "0 0 120 120",
    class: "postmark" + (fresh ? " fresh" : ""),
    role: "img",
    "aria-label": `Dấu đã kiểm tra: ${place}, dữ liệu ngày ${date.join("/")}`,
  });
  mark.append(
    svg("path", { id: `${id}-top`, d: "M16,60 A44,44 0 0,1 104,60", fill: "none" }),
    svg("path", { id: `${id}-bot`, d: "M10,60 A50,50 0 0,0 110,60", fill: "none" }),
    svg("circle", { cx: 60, cy: 60, r: 57, fill: "none", stroke: "currentColor", "stroke-width": 3 }),
    svg("circle", { cx: 60, cy: 60, r: 39, fill: "none", stroke: "currentColor", "stroke-width": 1.3 }),
    svg("path", { d: "M24,49H96M24,73H96", stroke: "currentColor", "stroke-width": 1.3 }),
  );
  const ring = (href, text, size) => {
    const t = svg("text", { "font-size": size, "font-weight": 800, "letter-spacing": 1.2 });
    const tp = svg("textPath", { href: `#${href}`, startOffset: "50%", "text-anchor": "middle" });
    tp.textContent = text;
    t.append(tp);
    return t;
  };
  const day = svg("text", { x: 60, y: 65, "text-anchor": "middle", "font-size": 11.5, "font-weight": 800 });
  day.textContent = date.join(".");
  mark.append(ring(`${id}-top`, "ĐÃ KIỂM TRA", 10), ring(`${id}-bot`, place.toUpperCase(), place.length > 11 ? 8.5 : 10), day);
  return mark;
}
function answerText(text, places) {
  // Province names become marked spans; everything stays text nodes.
  // When an answer names a pre-2025 unit and the province it became, the pair is set apart: former → current.
  const former = (p) => map.byCode.get(p.code)?.short !== p.label;
  const change = places.some(former) && places.some((p) => !former(p));
  const box = make("div", "answer-text");
  let at = 0;
  for (const p of places) {
    if (p.index < at) continue;
    box.append(text.slice(at, p.index), make("span", change ? `place ${former(p) ? "former" : "current"}` : "place", p.label));
    at = p.index + p.label.length;
  }
  box.append(text.slice(at));
  return box;
}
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
  const el = make("div", "message " + m.role + (m.greeting ? " greeting" : ""));
  if (m.greeting) {
    const heading = make("strong", "greeting-title", GREETING_TITLE);
    heading.append(make("span", "", "."));
    el.append(heading, m.content);
    return el;
  }
  if (m.role === "user") {
    el.textContent = m.content;
    return el;
  }
  if (m.error) {
    el.append(make("div", "error-text", m.content));
    const retry = make("button", "retry ghost-button", "Thử lại câu hỏi");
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
  const text = m.content.split("\n\nNguồn minh chứng:")[0];
  const places = placesIn(text);
  const verified = r.generation_mode === "structured_kg" && r.cross_check?.question_constraints_checked === true;
  // KG-only answers were re-rendered from graph facts and matched exactly, so they count as checked too.
  const kgChecked =
    !verified && r.status === "answered" &&
    r.citations?.length > 0 && r.citations.every((c) => c.kind === "kg");
  const date = text.match(/(?:danh mục ngày|hiệu lực từ ngày)\s+(\d{2})\/(\d{2})\/(\d{4})/); // the data's own date, never a date in prose
  const place = places.length && map.byCode.get(places[0].code);
  const stamped = (verified || kgChecked) && place && date;
  if (stamped) {
    el.classList.add("postmarked");
    el.append(postmark(place.short, date.slice(1), m === freshAnswer));
  }
  el.append(answerText(text, places));
  const label =
    r.status === "answered"
      ? verified ? "Đã kiểm tra mã và điều kiện tra cứu" : kgChecked ? "Đã đối chiếu đồ thị tri thức" : "Có minh chứng trích dẫn"
      : STATUS[r.status];
  const meta = make("div", "meta");
  // Use the verified style only for a postmarked answer.
  if (label) meta.append(make("span", `answer-status ${r.status}${stamped ? " verified" : ""}`, label));
  if (r.context_resolution?.resolved) meta.append(make("span", "", "Đã liên kết ngữ cảnh"));
  if (Number.isFinite(r.timings_ms?.total)) meta.append(make("span", "", `${(r.timings_ms.total / 1000).toFixed(2)} giây${r.cached ? " · đã trả lời trước đó" : ""}`));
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
  meta.append(copy);
  el.append(meta);
  if (Array.isArray(r.citations) && r.citations.length) el.append(sources(r.citations));
  return el;
}
function syncMap() {
  // The latest answer drives the map: its places are tinted, its first place gets the focus ring.
  const last = [...messages].reverse().find((m) => m.role === "assistant" && !m.error);
  const places = last ? placesIn(last.content.split("\n\nNguồn minh chứng:")[0]) : [];
  markMentioned(new Set(places.map((p) => p.code)));
  if (last && places.length && last.result?.status === "answered") {
    setFocus(places[0].code);
    setHint(map.byCode.get(places[0].code));
  }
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
  if (map.provinces.length && !pending) syncMap();
  inputState();
  $("messages").scrollTop = messages.length ? $("messages").scrollHeight : 0;
}
function inputState() {
  const input = $("question");
  if (input.offsetWidth) {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight + 2, 160) + "px";
  }
  $("send").disabled = pending || input.value.trim().length < 2;
  $("province-ask").disabled = pending || !$("province-select").value;
}
let retryTimer;
async function connect(attempt = 0) {
  clearTimeout(retryTimer);
  $("reconnect").hidden = true;
  const label = $("connection-label");
  const set = (text, state) => {
    label.textContent = text;
    label.dataset.state = state;
  };
  try {
    let res = await fetch("/health", { signal: AbortSignal.timeout(10000) });
    if (!res.ok) throw new Error();
    const s = await res.json();
    if (!s.llm?.ready || !s.kg_ready || !s.faiss_ready) {
      set("Đang chuẩn bị mô hình…", "warming");
      res = await fetch("/v1/system/warmup", { method: "POST", signal: AbortSignal.timeout(90000) });
      if (res.headers.get("X-VieGo-Mode") === "kg") {
        set("Chỉ tra cứu hành chính · thiếu Qwen", "down");
        $("reconnect").hidden = false;
        return;
      }
      if (!res.ok) throw new Error();
    }
    set("Sẵn sàng", "ready");
  } catch (_) {
    // Loading on a busy CPU can outlast one warmup request; keep trying instead of giving up.
    set("Mô hình chưa sẵn sàng · đang thử lại…", "down");
    if (attempt < 3) retryTimer = setTimeout(() => connect(attempt + 1), 5000 * 2 ** attempt);
    else {
      set("Chưa nạp được mô hình", "down");
      $("reconnect").hidden = false;
    }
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
    .filter((m, i) => !m.error && !(m.role === "user" && messages[i + 1]?.error))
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
      body: JSON.stringify({ question: text, history }),
      signal: AbortSignal.timeout(90000),
    });
    let result;
    try {
      result = await res.json();
    } catch (_) {
      throw new Error("Phản hồi từ máy chủ chưa đọc được. Bạn thử lại nhé.");
    }
    if (!res.ok) throw new Error(errorText(res.status));
    freshAnswer = {
      role: "assistant",
      content: result.answer || "Mình chưa có đủ dữ liệu cho câu hỏi này.",
      result: {
        status: result.status,
        generation_mode: result.generation_mode,
        cross_check: { question_constraints_checked: result.cross_check?.question_constraints_checked === true },
        citations: result.citations?.map(({ number, kind, title, source, source_url }) => ({ number, kind, title, source, source_url })),
        timings_ms: result.timings_ms,
        cached: result.cached === true,
        context_resolution: result.context_resolution,
      },
    };
    messages.push(freshAnswer);
  } catch (error) {
    const content =
      error.name === "TimeoutError"
        ? "Đã hết thời gian chờ phản hồi. Bạn có thể thử lại câu hỏi."
        : error instanceof TypeError
          ? "Không kết nối được máy chủ. Bạn kiểm tra máy chủ đã chạy chưa rồi thử lại nhé."
          : error.message;
    messages.push({ role: "assistant", content, error: true, question: text });
  } finally {
    pending = false;
    messages = messages.slice(-60);
    persist();
    render();
    freshAnswer = null;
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
$("province-select").addEventListener("change", inputState);
$("province-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const province = map.byCode.get($("province-select").value);
  if (province && !pending) askProvince(province);
});
$("map-toggle").onclick = () => {
  const open = document.querySelector(".stamp").classList.toggle("open");
  $("map-toggle").setAttribute("aria-expanded", String(open));
  $("map-toggle").textContent = open ? "Đóng bản đồ" : "Xem bản đồ";
  if (!open) inputState();
};
$("new-chat").onclick = () => {
  if (pending) return;
  messages = [];
  persist();
  map.focus = null;
  $("vn-map").querySelector(".focus-ring")?.remove();
  for (const el of $("vn-map").querySelectorAll(".province")) el.classList.remove("focus", "mentioned");
  setHint(null);
  render();
  $("question").focus();
};
render();
loadMap();
$("reconnect").onclick = () => connect();
connect();
addEventListener("resize", inputState);
addEventListener("load", inputState); // re-measure the textarea once fonts/CSS are applied
