const state = {
  sessionId: null,
  config: null,
  isBusy: false,
  authEnabled: false,
};

const el = {
  appShell: document.getElementById("appShell"),
  loginOverlay: document.getElementById("loginOverlay"),
  loginPublicWarning: document.getElementById("loginPublicWarning"),
  loginForm: document.getElementById("loginForm"),
  loginUsername: document.getElementById("loginUsername"),
  loginPassword: document.getElementById("loginPassword"),
  loginError: document.getElementById("loginError"),
  loginSubmitBtn: document.getElementById("loginSubmitBtn"),
  logoutBtn: document.getElementById("logoutBtn"),
  sessionsSection: document.getElementById("sessionsSection"),
  sandboxSection: document.getElementById("sandboxSection"),
  sidebar: document.getElementById("sidebar"),
  mobileMenuBtn: document.getElementById("mobileMenuBtn"),
  statusDot: document.getElementById("statusDot"),
  statusText: document.getElementById("statusText"),
  newChatBtn: document.getElementById("newChatBtn"),
  sessionList: document.getElementById("sessionList"),
  toolList: document.getElementById("toolList"),
  sandboxList: document.getElementById("sandboxList"),
  refreshSandboxBtn: document.getElementById("refreshSandboxBtn"),
  openSettingsBtn: document.getElementById("openSettingsBtn"),
  bannerSettingsBtn: document.getElementById("bannerSettingsBtn"),
  modelPill: document.getElementById("modelPill"),
  modelLabel: document.getElementById("modelLabel"),
  chatTitle: document.getElementById("chatTitle"),
  setupBanner: document.getElementById("setupBanner"),
  welcomeScreen: document.getElementById("welcomeScreen"),
  messages: document.getElementById("messages"),
  chatScroll: document.getElementById("chatScroll"),
  chatForm: document.getElementById("chatForm"),
  promptInput: document.getElementById("promptInput"),
  sendBtn: document.getElementById("sendBtn"),
  settingsModal: document.getElementById("settingsModal"),
  closeSettingsBtn: document.getElementById("closeSettingsBtn"),
  cancelSettingsBtn: document.getElementById("cancelSettingsBtn"),
  settingsForm: document.getElementById("settingsForm"),
  providerSelect: document.getElementById("providerSelect"),
  modelInput: document.getElementById("modelInput"),
  modelChips: document.getElementById("modelChips"),
  geminiFields: document.getElementById("geminiFields"),
  openaiFields: document.getElementById("openaiFields"),
  geminiKeyInput: document.getElementById("geminiKeyInput"),
  openaiBaseUrlInput: document.getElementById("openaiBaseUrlInput"),
  openaiKeyInput: document.getElementById("openaiKeyInput"),
  presetOpenAIBtn: document.getElementById("presetOpenAIBtn"),
  presetOllamaBtn: document.getElementById("presetOllamaBtn"),
  settingsError: document.getElementById("settingsError"),
};

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderInlineMarkdown(rawLine) {
  return String(rawLine)
    .split(/(`[^`]+`)/g)
    .map((part) => {
      if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
        return `<code>${escapeHtml(part.slice(1, -1))}</code>`;
      }
      return escapeHtml(part)
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\*([^*]+)\*/g, "<em>$1</em>");
    })
    .join("");
}

function renderMarkdownSafe(rawText) {
  if (!rawText) return "";
  const container = document.createElement("div");
  container.className = "msg-text";

  const normalized = String(rawText).replace(/\r\n/g, "\n");
  const segments = normalized.split(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g);
  for (let i = 0; i < segments.length; i++) {
    if (i % 3 === 0) {
      const textChunk = segments[i].trim();
      if (!textChunk) continue;
      const blocks = textChunk.split(/\n{2,}/);
      for (const block of blocks) {
        const lines = block.split("\n");
        const isUnordered = lines.every((l) => /^\s*[-*]\s+/.test(l));
        const isOrdered = lines.every((l) => /^\s*\d+\.\s+/.test(l));
        if (isUnordered) {
          const ul = document.createElement("ul");
          for (const line of lines) {
            const li = document.createElement("li");
            li.innerHTML = renderInlineMarkdown(line.replace(/^\s*[-*]\s+/, ""));
            ul.appendChild(li);
          }
          container.appendChild(ul);
        } else if (isOrdered) {
          const ol = document.createElement("ol");
          for (const line of lines) {
            const li = document.createElement("li");
            li.innerHTML = renderInlineMarkdown(line.replace(/^\s*\d+\.\s+/, ""));
            ol.appendChild(li);
          }
          container.appendChild(ol);
        } else {
          const p = document.createElement("p");
          p.innerHTML = lines.map((l) => renderInlineMarkdown(l)).join("<br>");
          container.appendChild(p);
        }
      }
    } else if (i % 3 === 1) {
      const lang = segments[i] || "text";
      const codeText = segments[i + 1] || "";
      i += 1;

      const wrapper = document.createElement("div");
      wrapper.className = "code-block";

      const header = document.createElement("div");
      header.className = "code-header";
      const langSpan = document.createElement("span");
      langSpan.textContent = lang;
      const copyBtn = document.createElement("button");
      copyBtn.type = "button";
      copyBtn.className = "copy-btn";
      copyBtn.textContent = "Nusxalash";
      copyBtn.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(codeText);
          copyBtn.textContent = "Nusxalandi ✓";
          setTimeout(() => (copyBtn.textContent = "Nusxalash"), 1400);
        } catch {
          copyBtn.textContent = "Xato";
        }
      });

      header.append(langSpan, copyBtn);
      const pre = document.createElement("pre");
      pre.textContent = codeText;
      wrapper.append(header, pre);
      container.appendChild(wrapper);
    }
  }
  return container;
}

function createToolCard(step) {
  const details = document.createElement("details");
  details.className = "tool-card";
  if (step.name === "run_python") {
    details.open = true;
  }

  const summary = document.createElement("summary");
  const left = document.createElement("div");
  left.className = "tool-left";
  left.innerHTML = `<span>⚙</span><strong>${escapeHtml(step.name)}</strong>`;

  const badge = document.createElement("span");
  badge.className = "tool-badge";

  const body = document.createElement("div");
  body.className = "tool-body";

  const argsLabel = document.createElement("div");
  argsLabel.textContent = step.name === "run_python" ? "Python kod:" : "Parametrlar:";
  const argsPre = document.createElement("pre");
  argsPre.textContent =
    step.name === "run_python" && step.arguments?.code
      ? step.arguments.code
      : JSON.stringify(step.arguments || {}, null, 2);

  const outLabel = document.createElement("div");
  outLabel.textContent = "Natija:";
  const outPre = document.createElement("pre");

  body.append(argsLabel, argsPre, outLabel, outPre);
  summary.append(left, badge);
  details.append(summary, body);

  function setStatus(status, output, durationMs) {
    badge.className = "tool-badge " + status;
    if (status === "running") {
      badge.textContent = "Bajarilmoqda...";
      outPre.textContent = "...";
    } else if (status === "ok") {
      badge.textContent = `Tayyor (${durationMs ?? 0} ms)`;
      outPre.textContent = JSON.stringify(output, null, 2);
    } else {
      badge.textContent = `Xato (${durationMs ?? 0} ms)`;
      outPre.textContent = JSON.stringify(output, null, 2);
    }
  }

  if (step.output !== undefined) {
    const ok = step.output?.ok !== false;
    setStatus(ok ? "ok" : "err", step.output, step.duration_ms);
  } else {
    setStatus("running");
  }

  return { element: details, setStatus };
}

function scrollToBottom() {
  el.chatScroll.scrollTop = el.chatScroll.scrollHeight;
}

function appendUserMessage(text) {
  el.welcomeScreen.classList.add("hidden");
  const row = document.createElement("div");
  row.className = "msg-row user";
  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";
  bubble.textContent = text;
  row.appendChild(bubble);
  el.messages.appendChild(row);
  scrollToBottom();
}

function createAssistantMessageSlot(existingItem = null) {
  el.welcomeScreen.classList.add("hidden");
  const row = document.createElement("div");
  row.className = "msg-row assistant";
  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";

  const traceList = document.createElement("div");
  traceList.className = "tool-trace-list";
  const contentBox = document.createElement("div");

  bubble.append(traceList, contentBox);
  row.appendChild(bubble);
  el.messages.appendChild(row);

  if (existingItem) {
    for (const step of existingItem.tool_steps || []) {
      const card = createToolCard(step);
      traceList.appendChild(card.element);
    }
    const rendered = renderMarkdownSafe(existingItem.text || "");
    if (rendered) contentBox.appendChild(rendered);
  }

  scrollToBottom();
  return { row, bubble, traceList, contentBox };
}

async function fetchJson(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json();
  if (res.status === 401) {
    showLoginScreen(false);
    throw new Error(data.error || "Tizimga kirish talab qilinadi.");
  }
  if (!res.ok) {
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

async function refreshConfig() {
  const cfg = await fetchJson("/api/config");
  state.config = cfg;

  const isLocalOpenAI =
    cfg.provider === "openai_compatible" &&
    (cfg.openai_base_url.includes("localhost") || cfg.openai_base_url.includes("127.0.0.1"));
  const ready =
    cfg.provider === "gemini" ? cfg.has_gemini_key : cfg.has_openai_key || isLocalOpenAI;

  const isPublicGuest = Boolean(cfg.public_chat_mode && !cfg.auth_enabled);
  el.statusDot.className = "dot " + (ready ? "ok" : "warn");
  el.statusText.textContent = ready ? "Tayyor" : "API kalit kerak";
  el.setupBanner.classList.toggle("hidden", ready || isPublicGuest);
  el.openSettingsBtn.classList.toggle("hidden", isPublicGuest);
  el.sandboxSection.classList.toggle("hidden", isPublicGuest);
  el.sessionsSection.classList.toggle("hidden", isPublicGuest);
  el.modelPill.style.cursor = isPublicGuest ? "default" : "pointer";
  el.modelLabel.textContent = `${cfg.provider === "gemini" ? "Gemini" : "OpenAI"} • ${cfg.model}`;

  if (isPublicGuest) {
    const cards = document.querySelectorAll(".starter-card");
    if (cards[0]) {
      cards[0].setAttribute("data-prompt", "Kvadrat tenglamani yechish uchun Python funksiyasi yozib, tushuntirib ber.");
      cards[0].querySelector(".starter-title").textContent = "Python kod yordami";
      cards[0].querySelector(".starter-desc").textContent = "Dasturlash bo'yicha toza kod va tushuntirish olish";
    }
    if (cards[3]) {
      cards[3].setAttribute("data-prompt", "O'zbekistondagi 5 ta tarixiy shahar haqida qisqacha ma'lumot ber.");
      cards[3].querySelector(".starter-title").textContent = "Bilim va tahlil";
      cards[3].querySelector(".starter-desc").textContent = "Istalgan mavzuda tezkor va aniq javob olish";
    }
  }
}

async function refreshTools() {
  const data = await fetchJson("/api/tools");
  el.toolList.innerHTML = "";
  for (const tool of data.tools || []) {
    const span = document.createElement("span");
    span.className = "tool-pill";
    span.title = tool.description;
    span.textContent = tool.name;
    el.toolList.appendChild(span);
  }
}

async function refreshSandbox() {
  const data = await fetchJson("/api/sandbox");
  const files = data.files || [];
  el.sandboxList.innerHTML = "";
  if (!files.length) {
    el.sandboxList.innerHTML = '<div class="empty-hint">Fayllar yo\'q</div>';
    return;
  }
  for (const f of files) {
    const item = document.createElement("div");
    item.className = "sandbox-item";
    const name = document.createElement("span");
    name.textContent = f.path;
    const size = document.createElement("span");
    size.textContent = `${f.size_bytes} B`;
    item.append(name, size);
    el.sandboxList.appendChild(item);
  }
}

async function refreshSessions() {
  const data = await fetchJson("/api/sessions");
  const sessions = data.sessions || [];
  el.sessionList.innerHTML = "";
  if (!sessions.length) {
    el.sessionList.innerHTML = '<div class="empty-hint">Hozircha suhbatlar yo\'q</div>';
    return;
  }
  for (const s of sessions) {
    const btn = document.createElement("div");
    btn.className = "session-item" + (s.id === state.sessionId ? " active" : "");

    const title = document.createElement("span");
    title.className = "session-title";
    title.textContent = s.title;
    title.addEventListener("click", () => loadSession(s.id));

    const del = document.createElement("button");
    del.type = "button";
    del.className = "session-del";
    del.title = "O'chirish";
    del.textContent = "✕";
    del.addEventListener("click", async (e) => {
      e.stopPropagation();
      await fetchJson(`/api/sessions/${encodeURIComponent(s.id)}`, { method: "DELETE" });
      if (state.sessionId === s.id) {
        startNewChat();
      } else {
        await refreshSessions();
      }
    });

    btn.append(title, del);
    el.sessionList.appendChild(btn);
  }
}

async function loadSession(sessionId) {
  const data = await fetchJson(`/api/sessions/${encodeURIComponent(sessionId)}`);
  state.sessionId = data.id;
  el.chatTitle.textContent = data.title || "Suhbat";
  el.messages.innerHTML = "";

  if (!data.history || !data.history.length) {
    el.welcomeScreen.classList.remove("hidden");
  } else {
    el.welcomeScreen.classList.add("hidden");
    for (const item of data.history) {
      if (item.role === "user") {
        appendUserMessage(item.text);
      } else {
        createAssistantMessageSlot(item);
      }
    }
  }
  el.sidebar.classList.remove("open");
  await refreshSessions();
}

function startNewChat() {
  state.sessionId = null;
  el.chatTitle.textContent = "Yangi suhbat";
  el.messages.innerHTML = "";
  el.welcomeScreen.classList.remove("hidden");
  el.sidebar.classList.remove("open");
  refreshSessions().catch(() => {});
}

async function sendMessage(prompt) {
  const clean = prompt.trim();
  if (!clean || state.isBusy) return;

  state.isBusy = true;
  el.sendBtn.disabled = true;
  el.promptInput.value = "";
  el.promptInput.style.height = "auto";

  appendUserMessage(clean);
  const slot = createAssistantMessageSlot();

  const thinkingDiv = document.createElement("div");
  thinkingDiv.className = "thinking-line";
  thinkingDiv.innerHTML = '<span class="spinner"></span><span>Agent o\'ylamoqda...</span>';
  slot.contentBox.appendChild(thinkingDiv);

  const activeToolCards = new Map();

  try {
    const res = await fetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: clean,
        session_id: state.sessionId,
      }),
    });

    if (res.status === 401) {
      showLoginScreen(false);
      throw new Error("Sessiya tugadi, qaytadan tizimga kiring.");
    }
    if (!res.ok || !res.body) {
      throw new Error(`Server xatosi: ${res.status}`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      let boundary = buffer.indexOf("\n\n");
      while (boundary !== -1) {
        const rawBlock = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        boundary = buffer.indexOf("\n\n");

        let eventType = "message";
        let dataLine = "";
        for (const line of rawBlock.split("\n")) {
          if (line.startsWith("event:")) {
            eventType = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            dataLine += line.slice(5).trim();
          }
        }
        if (!dataLine) continue;
        const payload = JSON.parse(dataLine);

        if (eventType === "session") {
          state.sessionId = payload.session_id;
          el.chatTitle.textContent = payload.title || "Suhbat";
        } else if (eventType === "thinking") {
          thinkingDiv.innerHTML = `<span class="spinner"></span><span>Qadam ${payload.step}: fikrlamoqda...</span>`;
        } else if (eventType === "tool_start") {
          const card = createToolCard(payload);
          activeToolCards.set(payload.call_id, card);
          slot.traceList.appendChild(card.element);
          scrollToBottom();
        } else if (eventType === "tool_result") {
          const card = activeToolCards.get(payload.call_id);
          const ok = payload.output?.ok !== false;
          if (card) {
            card.setStatus(ok ? "ok" : "err", payload.output, payload.duration_ms);
          }
          scrollToBottom();
        } else if (eventType === "done") {
          thinkingDiv.remove();
          const rendered = renderMarkdownSafe(payload.reply || "");
          if (rendered) slot.contentBox.appendChild(rendered);
          scrollToBottom();
        } else if (eventType === "error") {
          thinkingDiv.remove();
          slot.bubble.classList.add("error-bubble");
          slot.contentBox.textContent = payload.error || "Noma'lum xatolik yuz berdi.";
          if (payload.code === "config_error") {
            el.setupBanner.classList.remove("hidden");
          }
        }
      }
    }
  } catch (err) {
    thinkingDiv.remove();
    slot.bubble.classList.add("error-bubble");
    slot.contentBox.textContent = `Xatolik: ${err.message}`;
  } finally {
    state.isBusy = false;
    el.sendBtn.disabled = false;
    await Promise.all([refreshSessions(), refreshSandbox()]).catch(() => {});
  }
}

function toggleProviderFields() {
  const isGemini = el.providerSelect.value === "gemini";
  el.geminiFields.classList.toggle("hidden", !isGemini);
  el.openaiFields.classList.toggle("hidden", isGemini);
}

function openSettingsModal() {
  if (state.config?.public_chat_mode && !state.config?.auth_enabled) return;
  const cfg = state.config || {};
  el.providerSelect.value = cfg.provider || "gemini";
  el.modelInput.value = cfg.model || "gemini-3.5-flash-lite";
  el.openaiBaseUrlInput.value = cfg.openai_base_url || "https://api.openai.com/v1";
  el.geminiKeyInput.value = "";
  el.openaiKeyInput.value = "";
  el.geminiKeyInput.placeholder = cfg.has_gemini_key
    ? "Saqlangan (o'zgartirish uchun yangisini yozing)"
    : "AIza...";
  el.openaiKeyInput.placeholder = cfg.has_openai_key
    ? "Saqlangan (o'zgartirish uchun yangisini yozing)"
    : "sk-...";

  el.modelChips.innerHTML = "";
  for (const modelName of cfg.suggested_gemini_models || []) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip";
    chip.textContent = modelName;
    chip.addEventListener("click", () => {
      el.providerSelect.value = "gemini";
      el.modelInput.value = modelName;
      toggleProviderFields();
    });
    el.modelChips.appendChild(chip);
  }

  el.settingsError.classList.add("hidden");
  toggleProviderFields();
  el.settingsModal.classList.remove("hidden");
}

function closeSettingsModal() {
  el.settingsModal.classList.add("hidden");
}

el.providerSelect.addEventListener("change", toggleProviderFields);
el.openSettingsBtn.addEventListener("click", openSettingsModal);
el.bannerSettingsBtn.addEventListener("click", openSettingsModal);
el.modelPill.addEventListener("click", openSettingsModal);
el.closeSettingsBtn.addEventListener("click", closeSettingsModal);
el.cancelSettingsBtn.addEventListener("click", closeSettingsModal);

el.presetOpenAIBtn.addEventListener("click", () => {
  el.openaiBaseUrlInput.value = "https://api.openai.com/v1";
  el.modelInput.value = "gpt-4o-mini";
});

el.presetOllamaBtn.addEventListener("click", () => {
  el.openaiBaseUrlInput.value = "http://localhost:11434/v1";
  el.modelInput.value = "llama3.1";
});

el.settingsForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  el.settingsError.classList.add("hidden");

  const payload = {
    provider: el.providerSelect.value,
    model: el.modelInput.value.trim(),
    openai_base_url: el.openaiBaseUrlInput.value.trim(),
  };
  if (el.geminiKeyInput.value.trim()) {
    payload.gemini_api_key = el.geminiKeyInput.value.trim();
  }
  if (el.openaiKeyInput.value.trim()) {
    payload.openai_api_key = el.openaiKeyInput.value.trim();
  }

  try {
    await fetchJson("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    await refreshConfig();
    closeSettingsModal();
  } catch (err) {
    el.settingsError.textContent = err.message;
    el.settingsError.classList.remove("hidden");
  }
});

el.newChatBtn.addEventListener("click", startNewChat);
el.refreshSandboxBtn.addEventListener("click", () => refreshSandbox().catch(() => {}));
el.mobileMenuBtn.addEventListener("click", () => el.sidebar.classList.toggle("open"));

document.querySelectorAll(".starter-card").forEach((card) => {
  card.addEventListener("click", () => {
    const prompt = card.getAttribute("data-prompt");
    if (prompt) sendMessage(prompt);
  });
});

el.promptInput.addEventListener("input", () => {
  el.promptInput.style.height = "auto";
  el.promptInput.style.height = Math.min(el.promptInput.scrollHeight, 180) + "px";
});

el.promptInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    el.chatForm.requestSubmit();
  }
});

el.chatForm.addEventListener("submit", (e) => {
  e.preventDefault();
  sendMessage(el.promptInput.value);
});

function showLoginScreen(publicAuthMissing = false) {
  el.appShell.classList.add("hidden");
  el.loginOverlay.classList.remove("hidden");
  el.loginPublicWarning.classList.toggle("hidden", !publicAuthMissing);
  el.loginForm.classList.toggle("hidden", publicAuthMissing);
  el.loginError.classList.add("hidden");
  if (!publicAuthMissing) {
    el.loginPassword.value = "";
    el.loginPassword.focus();
  }
}

async function enterApp() {
  el.loginOverlay.classList.add("hidden");
  el.appShell.classList.remove("hidden");
  el.logoutBtn.classList.toggle("hidden", !state.authEnabled);
  await Promise.all([refreshConfig(), refreshTools(), refreshSandbox(), refreshSessions()]);
}

el.loginForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  el.loginError.classList.add("hidden");
  el.loginSubmitBtn.disabled = true;

  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: el.loginUsername.value.trim(),
        password: el.loginPassword.value,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || "Kirishda xatolik yuz berdi.");
    }
    state.authEnabled = true;
    await enterApp();
  } catch (err) {
    el.loginError.textContent = err.message;
    el.loginError.classList.remove("hidden");
  } finally {
    el.loginSubmitBtn.disabled = false;
  }
});

el.logoutBtn.addEventListener("click", async () => {
  await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
  state.sessionId = null;
  el.messages.innerHTML = "";
  showLoginScreen(false);
});

async function init() {
  const authInfo = await fetchJson("/api/auth/me");
  state.authEnabled = Boolean(authInfo.auth_enabled);
  if (authInfo.public_auth_missing) {
    showLoginScreen(true);
    return;
  }
  if (authInfo.auth_enabled && !authInfo.authenticated) {
    showLoginScreen(false);
    return;
  }
  await enterApp();
}

init().catch((err) => {
  el.appShell.classList.remove("hidden");
  el.statusText.textContent = "Server bilan aloqa yo'q";
  console.error(err);
});
