const THEMES = [
  { id: "nebula", name: "Midnight Nebula", swatch: "linear-gradient(135deg, #3b82f6, #6366f1)" },
  { id: "emerald", name: "Emerald Cyber", swatch: "linear-gradient(135deg, #059669, #14b8a6)" },
  { id: "royal", name: "Royal Gold", swatch: "linear-gradient(135deg, #b45309, #f59e0b)" },
  { id: "crimson", name: "Crimson Rose", swatch: "linear-gradient(135deg, #e11d48, #a855f7)" },
  { id: "arctic", name: "Arctic Light", swatch: "linear-gradient(135deg, #f8fafc, #2563eb)" },
  { id: "paper", name: "Warm Paper", swatch: "linear-gradient(135deg, #f6f1e7, #0f766e)" },
];

const DEFAULT_PREFS = {
  theme: "nebula",
  fontSize: "md",
  chatWidth: "md",
  enterToSend: true,
  sound: false,
  tone: "balanced",
  language: "auto",
};

function loadPrefs() {
  try {
    const raw = localStorage.getItem("ai_agent_prefs");
    if (!raw) return { ...DEFAULT_PREFS };
    return { ...DEFAULT_PREFS, ...JSON.parse(raw) };
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

function savePrefs(prefs) {
  try {
    localStorage.setItem("ai_agent_prefs", JSON.stringify(prefs));
  } catch {
    // Ignore storage restrictions
  }
}

const state = {
  sessionId: null,
  config: null,
  isBusy: false,
  authEnabled: false,
  prefs: loadPrefs(),
  transcript: [],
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
  sidebar: document.getElementById("sidebar"),
  sidebarBackdrop: document.getElementById("sidebarBackdrop"),
  mobileMenuBtn: document.getElementById("mobileMenuBtn"),
  stylePopoverBtn: document.getElementById("stylePopoverBtn"),
  stylePopover: document.getElementById("stylePopover"),
  quickThemeGrid: document.getElementById("quickThemeGrid"),
  modalThemeGrid: document.getElementById("modalThemeGrid"),
  exportChatBtn: document.getElementById("exportChatBtn"),
  statusDot: document.getElementById("statusDot"),
  statusText: document.getElementById("statusText"),
  ownerFootnote: document.getElementById("ownerFootnote"),
  welcomeOwnerLine: document.getElementById("welcomeOwnerLine"),
  newChatBtn: document.getElementById("newChatBtn"),
  sessionList: document.getElementById("sessionList"),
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
  systemTabBtn: document.getElementById("systemTabBtn"),
  tabAppearance: document.getElementById("tabAppearance"),
  tabChat: document.getElementById("tabChat"),
  settingsForm: document.getElementById("settingsForm"),
  fontSizeSelect: document.getElementById("fontSizeSelect"),
  chatWidthSelect: document.getElementById("chatWidthSelect"),
  enterToSendToggle: document.getElementById("enterToSendToggle"),
  soundToggle: document.getElementById("soundToggle"),
  toneSelect: document.getElementById("toneSelect"),
  languageSelect: document.getElementById("languageSelect"),
  modalExportBtn: document.getElementById("modalExportBtn"),
  modalClearBtn: document.getElementById("modalClearBtn"),
  agentOwnerInput: document.getElementById("agentOwnerInput"),
  providerSelect: document.getElementById("providerSelect"),
  modelInput: document.getElementById("modelInput"),
  modelChips: document.getElementById("modelChips"),
  temperatureInput: document.getElementById("temperatureInput"),
  temperatureValue: document.getElementById("temperatureValue"),
  geminiFields: document.getElementById("geminiFields"),
  openaiFields: document.getElementById("openaiFields"),
  geminiKeyInput: document.getElementById("geminiKeyInput"),
  openaiBaseUrlInput: document.getElementById("openaiBaseUrlInput"),
  openaiKeyInput: document.getElementById("openaiKeyInput"),
  presetOpenAIBtn: document.getElementById("presetOpenAIBtn"),
  presetOllamaBtn: document.getElementById("presetOllamaBtn"),
  customInstructionsInput: document.getElementById("customInstructionsInput"),
  settingsError: document.getElementById("settingsError"),
};

function applyPrefs() {
  const validTheme = THEMES.some((t) => t.id === state.prefs.theme) ? state.prefs.theme : "nebula";
  document.body.setAttribute("data-theme", validTheme);
  document.body.setAttribute("data-size", state.prefs.fontSize || "md");
  document.body.setAttribute("data-width", state.prefs.chatWidth || "md");

  document.querySelectorAll(".theme-card").forEach((card) => {
    card.classList.toggle("active", card.getAttribute("data-theme-id") === validTheme);
  });

  el.fontSizeSelect.value = state.prefs.fontSize || "md";
  el.chatWidthSelect.value = state.prefs.chatWidth || "md";
  el.enterToSendToggle.checked = state.prefs.enterToSend !== false;
  el.soundToggle.checked = Boolean(state.prefs.sound);
  el.toneSelect.value = state.prefs.tone || "balanced";
  el.languageSelect.value = state.prefs.language || "auto";
}

function buildThemePickers() {
  [el.quickThemeGrid, el.modalThemeGrid].forEach((container) => {
    container.innerHTML = "";
    for (const theme of THEMES) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "theme-card";
      btn.setAttribute("data-theme-id", theme.id);

      const swatch = document.createElement("span");
      swatch.className = "theme-swatch";
      swatch.style.background = theme.swatch;

      const label = document.createElement("span");
      label.textContent = theme.name;

      btn.append(swatch, label);
      btn.addEventListener("click", () => {
        state.prefs.theme = theme.id;
        savePrefs(state.prefs);
        applyPrefs();
      });
      container.appendChild(btn);
    }
  });
}

function playDoneChime() {
  if (!state.prefs.sound) return;
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(587.33, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(880, ctx.currentTime + 0.12);
    gain.gain.setValueAtTime(0.05, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.22);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.24);
  } catch {
    // Ignore audio errors
  }
}

buildThemePickers();
applyPrefs();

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
      badge.textContent = `${durationMs ?? 0} ms`;
      outPre.textContent = JSON.stringify(output, null, 2);
    } else {
      badge.textContent = "Xato";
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

function attachMessageCopyButton(bubble, rawText) {
  if (!rawText) return;
  const actions = document.createElement("div");
  actions.className = "msg-actions";
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "msg-copy-btn";
  btn.textContent = "Nusxalash";
  btn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(rawText);
      btn.textContent = "Nusxalandi ✓";
      setTimeout(() => (btn.textContent = "Nusxalash"), 1400);
    } catch {
      btn.textContent = "Xato";
    }
  });
  actions.appendChild(btn);
  bubble.appendChild(actions);
}

function scrollToBottom() {
  el.chatScroll.scrollTop = el.chatScroll.scrollHeight;
}

function closeMobileMenu() {
  el.sidebar.classList.remove("open");
  el.sidebarBackdrop.classList.add("hidden");
}

function updateExportVisibility() {
  el.exportChatBtn.classList.toggle("hidden", state.transcript.length === 0);
}

function appendUserMessage(text, record = true) {
  el.welcomeScreen.classList.add("hidden");
  if (record) {
    state.transcript.push({ role: "user", text });
    updateExportVisibility();
  }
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
    attachMessageCopyButton(bubble, existingItem.text || "");
  }

  scrollToBottom();
  return { row, bubble, traceList, contentBox };
}

function exportTranscriptMarkdown() {
  if (!state.transcript.length) return;
  const owner = state.config?.agent_owner || "Abduhakimov Zohidjon";
  const lines = [`# ${el.chatTitle.textContent || "Suhbat"} (${owner} AI Agenti)\n`];
  for (const item of state.transcript) {
    const label = item.role === "user" ? "## Siz" : "## AI Agent";
    lines.push(`${label}\n\n${item.text}\n`);
  }
  const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "ai-agent-suhbat.md";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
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

  const owner = cfg.agent_owner || "Abduhakimov Zohidjon";
  document.title = `${owner} — AI Agent`;
  el.ownerFootnote.textContent = `${owner} AI Agenti`;
  el.welcomeOwnerLine.textContent = `${owner} AI Agenti`;

  const isLocalOpenAI =
    cfg.provider === "openai_compatible" &&
    (cfg.openai_base_url.includes("localhost") || cfg.openai_base_url.includes("127.0.0.1"));
  const ready =
    cfg.provider === "gemini" ? cfg.has_gemini_key : cfg.has_openai_key || isLocalOpenAI;

  const isPublicGuest = Boolean(cfg.public_chat_mode && !cfg.auth_enabled);
  el.statusDot.className = "dot " + (ready ? "ok" : "warn");
  el.statusText.textContent = ready ? "Tayyor" : "Sozlash kerak";
  el.setupBanner.classList.toggle("hidden", ready || isPublicGuest);
  el.sessionsSection.classList.toggle("hidden", isPublicGuest);
  el.modelPill.classList.toggle("hidden", isPublicGuest);
  el.systemTabBtn.classList.toggle("hidden", isPublicGuest);
  el.modelLabel.textContent = cfg.model;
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
  state.transcript = [];
  el.chatTitle.textContent = data.title || "Suhbat";
  el.messages.innerHTML = "";

  if (!data.history || !data.history.length) {
    el.welcomeScreen.classList.remove("hidden");
  } else {
    el.welcomeScreen.classList.add("hidden");
    for (const item of data.history) {
      state.transcript.push({ role: item.role, text: item.text || "" });
      if (item.role === "user") {
        appendUserMessage(item.text, false);
      } else {
        createAssistantMessageSlot(item);
      }
    }
  }
  updateExportVisibility();
  closeMobileMenu();
  await refreshSessions();
}

function startNewChat() {
  state.sessionId = null;
  state.transcript = [];
  el.chatTitle.textContent = "Yangi suhbat";
  el.messages.innerHTML = "";
  el.welcomeScreen.classList.remove("hidden");
  updateExportVisibility();
  closeMobileMenu();
  refreshSessions().catch(() => {});
}

async function sendMessage(prompt) {
  const clean = prompt.trim();
  if (!clean || state.isBusy) return;

  state.isBusy = true;
  el.sendBtn.disabled = true;
  el.promptInput.value = "";
  el.promptInput.style.height = "auto";

  appendUserMessage(clean, true);
  const slot = createAssistantMessageSlot();

  const thinkingDiv = document.createElement("div");
  thinkingDiv.className = "thinking-line";
  thinkingDiv.innerHTML = '<span class="spinner"></span><span>Javob tayyorlanmoqda...</span>';
  slot.contentBox.appendChild(thinkingDiv);

  const activeToolCards = new Map();

  try {
    const res = await fetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: clean,
        session_id: state.sessionId,
        preferences: {
          tone: state.prefs.tone,
          language: state.prefs.language,
        },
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
          const replyText = payload.reply || "";
          state.transcript.push({ role: "assistant", text: replyText });
          updateExportVisibility();
          const rendered = renderMarkdownSafe(replyText);
          if (rendered) slot.contentBox.appendChild(rendered);
          attachMessageCopyButton(slot.bubble, replyText);
          playDoneChime();
          scrollToBottom();
        } else if (eventType === "error") {
          thinkingDiv.remove();
          slot.bubble.classList.add("error-bubble");
          slot.contentBox.textContent = payload.error || "Xatolik yuz berdi.";
          if (payload.code === "config_error" && !(state.config?.public_chat_mode)) {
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
    refreshSessions().catch(() => {});
  }
}

function toggleProviderFields() {
  const isGemini = el.providerSelect.value === "gemini";
  el.geminiFields.classList.toggle("hidden", !isGemini);
  el.openaiFields.classList.toggle("hidden", isGemini);
}

function switchSettingsTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-tab") === tabName);
  });
  el.tabAppearance.classList.toggle("hidden", tabName !== "appearance");
  el.tabChat.classList.toggle("hidden", tabName !== "chat");
  el.settingsForm.classList.toggle("hidden", tabName !== "system");
}

function openSettingsModal(initialTab = "appearance") {
  const cfg = state.config || {};
  const isPublicGuest = Boolean(cfg.public_chat_mode && !cfg.auth_enabled);
  const safeTab = isPublicGuest && initialTab === "system" ? "appearance" : initialTab;

  el.agentOwnerInput.value = cfg.agent_owner || "Abduhakimov Zohidjon";
  el.providerSelect.value = cfg.provider || "gemini";
  el.modelInput.value = cfg.model || "gemini-3.5-flash-lite";
  const temp = cfg.temperature ?? 0.7;
  el.temperatureInput.value = String(temp);
  el.temperatureValue.textContent = String(temp);
  el.customInstructionsInput.value = cfg.custom_instructions || "";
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
  switchSettingsTab(safeTab);
  applyPrefs();
  el.settingsModal.classList.remove("hidden");
}

function closeSettingsModal() {
  el.settingsModal.classList.add("hidden");
}

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchSettingsTab(btn.getAttribute("data-tab")));
});

el.stylePopoverBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  el.stylePopover.classList.toggle("hidden");
});

document.addEventListener("click", (e) => {
  if (!el.stylePopover.classList.contains("hidden") && !el.stylePopover.contains(e.target)) {
    el.stylePopover.classList.add("hidden");
  }
});

el.fontSizeSelect.addEventListener("change", () => {
  state.prefs.fontSize = el.fontSizeSelect.value;
  savePrefs(state.prefs);
  applyPrefs();
});

el.chatWidthSelect.addEventListener("change", () => {
  state.prefs.chatWidth = el.chatWidthSelect.value;
  savePrefs(state.prefs);
  applyPrefs();
});

el.enterToSendToggle.addEventListener("change", () => {
  state.prefs.enterToSend = el.enterToSendToggle.checked;
  savePrefs(state.prefs);
});

el.soundToggle.addEventListener("change", () => {
  state.prefs.sound = el.soundToggle.checked;
  savePrefs(state.prefs);
  if (state.prefs.sound) playDoneChime();
});

el.toneSelect.addEventListener("change", () => {
  state.prefs.tone = el.toneSelect.value;
  savePrefs(state.prefs);
});

el.languageSelect.addEventListener("change", () => {
  state.prefs.language = el.languageSelect.value;
  savePrefs(state.prefs);
});

el.temperatureInput.addEventListener("input", () => {
  el.temperatureValue.textContent = el.temperatureInput.value;
});

el.exportChatBtn.addEventListener("click", exportTranscriptMarkdown);
el.modalExportBtn.addEventListener("click", exportTranscriptMarkdown);
el.modalClearBtn.addEventListener("click", () => {
  startNewChat();
  closeSettingsModal();
});

el.providerSelect.addEventListener("change", toggleProviderFields);
el.openSettingsBtn.addEventListener("click", () => openSettingsModal("appearance"));
el.bannerSettingsBtn.addEventListener("click", () => openSettingsModal("system"));
el.modelPill.addEventListener("click", () => openSettingsModal("system"));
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
    agent_owner: el.agentOwnerInput.value.trim(),
    provider: el.providerSelect.value,
    model: el.modelInput.value.trim(),
    temperature: parseFloat(el.temperatureInput.value),
    custom_instructions: el.customInstructionsInput.value.trim(),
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
el.mobileMenuBtn.addEventListener("click", () => {
  el.sidebar.classList.toggle("open");
  el.sidebarBackdrop.classList.toggle("hidden", !el.sidebar.classList.contains("open"));
});
el.sidebarBackdrop.addEventListener("click", closeMobileMenu);

el.promptInput.addEventListener("input", () => {
  el.promptInput.style.height = "auto";
  el.promptInput.style.height = Math.min(el.promptInput.scrollHeight, 180) + "px";
});

el.promptInput.addEventListener("keydown", (e) => {
  const enterSends = state.prefs.enterToSend !== false;
  if (enterSends && e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    el.chatForm.requestSubmit();
  } else if (!enterSends && e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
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
  await Promise.all([refreshConfig(), refreshSessions()]);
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
  state.transcript = [];
  el.messages.innerHTML = "";
  updateExportVisibility();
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
