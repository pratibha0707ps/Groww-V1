// HDFC MF Facts — chat UI (Phase 9).
// Talks to POST /api/chat and GET /api/meta. Nothing is saved in the browser:
// the conversation lives only in this page and is gone on refresh.
(() => {
  "use strict";

  const $ = (sel) => document.querySelector(sel);
  const chat = $("#chat");
  const messages = $("#messages");
  const welcome = $("#welcome");
  const form = $("#composer");
  const input = $("#question");
  const sendBtn = $("#send");
  const counter = $("#counter");
  const MAX = 500;

  const DEFAULT_EXAMPLES = [
    "What is the expense ratio of HDFC Flexi Cap Fund?",
    "What is the lock-in period of HDFC ELSS Tax Saver?",
    "How do I download my capital-gains statement?",
  ];
  const EXAMPLE_TAGS = ["Expense ratio", "ELSS lock-in", "Statements"];

  const LABELS = {
    refusal: ["Facts only", '<path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6l7-3z"/><path d="M12 8v5M12 16v.5"/>'],
    blocked: ["Personal details blocked", '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>'],
    clarify: ["Which scheme?", '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17v.5"/>'],
    not_found: ["Not in my sources", '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>'],
    out_of_scope: ["Not covered", '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>'],
    error: ["Couldn't answer", '<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16v.5"/>'],
  };

  let busy = false;

  // ---------- helpers ----------
  function formatDate(iso) {
    if (!iso) return "";
    const d = new Date(iso + "T00:00:00");
    if (isNaN(d)) return iso;
    return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  }

  function domainOf(url) {
    try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; }
  }

  function scrollToEnd() {
    requestAnimationFrame(() => { chat.scrollTop = chat.scrollHeight; });
  }

  function setBusy(state) {
    busy = state;
    input.disabled = state;
    updateSend();
  }

  function updateSend() {
    const len = input.value.trim().length;
    sendBtn.disabled = busy || len === 0;
    const remaining = MAX - input.value.length;
    counter.textContent = remaining <= 80 ? `${remaining} left` : "";
    counter.classList.toggle("near", remaining <= 30);
  }

  function autoGrow() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 160) + "px";
  }

  // ---------- rendering (textContent only: user and source text is never parsed as HTML) ----------
  function addUser(text) {
    const node = $("#tpl-user").content.cloneNode(true);
    node.querySelector(".bubble").textContent = text;
    messages.appendChild(node);
    return messages.lastElementChild.querySelector(".bubble");
  }

  // If the server blocked the message for personal details, hide it on screen too.
  function maskBubble(bubble) {
    bubble.textContent = "Message hidden — it contained personal details";
    bubble.classList.add("masked");
  }

  function addBot(resp) {
    const node = $("#tpl-bot").content.cloneNode(true);
    const card = node.querySelector(".card");
    const type = resp.type || "error";
    if (type !== "answer") card.classList.add(type);

    const label = LABELS[type];
    if (label) {
      const el = node.querySelector(".card-label");
      el.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${label[1]}</svg>`; // static icon markup
      el.append(document.createTextNode(label[0]));
    }

    node.querySelector(".answer").textContent = resp.answer || "Something went wrong. Please try again.";

    const src = node.querySelector(".source");
    if (resp.source && resp.source.url) {
      src.href = resp.source.url;
      src.querySelector(".source-title").textContent = resp.source.title || "Source";
      src.querySelector(".source-domain").textContent = domainOf(resp.source.url);
      src.setAttribute("aria-label", `Source: ${resp.source.title || domainOf(resp.source.url)} (opens in a new tab)`);
    } else {
      src.hidden = true;
    }

    const upd = node.querySelector(".updated");
    if (type === "answer" && resp.last_updated) {
      upd.textContent = `Last updated from sources: ${formatDate(resp.last_updated)}`;
    } else {
      upd.hidden = true;
    }
    messages.appendChild(node);
  }

  function showTyping() {
    const node = $("#tpl-typing").content.cloneNode(true);
    messages.appendChild(node);
    return messages.lastElementChild;
  }

  // ---------- API ----------
  async function ask(question) {
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      let body = null;
      try { body = await res.json(); } catch { /* non-JSON error page */ }
      if (body && body.answer) return body;
      return { type: "error", answer: res.status === 429
        ? "Too many questions in a short time. Please wait a minute and try again."
        : "Something went wrong. Please try again." };
    } catch {
      return { type: "error", answer: "Can't reach the server. Check your connection and try again." };
    }
  }

  async function send(text) {
    const question = text.trim().slice(0, MAX);
    if (!question || busy) return;
    welcome.hidden = true;
    const bubble = addUser(question);
    input.value = "";
    autoGrow();
    setBusy(true);
    const typing = showTyping();
    scrollToEnd();
    const resp = await ask(question);
    typing.remove();
    if (resp.type === "blocked") maskBubble(bubble);
    addBot(resp);
    setBusy(false);
    scrollToEnd();
    input.focus();
  }

  // ---------- welcome content from /api/meta (with built-in fallback) ----------
  function renderExamples(list) {
    const box = $("#examples");
    box.textContent = "";
    list.slice(0, 3).forEach((q, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "example";
      b.setAttribute("role", "listitem");
      const tag = document.createElement("span");
      tag.className = "ex-tag";
      tag.textContent = EXAMPLE_TAGS[i] || "Example";
      const t = document.createElement("span");
      t.textContent = q;
      b.append(tag, t);
      b.addEventListener("click", () => send(q));
      box.appendChild(b);
    });
  }

  async function loadMeta() {
    renderExamples(DEFAULT_EXAMPLES);
    try {
      const res = await fetch("/api/meta");
      if (!res.ok) return;
      const meta = await res.json();
      if (meta.welcome) $("#welcome-text").textContent = meta.welcome;
      if (Array.isArray(meta.examples) && meta.examples.length) renderExamples(meta.examples);
      if (meta.note) $("#facts-note span").textContent = meta.note;
      if (meta.disclaimer) $("#disclaimer").textContent = meta.disclaimer;
    } catch { /* keep defaults */ }
  }

  // ---------- events ----------
  form.addEventListener("submit", (e) => { e.preventDefault(); send(input.value); });
  input.addEventListener("input", () => { autoGrow(); updateSend(); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      send(input.value);
    }
  });
  $("#new-chat").addEventListener("click", () => {
    if (busy) return;
    messages.textContent = "";
    welcome.hidden = false;
    input.value = "";
    autoGrow();
    updateSend();
    input.focus();
  });

  // shorter placeholder on narrow screens so it fits on one line
  function setPlaceholder() {
    input.placeholder = window.innerWidth < 520
      ? "Ask about an HDFC fund…"
      : "Ask about expense ratio, exit load, SIP, lock-in…";
  }
  window.addEventListener("resize", setPlaceholder);

  setPlaceholder();
  loadMeta();
  updateSend();
  input.focus();
})();
