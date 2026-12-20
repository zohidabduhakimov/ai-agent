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
  uzVoice: "madina",
};

const UZBEK_VOICES_DEFAULT = [
  { id: "madina", label: "Madina", tag: "Ayol • Mayin", pitch: 1.12, rate: 0.98 },
  { id: "zilola", label: "Zilola", tag: "Ayol • Yorqin", pitch: 1.04, rate: 1.02 },
  { id: "laylo", label: "Laylo", tag: "Ayol • Sokin", pitch: 1.16, rate: 0.94 },
  { id: "sardor", label: "Sardor", tag: "Erkak • Aniq", pitch: 0.86, rate: 0.98 },
  { id: "jasur", label: "Jasur", tag: "Erkak • Jonli", pitch: 0.95, rate: 1.04 },
  { id: "bobur", label: "Bobur", tag: "Erkak • Vazmin", pitch: 0.78, rate: 0.93 },
];

const MAX_ATTACHMENTS = 3;
const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
const MAX_RAW_IMAGE_BYTES = 20 * 1024 * 1024;
const IMAGE_COMPRESS_TRIGGER_BYTES = 650 * 1024;
const IMAGE_MAX_DIMENSION = 1920;
const ALLOWED_IMAGE_MIMES = new Set(["image/png", "image/jpeg", "image/webp", "image/gif"]);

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
    // Ignore restricted storage
  }
}

const state = {
  sessionId: null,
  config: null,
  isBusy: false,
  authEnabled: false,
  prefs: loadPrefs(),
  transcript: [],
  sessionsCache: [],
  pendingAttachments: [],
  abortController: null,
  recognition: null,
  isRecording: false,
  totalTokens: 0,
  editTruncateTo: null,
  activeMode: "default",
  canvas: { open: false, language: "html", content: "", view: "code" },
  ttsAudio: null,
  ttsAbort: null,
  ttsCache: new Map(),
};

const MODE_LABELS = {
  search: "🔍 Internetdan qidirish",
  image: "🖼 Rasm yaratish",
  canvas: "📄 Canvas",
  deep: "⚡ Chuqur tahlil",
  code: "🧮 Hisob-kitob va Kod",
};

const MODE_PLACEHOLDERS = {
  default: "Xabar yozing...",
  search: "Internetdan nimani qidiray?",
  image: "Qanday rasm yaratay? (Masalan: tog' manzarasi, sport mashinasi, mushukcha...)",
  canvas: "Canvas uchun sayt, kod yoki hujjat tavsifini yozing...",
  deep: "Chuqur tahlil qilinadigan savolni yozing...",
  code: "Hisob-kitob yoki dasturlash masalasini yozing...",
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
  sessionSearchInput: document.getElementById("sessionSearchInput"),
  sidebar: document.getElementById("sidebar"),
  sidebarBackdrop: document.getElementById("sidebarBackdrop"),
  mobileMenuBtn: document.getElementById("mobileMenuBtn"),
  cmdPaletteBtn: document.getElementById("cmdPaletteBtn"),
  commandPalette: document.getElementById("commandPalette"),
  paletteSearchInput: document.getElementById("paletteSearchInput"),
  paletteList: document.getElementById("paletteList"),
  stylePopoverBtn: document.getElementById("stylePopoverBtn"),
  stylePopover: document.getElementById("stylePopover"),
  quickThemeGrid: document.getElementById("quickThemeGrid"),
  modalThemeGrid: document.getElementById("modalThemeGrid"),
  exportChatBtn: document.getElementById("exportChatBtn"),
  shareLinkBtn: document.getElementById("shareLinkBtn"),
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
  composerShell: document.getElementById("composerShell"),
  composerMetaBar: document.getElementById("composerMetaBar"),
  activeModePill: document.getElementById("activeModePill"),
  activeModeLabel: document.getElementById("activeModeLabel"),
  clearModeBtn: document.getElementById("clearModeBtn"),
  attachmentTray: document.getElementById("attachmentTray"),
  fileInput: document.getElementById("fileInput"),
  plusMenuBtn: document.getElementById("plusMenuBtn"),
  plusMenu: document.getElementById("plusMenu"),
  moreToolsBtn: document.getElementById("moreToolsBtn"),
  moreToolsSubmenu: document.getElementById("moreToolsSubmenu"),
  micBtn: document.getElementById("micBtn"),
  chatForm: document.getElementById("chatForm"),
  promptInput: document.getElementById("promptInput"),
  sendBtn: document.getElementById("sendBtn"),
  stopBtn: document.getElementById("stopBtn"),
  canvasPanel: document.getElementById("canvasPanel"),
  canvasLangLabel: document.getElementById("canvasLangLabel"),
  canvasTabCode: document.getElementById("canvasTabCode"),
  canvasTabPreview: document.getElementById("canvasTabPreview"),
  canvasCopyBtn: document.getElementById("canvasCopyBtn"),
  canvasDownloadBtn: document.getElementById("canvasDownloadBtn"),
  canvasCloseBtn: document.getElementById("canvasCloseBtn"),
  canvasEditor: document.getElementById("canvasEditor"),
  canvasPreview: document.getElementById("canvasPreview"),
  canvasMarkdownPreview: document.getElementById("canvasMarkdownPreview"),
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
  uzVoiceSelect: document.getElementById("uzVoiceSelect"),
  statMessages: document.getElementById("statMessages"),
  statWords: document.getElementById("statWords"),
  statTokens: document.getElementById("statTokens"),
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
  if (el.uzVoiceSelect) {
    el.uzVoiceSelect.value = state.prefs.uzVoice || "madina";
  }
  document.querySelectorAll(".voice-chip[data-voice-id]").forEach((chip) => {
    chip.classList.toggle("active", chip.getAttribute("data-voice-id") === (state.prefs.uzVoice || "madina"));
  });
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

function formatInlineSafe(rawLine) {
  const parts = String(rawLine).split(/(`[^`]+`)/g);
  return parts
    .map((part) => {
      if (part.startsWith("`") && part.endsWith("`") && part.length >= 2) {
        return `<code>${escapeHtml(part.slice(1, -1))}</code>`;
      }
      let safe = escapeHtml(part);
      // Markdown links [text](https://...)
      safe = safe.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_m, label, url) => {
        return `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`;
      });
      // Bare URLs
      safe = safe.replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, (_m, prefix, url) => {
        return `${prefix}<a href="${url}" target="_blank" rel="noopener noreferrer">${url}</a>`;
      });
      safe = safe
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\*([^*]+)\*/g, "<em>$1</em>");
      return safe;
    })
    .join("");
}

function highlightCodeInto(preEl, codeText) {
  const tokenRegex =
    /(#[^\n]*|\/\/[^\n]*|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:def|class|return|import|from|as|if|elif|else|for|while|in|try|except|finally|with|async|await|yield|lambda|const|let|var|function|export|true|false|null|True|False|None|and|or|not)\b|\b\d+(?:\.\d+)?\b)/g;
  let lastIndex = 0;
  let match;
  while ((match = tokenRegex.exec(codeText)) !== null) {
    if (match.index > lastIndex) {
      preEl.appendChild(document.createTextNode(codeText.slice(lastIndex, match.index)));
    }
    const token = match[0];
    const span = document.createElement("span");
    if (token.startsWith("#") || token.startsWith("//") || token.startsWith("/*")) {
      span.className = "tok-com";
    } else if (token.startsWith('"') || token.startsWith("'")) {
      span.className = "tok-str";
    } else if (/^\d/.test(token)) {
      span.className = "tok-num";
    } else {
      span.className = "tok-kw";
    }
    span.textContent = token;
    preEl.appendChild(span);
    lastIndex = tokenRegex.lastIndex;
  }
  if (lastIndex < codeText.length) {
    preEl.appendChild(document.createTextNode(codeText.slice(lastIndex)));
  }
}

function parseTableBlock(lines) {
  if (lines.length < 2) return null;
  if (!lines.every((l) => l.trim().includes("|"))) return null;
  const splitRow = (line) =>
    line
      .trim()
      .replace(/^\|/, "")
      .replace(/\|$/, "")
      .split("|")
      .map((cell) => cell.trim());

  const headers = splitRow(lines[0]);
  const separator = splitRow(lines[1]);
  if (separator.length !== headers.length || !separator.every((c) => /^:?-{2,}:?$/.test(c))) {
    return null;
  }

  const wrap = document.createElement("div");
  wrap.className = "table-wrap";
  const table = document.createElement("table");

  const thead = document.createElement("thead");
  const headTr = document.createElement("tr");
  for (const h of headers) {
    const th = document.createElement("th");
    th.innerHTML = formatInlineSafe(h);
    headTr.appendChild(th);
  }
  thead.appendChild(headTr);
  table.appendChild(thead);

  const tbody = document.createElement("tbody");
  for (const rowLine of lines.slice(2)) {
    const cells = splitRow(rowLine);
    const tr = document.createElement("tr");
    for (let idx = 0; idx < headers.length; idx++) {
      const td = document.createElement("td");
      td.innerHTML = formatInlineSafe(cells[idx] ?? "");
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
  wrap.appendChild(table);
  return wrap;
}

function extractRenderableSvg(lang, codeText) {
  const cleanLang = String(lang || "").toLowerCase();
  if (!["svg", "xml", "", "html", "htm"].includes(cleanLang)) return "";
  const raw = String(codeText || "").trim();
  if (/<!doctype|<html/i.test(raw)) return "";
  if (/<svg[\s>]/i.test(raw)) {
    const start = raw.search(/<svg[\s>]/i);
    const body = raw.slice(start);
    return /<\/svg>/i.test(body) ? body : `${body}\n</svg>`;
  }
  return "";
}

function renderMarkdownSafe(rawText) {
  if (!rawText) return "";
  const container = document.createElement("div");
  container.className = "msg-text";

  const normalized = String(rawText).replace(/\r\n/g, "\n");
  const segments = normalized.split(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g);
  for (let i = 0; i < segments.length; i++) {
    if (i % 3 === 0) {
      const preparedChunk = segments[i]
        .replace(
          /!\[([^\]]*)\]\((\/api\/images\/img_[0-9a-f]{16,32}\.(?:png|jpe?g|webp))\)/gi,
          "\n\n![$1]($2)\n\n"
        )
        .trim();
      if (!preparedChunk) continue;
      const blocks = preparedChunk.split(/\n{2,}/);
      for (const block of blocks) {
        const lines = block.split("\n");
        const imgMatch =
          lines.length === 1
            ? lines[0].trim().match(/^!\[([^\]]*)\]\((\/api\/images\/img_[0-9a-f]{16,32}\.(?:png|jpe?g|webp))\)$/i)
            : null;
        if (imgMatch) {
          const isTransparent = /\.png$/i.test(imgMatch[2]) && /fon|shaffof|transparent/i.test(imgMatch[1]);
          container.appendChild(createGeneratedImageCard(imgMatch[2], imgMatch[1] || "Yaratilgan rasm", isTransparent));
          continue;
        }
        const tableEl = parseTableBlock(lines);
        if (tableEl) {
          container.appendChild(tableEl);
          continue;
        }
        if (lines.length === 1 && /^#{1,3}\s+/.test(lines[0])) {
          const level = lines[0].match(/^(#{1,3})\s+/)[1].length;
          const h = document.createElement(`h${level}`);
          h.innerHTML = formatInlineSafe(lines[0].replace(/^#{1,3}\s+/, ""));
          container.appendChild(h);
          continue;
        }
        if (lines.every((l) => /^\s*>\s?/.test(l))) {
          const bq = document.createElement("blockquote");
          bq.innerHTML = lines.map((l) => formatInlineSafe(l.replace(/^\s*>\s?/, ""))).join("<br>");
          container.appendChild(bq);
          continue;
        }
        const isUnordered = lines.every((l) => /^\s*[-*]\s+/.test(l));
        const isOrdered = lines.every((l) => /^\s*\d+\.\s+/.test(l));
        if (isUnordered) {
          const ul = document.createElement("ul");
          for (const line of lines) {
            const li = document.createElement("li");
            li.innerHTML = formatInlineSafe(line.replace(/^\s*[-*]\s+/, ""));
            ul.appendChild(li);
          }
          container.appendChild(ul);
        } else if (isOrdered) {
          const ol = document.createElement("ol");
          for (const line of lines) {
            const li = document.createElement("li");
            li.innerHTML = formatInlineSafe(line.replace(/^\s*\d+\.\s+/, ""));
            ol.appendChild(li);
          }
          container.appendChild(ol);
        } else {
          const p = document.createElement("p");
          p.innerHTML = lines.map((l) => formatInlineSafe(l)).join("<br>");
          container.appendChild(p);
        }
      }
    } else if (i % 3 === 1) {
      const lang = (segments[i] || "text").toLowerCase();
      const codeText = segments[i + 1] || "";
      i += 1;

      if (lang === "svg" || lang === "xml" || lang === "" || lang === "html") {
        const svgMarkup = extractRenderableSvg(lang, codeText);
        if (svgMarkup) {
          container.appendChild(createSvgVisualCard(svgMarkup));
          continue;
        }
      }

      const wrapper = document.createElement("div");
      wrapper.className = "code-block";

      const header = document.createElement("div");
      header.className = "code-header";
      const langSpan = document.createElement("span");
      langSpan.textContent = lang;

      const btnGroup = document.createElement("div");
      btnGroup.className = "svg-bar-actions";

      const canvasBtn = document.createElement("button");
      canvasBtn.type = "button";
      canvasBtn.className = "copy-btn";
      canvasBtn.textContent = "◧ Canvas";
      canvasBtn.addEventListener("click", () => openCanvasWith(lang, codeText, lang === "html"));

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

      btnGroup.append(canvasBtn, copyBtn);
      header.append(langSpan, btnGroup);
      const pre = document.createElement("pre");
      highlightCodeInto(pre, codeText);
      wrapper.append(header, pre);
      container.appendChild(wrapper);
    }
  }
  return container;
}

function createSvgVisualCard(svgText) {
  const card = document.createElement("div");
  card.className = "svg-render-card";

  const stage = document.createElement("div");
  stage.className = "svg-render-stage";
  const img = document.createElement("img");
  const svgDataUri = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svgText);
  img.src = svgDataUri;
  img.alt = "Yaratilgan vizual rasm";
  stage.appendChild(img);

  const bar = document.createElement("div");
  bar.className = "svg-render-bar";
  const label = document.createElement("span");
  label.textContent = "🖼 Yaratilgan rasm (SVG)";

  const actions = document.createElement("div");
  actions.className = "svg-bar-actions";

  const pngBtn = document.createElement("button");
  pngBtn.type = "button";
  pngBtn.className = "copy-btn";
  pngBtn.textContent = "⬇ PNG";
  pngBtn.addEventListener("click", () => {
    const loader = new Image();
    loader.onload = () => {
      const c = document.createElement("canvas");
      c.width = loader.naturalWidth || 800;
      c.height = loader.naturalHeight || 500;
      const ctx = c.getContext("2d");
      ctx.drawImage(loader, 0, 0, c.width, c.height);
      const a = document.createElement("a");
      a.href = c.toDataURL("image/png");
      a.download = "ai-agent-rasm.png";
      a.click();
    };
    loader.src = svgDataUri;
  });

  const svgBtn = document.createElement("button");
  svgBtn.type = "button";
  svgBtn.className = "copy-btn";
  svgBtn.textContent = "⬇ SVG";
  svgBtn.addEventListener("click", () => downloadTextFile("ai-agent-rasm.svg", svgText, "image/svg+xml"));

  const canvasBtn = document.createElement("button");
  canvasBtn.type = "button";
  canvasBtn.className = "copy-btn";
  canvasBtn.textContent = "◧ Canvas";
  canvasBtn.addEventListener("click", () => openCanvasWith("svg", svgText, true));

  actions.append(pngBtn, svgBtn, canvasBtn);
  bar.append(label, actions);
  card.append(stage, bar);
  return card;
}

function isSafeGeneratedImageUrl(url) {
  const clean = String(url || "").trim();
  return (
    /^\/api\/images\/img_[0-9a-f]{16,32}\.(?:png|jpe?g|webp)$/i.test(clean) ||
    clean.startsWith("blob:http://") ||
    clean.startsWith("blob:https://")
  );
}

function createGeneratedImageCard(imageUrl, altText = "Yaratilgan rasm", isTransparent = false, opts = {}) {
  const safeUrl = isSafeGeneratedImageUrl(imageUrl) ? String(imageUrl).trim() : "";
  const card = document.createElement("div");
  card.className = "svg-render-card generated-image-card";
  if (!safeUrl) return card;

  const stage = document.createElement("div");
  stage.className = "svg-render-stage" + (isTransparent ? " transparent-bg" : "");
  const img = document.createElement("img");
  img.src = safeUrl;
  img.alt = altText || "Yaratilgan rasm";
  img.loading = "lazy";
  if (safeUrl.startsWith("/api/images/")) {
    img.addEventListener("error", () => {
      if (img.dataset.handledError) return;
      img.dataset.handledError = "1";
      const wrap = document.createElement("div");
      wrap.className = "thinking-line";
      const span = document.createElement("span");
      span.textContent = "Rasm server qayta ishga tushgani sababli eskirgan.";
      wrap.appendChild(span);
      const regenPrompt = String(opts.prompt || "").trim() || (altText && !/^rasm$/i.test(altText.trim()) ? altText.trim() : "");
      if (regenPrompt && !isTransparent) {
        const regenBtn = document.createElement("button");
        regenBtn.type = "button";
        regenBtn.className = "copy-btn";
        regenBtn.textContent = "🔄 Qayta yaratish";
        regenBtn.addEventListener("click", () => {
          const parent = card.parentElement;
          card.remove();
          if (parent) runClientImageGenerate({ prompt: regenPrompt, width: 1024, height: 640 }, parent);
        });
        wrap.appendChild(regenBtn);
      }
      stage.replaceChildren(wrap);
    });
  }
  stage.appendChild(img);

  const bar = document.createElement("div");
  bar.className = "svg-render-bar";
  const label = document.createElement("span");
  label.textContent = isTransparent ? "✂ Orqa fonsiz rasm (PNG)" : "🖼 Yaratilgan rasm";

  const actions = document.createElement("div");
  actions.className = "svg-bar-actions";

  const fileName = safeUrl.startsWith("blob:")
    ? "ai-agent-fonsiz.png"
    : safeUrl.split("/").pop() || "ai-agent-rasm.jpg";
  const dlLink = document.createElement("a");
  dlLink.className = "copy-btn";
  dlLink.href = safeUrl;
  dlLink.download = fileName;
  dlLink.textContent = "⬇ Yuklab olish";

  const openLink = document.createElement("a");
  openLink.className = "copy-btn";
  openLink.href = safeUrl;
  openLink.target = "_blank";
  openLink.rel = "noopener noreferrer";
  openLink.textContent = "↗ Ochish";

  actions.append(dlLink, openLink);
  bar.append(label, actions);
  card.append(stage, bar);
  return card;
}

async function removeUniformBgCanvas(dataUrl) {
  const img = new Image();
  img.src = dataUrl;
  await new Promise((resolve, reject) => {
    img.onload = resolve;
    img.onerror = () => reject(new Error("Rasmni yuklab bo'lmadi"));
  });
  const w = img.naturalWidth || img.width;
  const h = img.naturalHeight || img.height;
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d");
  ctx.drawImage(img, 0, 0);
  const imgData = ctx.getImageData(0, 0, w, h);
  const d = imgData.data;

  // Sample 4 corners to detect edge background color
  const corners = [0, (w - 1) * 4, (h - 1) * w * 4, (w * h - 1) * 4];
  let rSum = 0, gSum = 0, bSum = 0;
  for (const idx of corners) {
    rSum += d[idx];
    gSum += d[idx + 1];
    bSum += d[idx + 2];
  }
  const bgR = rSum / 4, bgG = gSum / 4, bgB = bSum / 4;
  const visited = new Uint8Array(w * h);
  const queue = new Int32Array(w * h);
  let head = 0, tail = 0;

  const isBg = (pIdx) => {
    const o = pIdx * 4;
    if (d[o + 3] < 20) return true;
    const dr = d[o] - bgR, dg = d[o + 1] - bgG, db = d[o + 2] - bgB;
    return Math.sqrt(dr * dr + dg * dg + db * db) < 48;
  };

  for (let x = 0; x < w; x++) {
    for (const y of [0, h - 1]) {
      const p = y * w + x;
      if (!visited[p] && isBg(p)) {
        visited[p] = 1;
        queue[tail++] = p;
      }
    }
  }
  for (let y = 0; y < h; y++) {
    for (const x of [0, w - 1]) {
      const p = y * w + x;
      if (!visited[p] && isBg(p)) {
        visited[p] = 1;
        queue[tail++] = p;
      }
    }
  }

  while (head < tail) {
    const p = queue[head++];
    d[p * 4 + 3] = 0;
    const x = p % w;
    const y = (p - x) / w;
    const neighbors = [];
    if (x > 0) neighbors.push(p - 1);
    if (x + 1 < w) neighbors.push(p + 1);
    if (y > 0) neighbors.push(p - w);
    if (y + 1 < h) neighbors.push(p + w);
    for (const nb of neighbors) {
      if (!visited[nb] && isBg(nb)) {
        visited[nb] = 1;
        queue[tail++] = nb;
      }
    }
  }

  ctx.putImageData(imgData, 0, 0);
  return await new Promise((resolve) => c.toBlob(resolve, "image/png"));
}

async function runClientBackgroundRemoval(attachment, containerBox) {
  if (!attachment || !containerBox) return;
  const statusEl = document.createElement("div");
  statusEl.className = "thinking-line";
  statusEl.innerHTML = '<span class="spinner"></span><span>Orqa fon tozalanmoqda...</span>';
  containerBox.appendChild(statusEl);
  scrollToBottom();

  try {
    const dataUrl =
      attachment.previewUrl || `data:${attachment.mime_type || "image/png"};base64,${attachment.data}`;
    const srcRes = await fetch(dataUrl);
    const srcBlob = await srcRes.blob();
    let outBlob = null;

    try {
      const mod = await import("https://cdn.jsdelivr.net/npm/@imgly/background-removal@1.5.5/+esm");
      const removeBgFn = mod.removeBackground || mod.default;
      if (typeof removeBgFn === "function") {
        outBlob = await removeBgFn(srcBlob);
      }
    } catch {
      outBlob = null;
    }

    if (!outBlob) {
      outBlob = await removeUniformBgCanvas(dataUrl);
    }

    statusEl.remove();
    if (outBlob) {
      const blobUrl = URL.createObjectURL(outBlob);
      containerBox.appendChild(createGeneratedImageCard(blobUrl, "Orqa fonsiz rasm", true));
      scrollToBottom();
    }
  } catch (err) {
    statusEl.textContent = `Orqa fonni olib tashlashda xato: ${err.message}`;
  }
}

async function renderAdaptedCanvasBlob(img, targetW, targetH, mode) {
  const c = document.createElement("canvas");
  c.width = targetW;
  c.height = targetH;
  const ctx = c.getContext("2d");
  const iw = img.naturalWidth || img.width;
  const ih = img.naturalHeight || img.height;

  if (mode === "cover") {
    const scale = Math.max(targetW / iw, targetH / ih);
    const dw = iw * scale;
    const dh = ih * scale;
    ctx.drawImage(img, (targetW - dw) / 2, (targetH - dh) / 2, dw, dh);
  } else {
    const bgScale = Math.max(targetW / iw, targetH / ih) * 1.08;
    const bw = iw * bgScale;
    const bh = ih * bgScale;
    ctx.save();
    ctx.filter = "blur(36px) brightness(0.62) saturate(1.15)";
    ctx.drawImage(img, (targetW - bw) / 2, (targetH - bh) / 2, bw, bh);
    ctx.restore();

    const fgScale = Math.min((targetW * 0.92) / iw, (targetH * 0.92) / ih);
    const fw = iw * fgScale;
    const fh = ih * fgScale;
    const fx = (targetW - fw) / 2;
    const fy = (targetH - fh) / 2;

    ctx.save();
    ctx.shadowColor = "rgba(0, 0, 0, 0.55)";
    ctx.shadowBlur = 38;
    ctx.shadowOffsetY = 12;
    ctx.fillStyle = "#000";
    if (typeof ctx.roundRect === "function") {
      ctx.beginPath();
      ctx.roundRect(fx, fy, fw, fh, 18);
      ctx.fill();
      ctx.clip();
    }
    ctx.drawImage(img, fx, fy, fw, fh);
    ctx.restore();
  }

  return await new Promise((resolve) => c.toBlob(resolve, "image/png"));
}

async function runClientImageAdapt(attachment, act, containerBox) {
  if (!attachment || !containerBox) return;
  const targetW = Number(act.width || 1920);
  const targetH = Number(act.height || 1080);
  let activeMode = act.fit_mode === "cover" ? "cover" : "blur_backdrop";

  const statusEl = document.createElement("div");
  statusEl.className = "thinking-line";
  statusEl.innerHTML = `<span class="spinner"></span><span>Rasm ${targetW}×${targetH} o'lchamiga moslanmoqda...</span>`;
  containerBox.appendChild(statusEl);
  scrollToBottom();

  try {
    const dataUrl =
      attachment.previewUrl || `data:${attachment.mime_type || "image/png"};base64,${attachment.data}`;
    const img = new Image();
    img.src = dataUrl;
    await new Promise((resolve, reject) => {
      img.onload = resolve;
      img.onerror = () => reject(new Error("Rasmni o'qib bo'lmadi"));
    });

    const firstBlob = await renderAdaptedCanvasBlob(img, targetW, targetH, activeMode);
    statusEl.remove();
    if (!firstBlob) return;

    let currentUrl = URL.createObjectURL(firstBlob);
    const card = createGeneratedImageCard(currentUrl, `${targetW}×${targetH} rasm`, false);
    const imgEl = card.querySelector("img");
    const labelEl = card.querySelector(".svg-render-bar span");
    const dlLink = card.querySelector('a[download]');
    const openLink = card.querySelector('a[target="_blank"]');
    const actionsEl = card.querySelector(".svg-bar-actions");

    if (labelEl) labelEl.textContent = `🖥 ${targetW}×${targetH} (${act.label || "Ekran foni"})`;
    if (dlLink) dlLink.download = `ai-agent-${targetW}x${targetH}.png`;

    if (actionsEl) {
      const modeBtn = document.createElement("button");
      modeBtn.type = "button";
      modeBtn.className = "copy-btn";
      modeBtn.textContent = activeMode === "cover" ? "🖼 Xira fonli" : "⛶ To'liq to'ldirish";
      modeBtn.addEventListener("click", async () => {
        activeMode = activeMode === "cover" ? "blur_backdrop" : "cover";
        modeBtn.textContent = activeMode === "cover" ? "🖼 Xira fonli" : "⛶ To'liq to'ldirish";
        const newBlob = await renderAdaptedCanvasBlob(img, targetW, targetH, activeMode);
        if (!newBlob) return;
        const oldUrl = currentUrl;
        currentUrl = URL.createObjectURL(newBlob);
        if (imgEl) imgEl.src = currentUrl;
        if (dlLink) dlLink.href = currentUrl;
        if (openLink) openLink.href = currentUrl;
        URL.revokeObjectURL(oldUrl);
      });
      actionsEl.prepend(modeBtn);
    }

    containerBox.appendChild(card);
    scrollToBottom();
  } catch (err) {
    statusEl.textContent = `Rasmni moslashtirishda xato: ${err.message}`;
  }
}

const CLIENT_HF_IMAGE_SPACES = [
  {
    base: "https://black-forest-labs-flux-1-schnell.hf.space",
    endpoint: "/infer",
    buildArgs: (prompt, w, h, seed) => [prompt, seed, true, w, h, 4],
  },
  {
    base: "https://evalstate-flux1-schnell.hf.space",
    endpoint: "/infer",
    buildArgs: (prompt, w, h, seed) => [prompt, seed, true, w, h, 4],
  },
  {
    base: "https://multimodalart-flux-1-merged.hf.space",
    endpoint: "/infer",
    buildArgs: (prompt, w, h, seed) => [prompt, seed, true, w, h, 3.5, 4],
  },
];

async function fetchPollinationsClientBlob(prompt, width, height) {
  const encoded = encodeURIComponent(prompt);
  const seed = Math.floor(Math.random() * 9_999_999) + 1;
  for (const model of ["flux", "turbo"]) {
    const ac = new AbortController();
    const timer = setTimeout(() => ac.abort(), 24000);
    try {
      const url = `https://image.pollinations.ai/prompt/${encoded}?model=${model}&width=${width}&height=${height}&nologo=true&seed=${seed}`;
      const res = await fetch(url, { signal: ac.signal });
      if (!res.ok) continue;
      const blob = await res.blob();
      if (blob.type.startsWith("image/") && blob.size > 1200) {
        return blob;
      }
    } catch {
      // Try next Pollinations model
    } finally {
      clearTimeout(timer);
    }
  }
  throw new Error("Pollinations javob bermadi");
}

async function fetchGradioSpaceClientBlob(prompt, width, height) {
  const seed = Math.floor(Math.random() * 9_999_999) + 1;
  for (const sp of CLIENT_HF_IMAGE_SPACES) {
    const ac = new AbortController();
    const timer = setTimeout(() => ac.abort(), 28000);
    try {
      const callRes = await fetch(`${sp.base}/gradio_api/call${sp.endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ data: sp.buildArgs(prompt, width, height, seed) }),
        signal: ac.signal,
      });
      if (!callRes.ok) continue;
      const callData = await callRes.json();
      if (!callData?.event_id) continue;

      const sseRes = await fetch(
        `${sp.base}/gradio_api/call${sp.endpoint}/${encodeURIComponent(callData.event_id)}`,
        { signal: ac.signal }
      );
      if (!sseRes.ok) continue;
      const sseText = await sseRes.text();
      let curEvent = "";
      let imgUrl = "";
      for (const line of sseText.split("\n")) {
        if (line.startsWith("event:")) {
          curEvent = line.slice(6).trim();
        } else if (line.startsWith("data:") && curEvent === "complete") {
          const parsed = JSON.parse(line.slice(5).trim());
          if (Array.isArray(parsed) && parsed[0]?.url && String(parsed[0].url).startsWith(sp.base + "/")) {
            imgUrl = String(parsed[0].url);
          }
          break;
        }
      }
      if (!imgUrl) continue;
      const imgRes = await fetch(imgUrl, { signal: ac.signal });
      if (!imgRes.ok) continue;
      const blob = await imgRes.blob();
      if (blob.type.startsWith("image/") && blob.size > 1200) {
        return blob;
      }
    } catch {
      // Try next Hugging Face Space
    } finally {
      clearTimeout(timer);
    }
  }
  throw new Error("HF Space serverlari band");
}

async function fetchClientGeneratedBlob(prompt, width, height) {
  try {
    return await fetchPollinationsClientBlob(prompt, width, height);
  } catch {
    return await fetchGradioSpaceClientBlob(prompt, width, height);
  }
}

async function runClientImageGenerate(act, containerBox) {
  const prompt = String(act?.prompt || "").trim();
  if (!prompt || !containerBox) return;
  const width = Math.max(256, Math.min(1280, Number(act?.width || 896)));
  const height = Math.max(256, Math.min(1280, Number(act?.height || 512)));

  const statusEl = document.createElement("div");
  statusEl.className = "thinking-line";
  statusEl.innerHTML = '<span class="spinner"></span><span>Rasm brauzer orqali yaratilmoqda...</span>';
  containerBox.appendChild(statusEl);
  scrollToBottom();

  try {
    const blob = await fetchClientGeneratedBlob(prompt, width, height);
    statusEl.remove();

    let currentUrl = URL.createObjectURL(blob);
    const card = createGeneratedImageCard(currentUrl, prompt, false, { prompt });
    const actionsEl = card.querySelector(".svg-bar-actions");
    const dlLink = card.querySelector("a[download]");
    const openLink = card.querySelector('a[target="_blank"]');
    if (dlLink) dlLink.download = "ai-agent-rasm.png";

    if (actionsEl) {
      const regenBtn = document.createElement("button");
      regenBtn.type = "button";
      regenBtn.className = "copy-btn";
      regenBtn.textContent = "🔄 Qayta chizish";
      regenBtn.addEventListener("click", async () => {
        regenBtn.disabled = true;
        regenBtn.textContent = "⏳ Yaratilmoqda...";
        try {
          const nextBlob = await fetchClientGeneratedBlob(prompt, width, height);
          const oldUrl = currentUrl;
          currentUrl = URL.createObjectURL(nextBlob);
          const imgEl = card.querySelector("img");
          if (imgEl) imgEl.src = currentUrl;
          if (dlLink) dlLink.href = currentUrl;
          if (openLink) openLink.href = currentUrl;
          URL.revokeObjectURL(oldUrl);
        } catch {
          regenBtn.textContent = "⚠ Band, qayta bosing";
          setTimeout(() => {
            regenBtn.textContent = "🔄 Qayta chizish";
          }, 2200);
          return;
        } finally {
          regenBtn.disabled = false;
        }
        regenBtn.textContent = "🔄 Qayta chizish";
      });
      actionsEl.prepend(regenBtn);
    }
    containerBox.appendChild(card);
    scrollToBottom();
  } catch {
    statusEl.innerHTML = "";
    const msg = document.createElement("span");
    msg.textContent = "Bepul rasm generator navbati hozir band. Birozdan keyin qayta urinib ko'ring:";
    const retryBtn = document.createElement("button");
    retryBtn.type = "button";
    retryBtn.className = "copy-btn";
    retryBtn.textContent = "🔄 Qayta urinish";
    retryBtn.addEventListener("click", () => {
      statusEl.remove();
      runClientImageGenerate(act, containerBox);
    });
    statusEl.append(msg, retryBtn);
  }
}

function extractImagesFromToolSteps(toolSteps) {
  const list = [];
  const seen = new Set();
  for (const step of toolSteps || []) {
    if (
      (step?.name === "generate_image" || step?.name === "remove_image_background") &&
      step?.output?.ok &&
      isSafeGeneratedImageUrl(step.output.image_url)
    ) {
      const url = step.output.image_url;
      if (!seen.has(url)) {
        seen.add(url);
        list.push({
          url,
          prompt: step.output.prompt_used || "Orqa fonsiz rasm",
          transparent: Boolean(step.output.transparent),
        });
      }
    }
  }
  return list;
}

function extractSourcesFromToolSteps(toolSteps) {
  const list = [];
  const seen = new Set();
  for (const step of toolSteps || []) {
    if (step?.name === "web_search" && step?.output?.ok) {
      for (const item of step.output.results || []) {
        const url = String(item?.url || "");
        if ((url.startsWith("http://") || url.startsWith("https://")) && !seen.has(url)) {
          seen.add(url);
          list.push({ title: String(item.title || url), url });
        }
      }
    }
  }
  return list;
}

function renderMissingGeneratedImages(container, imagesList, replyText) {
  const raw = String(replyText || "");
  for (const item of imagesList || []) {
    const url = String(item?.url || "");
    if (!isSafeGeneratedImageUrl(url)) continue;
    if (raw.includes(url)) continue;
    container.appendChild(
      createGeneratedImageCard(url, item?.prompt || "Yaratilgan rasm", Boolean(item?.transparent), {
        prompt: item?.prompt || "",
      })
    );
  }
}

function downloadTextFile(filename, content, mimeType = "text/plain;charset=utf-8") {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function renderSourcesRow(bubble, sources) {
  if (!Array.isArray(sources) || !sources.length) return;
  const row = document.createElement("div");
  row.className = "sources-row";
  for (const item of sources.slice(0, 6)) {
    const url = String(item.url || "");
    if (!url.startsWith("http://") && !url.startsWith("https://")) continue;
    const link = document.createElement("a");
    link.className = "source-chip";
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = `🔗 ${item.title || url}`;
    link.title = url;
    row.appendChild(link);
  }
  if (row.children.length) {
    bubble.appendChild(row);
  }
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
    } else if (output?.fallback === "svg") {
      badge.className = "tool-badge ok";
      badge.textContent = "SVG zaxira";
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

function countWords(text) {
  const clean = String(text || "").trim();
  return clean ? clean.split(/\s+/).length : 0;
}

function updateStatsUI() {
  const msgCount = state.transcript.length;
  const wordCount = state.transcript.reduce((acc, item) => acc + countWords(item.text), 0);
  el.statMessages.textContent = String(msgCount);
  el.statWords.textContent = String(wordCount);
  el.statTokens.textContent = String(state.totalTokens);
  el.exportChatBtn.classList.toggle("hidden", msgCount === 0);
}

function getUzbekVoices() {
  const fromCfg = state.config?.uzbek_voices;
  return Array.isArray(fromCfg) && fromCfg.length ? fromCfg : UZBEK_VOICES_DEFAULT;
}

function stopAllSpeech() {
  if (state.ttsAbort) {
    state.ttsAbort.abort();
    state.ttsAbort = null;
  }
  if (state.ttsAudio) {
    try {
      state.ttsAudio.pause();
      state.ttsAudio.currentTime = 0;
    } catch {
      // Ignore audio cleanup errors
    }
    state.ttsAudio = null;
  }
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  document.querySelectorAll(".msg-copy-btn.speaking").forEach((b) => {
    b.classList.remove("speaking");
    b.textContent = "🔊 O'qish";
  });
}

function playBrowserSpeechFallback(plainText, voiceMeta, speakBtn) {
  if (!("speechSynthesis" in window)) {
    speakBtn.classList.remove("speaking");
    speakBtn.textContent = "🔊 O'qish";
    return;
  }
  const utter = new SpeechSynthesisUtterance(plainText);
  if (state.prefs.language === "en") utter.lang = "en-US";
  else if (state.prefs.language === "ru") utter.lang = "ru-RU";
  else utter.lang = "uz-UZ";
  utter.pitch = Number(voiceMeta?.pitch || 1.0);
  utter.rate = Number(voiceMeta?.rate || 1.0);
  utter.onend = () => {
    speakBtn.classList.remove("speaking");
    speakBtn.textContent = "🔊 O'qish";
  };
  utter.onerror = utter.onend;
  speakBtn.classList.add("speaking");
  speakBtn.textContent = "■ To'xtat";
  window.speechSynthesis.speak(utter);
}

async function speakMessageWithVoice(rawText, voiceId, speakBtn) {
  stopAllSpeech();
  const plain = String(rawText || "")
    .replace(/```[\s\S]*?```/g, " kod bloki ")
    .replace(/!\[([^\]]*)\]\([^)]+\)/g, " $1 ")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/[#*_`>|]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 2000);
  if (!plain) return;

  const voices = getUzbekVoices();
  const voiceMeta = voices.find((v) => v.id === voiceId) || voices[0];
  const chosenId = voiceMeta.id;
  const cacheKey = `${chosenId}:${plain}`;

  speakBtn.classList.add("speaking");
  speakBtn.textContent = "⏳ Ovoz...";

  const playBlobUrl = (blobUrl) => {
    const audio = new Audio(blobUrl);
    state.ttsAudio = audio;
    speakBtn.classList.add("speaking");
    speakBtn.textContent = "■ To'xtat";
    const done = () => {
      if (state.ttsAudio === audio) state.ttsAudio = null;
      speakBtn.classList.remove("speaking");
      speakBtn.textContent = "🔊 O'qish";
    };
    audio.onended = done;
    audio.onerror = done;
    audio.play().catch(done);
  };

  if (state.ttsCache.has(cacheKey)) {
    playBlobUrl(state.ttsCache.get(cacheKey));
    return;
  }

  const controller = new AbortController();
  state.ttsAbort = controller;
  try {
    const res = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      body: JSON.stringify({ text: plain, voice: chosenId }),
    });
    const ct = res.headers.get("Content-Type") || "";
    if (!res.ok || !ct.startsWith("audio/")) {
      throw new Error("TTS fallback");
    }
    const blob = await res.blob();
    if (controller.signal.aborted) return;
    const blobUrl = URL.createObjectURL(blob);
    state.ttsCache.set(cacheKey, blobUrl);
    playBlobUrl(blobUrl);
  } catch (err) {
    if (err.name === "AbortError") {
      speakBtn.classList.remove("speaking");
      speakBtn.textContent = "🔊 O'qish";
      return;
    }
    playBrowserSpeechFallback(plain, voiceMeta, speakBtn);
  } finally {
    if (state.ttsAbort === controller) {
      state.ttsAbort = null;
    }
  }
}

function createVoicePickerBar(rawText, speakBtn) {
  const bar = document.createElement("div");
  bar.className = "voice-picker-bar hidden";

  const head = document.createElement("div");
  head.className = "voice-picker-head";
  const title = document.createElement("span");
  title.textContent = "🎙 O'zbekcha ovozlar (6 ta):";
  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "voice-picker-close";
  closeBtn.textContent = "✕";
  closeBtn.title = "Yopish";
  closeBtn.addEventListener("click", () => bar.classList.add("hidden"));
  head.append(title, closeBtn);

  const grid = document.createElement("div");
  grid.className = "voice-chip-grid";
  const currentId = state.prefs.uzVoice || "madina";

  for (const v of getUzbekVoices()) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "voice-chip" + (v.id === currentId ? " active" : "");
    chip.setAttribute("data-voice-id", v.id);
    const nameEl = document.createElement("strong");
    const icon = v.tag?.startsWith("Erkak") ? "👨" : "👩";
    nameEl.textContent = `${icon} ${v.label}`;
    const tagEl = document.createElement("small");
    tagEl.textContent = v.tag || "";
    chip.append(nameEl, tagEl);
    chip.addEventListener("click", () => {
      state.prefs.uzVoice = v.id;
      savePrefs(state.prefs);
      applyPrefs();
      speakMessageWithVoice(rawText, v.id, speakBtn);
    });
    grid.appendChild(chip);
  }

  bar.append(head, grid);
  return bar;
}

function buildAssistantFooter(bubble, rawText, metaInfo = {}, userIndexForRegen = null) {
  if (!rawText) return;
  const footer = document.createElement("div");
  footer.className = "msg-footer";

  const meta = document.createElement("span");
  meta.className = "msg-meta";
  const parts = [];
  if (metaInfo.elapsedMs) {
    parts.push(`⏱ ${(metaInfo.elapsedMs / 1000).toFixed(1)}s`);
  }
  const words = countWords(rawText);
  if (words) {
    parts.push(`${words} so'z`);
  }
  const totalTok = metaInfo.usage?.total_tokens || 0;
  if (totalTok > 0) {
    parts.push(`${totalTok} token`);
  }
  meta.textContent = parts.join(" • ");

  const actions = document.createElement("div");
  actions.className = "msg-actions";

  const speakBtn = document.createElement("button");
  speakBtn.type = "button";
  speakBtn.className = "msg-copy-btn";
  speakBtn.textContent = "🔊 O'qish";
  const voiceBar = createVoicePickerBar(rawText, speakBtn);

  speakBtn.addEventListener("click", () => {
    if (speakBtn.classList.contains("speaking")) {
      stopAllSpeech();
      return;
    }
    document.querySelectorAll(".voice-picker-bar").forEach((elBar) => {
      if (elBar !== voiceBar) elBar.classList.add("hidden");
    });
    voiceBar.classList.remove("hidden");
    speakMessageWithVoice(rawText, state.prefs.uzVoice || "madina", speakBtn);
  });
  actions.appendChild(speakBtn);

  if (userIndexForRegen !== null && userIndexForRegen >= 0) {
    const regenBtn = document.createElement("button");
    regenBtn.type = "button";
    regenBtn.className = "msg-copy-btn";
    regenBtn.textContent = "↻ Qayta";
    regenBtn.title = "Qaytadan javob olish";
    regenBtn.addEventListener("click", () => regenerateFromIndex(userIndexForRegen));
    actions.appendChild(regenBtn);
  }

  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "msg-copy-btn";
  copyBtn.textContent = "Nusxalash";
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(rawText);
      copyBtn.textContent = "Nusxalandi ✓";
      setTimeout(() => (copyBtn.textContent = "Nusxalash"), 1400);
    } catch {
      copyBtn.textContent = "Xato";
    }
  });
  actions.appendChild(copyBtn);

  footer.append(meta, actions);
  bubble.append(footer, voiceBar);
}

function scrollToBottom() {
  el.chatScroll.scrollTop = el.chatScroll.scrollHeight;
}

function closeMobileMenu() {
  el.sidebar.classList.remove("open");
  el.sidebarBackdrop.classList.add("hidden");
}

function syncComposerMetaBar() {
  const hasMode = state.activeMode && state.activeMode !== "default";
  const hasAtt = state.pendingAttachments.length > 0;
  el.composerMetaBar.classList.toggle("hidden", !hasMode && !hasAtt);
  el.activeModePill.classList.toggle("hidden", !hasMode);
  if (hasMode) {
    el.activeModeLabel.textContent = MODE_LABELS[state.activeMode] || state.activeMode;
  }
}

function setActiveMode(mode) {
  state.activeMode = mode || "default";
  document.querySelectorAll("#plusMenu .plus-item[data-mode]").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-mode") === state.activeMode);
  });
  el.promptInput.placeholder = MODE_PLACEHOLDERS[state.activeMode] || MODE_PLACEHOLDERS.default;
  syncComposerMetaBar();
  if (state.activeMode === "canvas" && !state.canvas.open) {
    openCanvasWith(state.canvas.language, state.canvas.content, false);
  }
}

function openCanvasWith(language = "html", content = "", autoPreview = false) {
  state.canvas.open = true;
  state.canvas.language = (language || "text").toLowerCase();
  state.canvas.content = content || "";
  el.canvasPanel.classList.remove("hidden");
  el.canvasLangLabel.textContent = state.canvas.language;
  el.canvasEditor.value = state.canvas.content;
  const canPreview = ["html", "htm", "svg", "markdown", "md"].includes(state.canvas.language);
  el.canvasTabPreview.classList.toggle("hidden", !canPreview);
  setCanvasView(autoPreview && canPreview ? "preview" : "code");
}

function setCanvasView(view) {
  state.canvas.view = view;
  const isPreview = view === "preview";
  el.canvasTabCode.classList.toggle("active", !isPreview);
  el.canvasTabPreview.classList.toggle("active", isPreview);
  el.canvasEditor.classList.toggle("hidden", isPreview);

  if (!isPreview) {
    el.canvasPreview.classList.add("hidden");
    el.canvasMarkdownPreview.classList.add("hidden");
    return;
  }

  const lang = state.canvas.language;
  const body = el.canvasEditor.value;
  if (lang === "svg") {
    el.canvasMarkdownPreview.classList.add("hidden");
    el.canvasPreview.classList.remove("hidden");
    el.canvasPreview.srcdoc = `<!DOCTYPE html><html><body style="margin:0;display:grid;place-items:center;min-height:100vh;background:#0b1020;">${body}</body></html>`;
  } else if (lang === "html" || lang === "htm") {
    el.canvasMarkdownPreview.classList.add("hidden");
    el.canvasPreview.classList.remove("hidden");
    el.canvasPreview.srcdoc = body;
  } else {
    el.canvasPreview.classList.add("hidden");
    el.canvasMarkdownPreview.classList.remove("hidden");
    el.canvasMarkdownPreview.innerHTML = "";
    const rendered = renderMarkdownSafe(body);
    if (rendered) el.canvasMarkdownPreview.appendChild(rendered);
  }
}

function extractFirstCodeBlock(rawText) {
  const match = String(rawText || "").replace(/\r\n/g, "\n").match(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/);
  if (!match) return null;
  return { language: (match[1] || "text").toLowerCase(), content: match[2] || "" };
}

function renderAttachmentTray() {
  el.attachmentTray.innerHTML = "";
  el.attachmentTray.classList.toggle("hidden", state.pendingAttachments.length === 0);
  syncComposerMetaBar();
  state.pendingAttachments.forEach((att, idx) => {
    const chip = document.createElement("div");
    chip.className = "att-chip";
    if (att.kind === "image" && att.previewUrl) {
      const img = document.createElement("img");
      img.className = "att-thumb";
      img.src = att.previewUrl;
      img.alt = att.name;
      chip.appendChild(img);
    } else {
      const icon = document.createElement("span");
      icon.textContent = "📄";
      chip.appendChild(icon);
    }
    const name = document.createElement("span");
    name.className = "att-name";
    name.textContent = att.name;
    const rem = document.createElement("button");
    rem.type = "button";
    rem.className = "att-remove";
    rem.textContent = "✕";
    rem.addEventListener("click", () => {
      state.pendingAttachments.splice(idx, 1);
      renderAttachmentTray();
    });
    chip.append(name, rem);
    el.attachmentTray.appendChild(chip);
  });
}

function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("Faylni o'qib bo'lmadi"));
    reader.readAsDataURL(file);
  });
}

async function optimizeImageAttachment(file) {
  if (file.type === "image/gif" || file.size <= IMAGE_COMPRESS_TRIGGER_BYTES) {
    if (file.size > MAX_IMAGE_BYTES) {
      throw new Error(`${file.name}: rasm hajmi 5 MB dan katta.`);
    }
    const dataUrl = await readFileAsDataUrl(file);
    return { dataUrl, mimeType: file.type };
  }

  const objUrl = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = objUrl;
    await new Promise((resolve, reject) => {
      img.onload = resolve;
      img.onerror = () => reject(new Error("Rasmni ochib bo'lmadi"));
    });
    const srcW = img.naturalWidth || img.width;
    const srcH = img.naturalHeight || img.height;
    const scale = Math.min(1, IMAGE_MAX_DIMENSION / Math.max(srcW, srcH, 1));
    const dstW = Math.max(1, Math.round(srcW * scale));
    const dstH = Math.max(1, Math.round(srcH * scale));

    const canvas = document.createElement("canvas");
    canvas.width = dstW;
    canvas.height = dstH;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(img, 0, 0, dstW, dstH);

    let hasAlpha = false;
    if (file.type === "image/png" || file.type === "image/webp") {
      try {
        const px = ctx.getImageData(0, 0, dstW, dstH).data;
        const step = Math.max(4, Math.floor(px.length / 8000) * 4);
        for (let i = 3; i < px.length; i += step) {
          if (px[i] < 245) {
            hasAlpha = true;
            break;
          }
        }
      } catch {
        hasAlpha = false;
      }
    }

    let outMime = hasAlpha ? "image/png" : "image/jpeg";
    let blob = await new Promise((resolve) =>
      canvas.toBlob(resolve, outMime, outMime === "image/jpeg" ? 0.86 : undefined)
    );
    if (!blob || (blob.size > 2_500_000 && outMime === "image/png")) {
      outMime = "image/jpeg";
      blob = await new Promise((resolve) => canvas.toBlob(resolve, outMime, 0.84));
    }
    if (!blob || blob.size > MAX_IMAGE_BYTES) {
      if (file.size <= MAX_IMAGE_BYTES) {
        const dataUrl = await readFileAsDataUrl(file);
        return { dataUrl, mimeType: file.type };
      }
      throw new Error(`${file.name}: rasm hajmi juda katta.`);
    }
    const dataUrl = await readFileAsDataUrl(blob);
    return { dataUrl, mimeType: outMime };
  } finally {
    URL.revokeObjectURL(objUrl);
  }
}

async function addFiles(fileList) {
  for (const file of Array.from(fileList || [])) {
    if (state.pendingAttachments.length >= MAX_ATTACHMENTS) {
      alert(`Eng ko'pi bilan ${MAX_ATTACHMENTS} ta fayl biriktirish mumkin.`);
      break;
    }
    if (ALLOWED_IMAGE_MIMES.has(file.type)) {
      if (file.size > MAX_RAW_IMAGE_BYTES) {
        alert(`${file.name}: rasm hajmi 20 MB dan katta.`);
        continue;
      }
      try {
        const { dataUrl, mimeType } = await optimizeImageAttachment(file);
        const base64 = dataUrl.split(",")[1] || "";
        state.pendingAttachments.push({
          kind: "image",
          name: file.name || "rasm.jpg",
          mime_type: mimeType,
          data: base64,
          previewUrl: dataUrl,
        });
      } catch (err) {
        alert(err?.message || `${file.name}: rasmni yuklab bo'lmadi.`);
      }
    } else if (file.size <= 250_000) {
      const text = await file.text();
      state.pendingAttachments.push({
        kind: "text",
        name: file.name || "fayl.txt",
        text,
      });
    } else {
      alert(`${file.name}: qo'llab-quvvatlanmaydigan format yoki hajm juda katta.`);
    }
  }
  renderAttachmentTray();
}

function appendUserMessage(text, attachments = [], record = true, transcriptIdx = null) {
  el.welcomeScreen.classList.add("hidden");
  let index = transcriptIdx;
  if (record) {
    index = state.transcript.length;
    state.transcript.push({ role: "user", text, attachments });
    updateStatsUI();
  }
  const row = document.createElement("div");
  row.className = "msg-row user";
  const bubble = document.createElement("div");
  bubble.className = "msg-bubble";

  if (attachments && attachments.length) {
    const attBox = document.createElement("div");
    attBox.className = "msg-attachments";
    for (const att of attachments) {
      if (att.kind === "image" && att.previewUrl) {
        const img = document.createElement("img");
        img.className = "msg-att-img";
        img.src = att.previewUrl;
        img.alt = att.name;
        attBox.appendChild(img);
      } else {
        const tag = document.createElement("span");
        tag.className = "msg-att-file";
        tag.textContent = `${att.kind === "image" ? "🖼" : "📄"} ${att.name}`;
        attBox.appendChild(tag);
      }
    }
    bubble.appendChild(attBox);
  }

  if (text) {
    const span = document.createElement("div");
    span.textContent = text;
    bubble.appendChild(span);
  }

  const actions = document.createElement("div");
  actions.className = "msg-actions";
  const editBtn = document.createElement("button");
  editBtn.type = "button";
  editBtn.className = "msg-copy-btn";
  editBtn.textContent = "✎ Tahrirlash";
  editBtn.addEventListener("click", () => {
    if (state.isBusy) return;
    el.promptInput.value = text;
    el.promptInput.dispatchEvent(new Event("input"));
    el.promptInput.focus();
    state.editTruncateTo = index;
  });
  actions.appendChild(editBtn);

  row.append(bubble, actions);
  el.messages.appendChild(row);
  scrollToBottom();
  return index;
}

function createAssistantMessageSlot(existingItem = null, userIndexForRegen = null) {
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
    renderMissingGeneratedImages(
      contentBox,
      existingItem.images || extractImagesFromToolSteps(existingItem.tool_steps),
      existingItem.text || ""
    );
    renderSourcesRow(bubble, existingItem.sources || extractSourcesFromToolSteps(existingItem.tool_steps));
    buildAssistantFooter(bubble, existingItem.text || "", {}, userIndexForRegen);
  }

  scrollToBottom();
  return { row, bubble, traceList, contentBox };
}

function rerenderFromTranscript() {
  el.messages.innerHTML = "";
  if (!state.transcript.length) {
    el.welcomeScreen.classList.remove("hidden");
    updateStatsUI();
    return;
  }
  el.welcomeScreen.classList.add("hidden");
  let lastUserIdx = null;
  state.transcript.forEach((item, idx) => {
    if (item.role === "user") {
      lastUserIdx = idx;
      appendUserMessage(item.text || "", item.attachments || [], false, idx);
    } else {
      createAssistantMessageSlot(item, lastUserIdx);
    }
  });
  updateStatsUI();
}

async function regenerateFromIndex(userIdx) {
  if (state.isBusy) return;
  const userItem = state.transcript[userIdx];
  if (!userItem || userItem.role !== "user") return;
  state.transcript = state.transcript.slice(0, userIdx);
  rerenderFromTranscript();
  await sendMessage(userItem.text, {
    truncateTo: userIdx,
    attachmentsOverride: userItem.attachments || [],
  });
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

const PUBLIC_SESSIONS_KEY = "ai_agent_public_sessions_v1";
const MAX_PUBLIC_SESSIONS = 30;

function isPublicGuestMode() {
  return Boolean(state.config?.public_chat_mode && !state.config?.auth_enabled);
}

function loadPublicSessionsMap() {
  try {
    const raw = localStorage.getItem(PUBLIC_SESSIONS_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
  } catch {
    return {};
  }
}

function savePublicSessionsMap(sessionsMap) {
  const entries = Object.values(sessionsMap || {}).sort((a, b) =>
    String(b?.updated_at || "").localeCompare(String(a?.updated_at || ""))
  );
  let trimmed = entries.slice(0, MAX_PUBLIC_SESSIONS);
  while (trimmed.length >= 0) {
    const obj = {};
    for (const s of trimmed) {
      if (s?.id) obj[s.id] = s;
    }
    try {
      localStorage.setItem(PUBLIC_SESSIONS_KEY, JSON.stringify(obj));
      return;
    } catch {
      if (trimmed.length === 0) return;
      trimmed = trimmed.slice(0, -1);
    }
  }
}

function sanitizeTranscriptForStorage(transcript) {
  return (transcript || []).map((item) => ({
    role: item.role === "assistant" ? "assistant" : "user",
    text: String(item.text || "").slice(0, 12000),
    attachments: (item.attachments || []).map((att) => ({
      kind: att.kind === "image" ? "image" : "text",
      name: String(att.name || "fayl"),
    })),
    tool_steps: (item.tool_steps || []).slice(0, 8),
    sources: (item.sources || []).slice(0, 8),
    images: (item.images || [])
      .filter((img) => isSafeGeneratedImageUrl(img?.url) && !String(img.url).startsWith("blob:"))
      .slice(0, 4),
  }));
}

function persistCurrentSessionLocal() {
  if (!isPublicGuestMode() || !state.sessionId || !state.transcript.length) return;
  const map = loadPublicSessionsMap();
  map[state.sessionId] = {
    id: state.sessionId,
    title: el.chatTitle.textContent || "Suhbat",
    updated_at: new Date().toISOString(),
    history: sanitizeTranscriptForStorage(state.transcript),
  };
  savePublicSessionsMap(map);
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
  el.sessionsSection.classList.remove("hidden");
  el.modelPill.classList.toggle("hidden", isPublicGuest);
  el.systemTabBtn.classList.toggle("hidden", isPublicGuest);
  el.modelLabel.textContent = cfg.model;
}

function renderSessionList(filterText = "") {
  const query = filterText.trim().toLowerCase();
  const filtered = query
    ? state.sessionsCache.filter((s) => (s.title || "").toLowerCase().includes(query))
    : state.sessionsCache;

  el.sessionList.innerHTML = "";
  el.sessionSearchInput.classList.toggle("hidden", state.sessionsCache.length === 0);

  if (!filtered.length) {
    el.sessionList.innerHTML = `<div class="empty-hint">${query ? "Hech nima topilmadi" : "Hozircha suhbatlar yo'q"}</div>`;
    return;
  }

  for (const s of filtered) {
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
      if (isPublicGuestMode()) {
        const map = loadPublicSessionsMap();
        delete map[s.id];
        savePublicSessionsMap(map);
      } else {
        await fetchJson(`/api/sessions/${encodeURIComponent(s.id)}`, { method: "DELETE" });
      }
      if (state.sessionId === s.id) {
        state.sessionId = null;
        state.transcript = [];
        state.totalTokens = 0;
        el.chatTitle.textContent = "Yangi suhbat";
        rerenderFromTranscript();
      }
      await refreshSessions();
    });

    btn.append(title, del);
    el.sessionList.appendChild(btn);
  }
}

async function refreshSessions() {
  if (isPublicGuestMode()) {
    const map = loadPublicSessionsMap();
    state.sessionsCache = Object.values(map)
      .sort((a, b) => String(b?.updated_at || "").localeCompare(String(a?.updated_at || "")))
      .map((s) => ({ id: s.id, title: s.title || "Suhbat", updated_at: s.updated_at }));
    renderSessionList(el.sessionSearchInput.value);
    return;
  }
  const data = await fetchJson("/api/sessions");
  state.sessionsCache = data.sessions || [];
  renderSessionList(el.sessionSearchInput.value);
}

async function loadSession(sessionId) {
  stopAllSpeech();
  persistCurrentSessionLocal();
  if (state.isBusy && state.abortController) {
    state.abortController.abort();
    state.abortController = null;
    setStreamingUI(false);
  }
  if (isPublicGuestMode()) {
    const localSession = loadPublicSessionsMap()[sessionId];
    if (!localSession) {
      await refreshSessions();
      return;
    }
    state.sessionId = localSession.id;
    state.totalTokens = 0;
    state.editTruncateTo = null;
    state.transcript = (localSession.history || []).map((item) => ({
      role: item.role,
      text: item.text || "",
      attachments: item.attachments || [],
      tool_steps: item.tool_steps || [],
      sources: item.sources?.length ? item.sources : extractSourcesFromToolSteps(item.tool_steps),
      images: item.images?.length ? item.images : extractImagesFromToolSteps(item.tool_steps),
    }));
    el.chatTitle.textContent = localSession.title || "Suhbat";
    rerenderFromTranscript();
    closeMobileMenu();
    await refreshSessions();
    return;
  }
  const data = await fetchJson(`/api/sessions/${encodeURIComponent(sessionId)}`);
  state.sessionId = data.id;
  state.totalTokens = 0;
  state.editTruncateTo = null;
  state.transcript = (data.history || []).map((item) => ({
    role: item.role,
    text: item.text || "",
    tool_steps: item.tool_steps || [],
    sources: extractSourcesFromToolSteps(item.tool_steps),
    images: extractImagesFromToolSteps(item.tool_steps),
  }));
  el.chatTitle.textContent = data.title || "Suhbat";
  rerenderFromTranscript();
  closeMobileMenu();
  await refreshSessions();
}

function startNewChat() {
  stopAllSpeech();
  persistCurrentSessionLocal();
  if (state.abortController) {
    state.abortController.abort();
    state.abortController = null;
    setStreamingUI(false);
  }
  state.sessionId = null;
  state.transcript = [];
  state.totalTokens = 0;
  state.editTruncateTo = null;
  state.pendingAttachments = [];
  renderAttachmentTray();
  el.chatTitle.textContent = "Yangi suhbat";
  rerenderFromTranscript();
  closeMobileMenu();
  refreshSessions().catch(() => {});
}

function setStreamingUI(streaming) {
  state.isBusy = streaming;
  el.sendBtn.classList.toggle("hidden", streaming);
  el.stopBtn.classList.toggle("hidden", !streaming);
}

async function sendMessage(prompt, opts = {}) {
  const clean = String(prompt || "").trim();
  const rawAttachments =
    opts.attachmentsOverride !== undefined
      ? opts.attachmentsOverride
      : [...state.pendingAttachments];

  if ((!clean && rawAttachments.length === 0) || state.isBusy) return;

  // If user asks in a follow-up turn to remove background without re-uploading, reuse the latest attached image
  let effectiveImageContext = rawAttachments.filter((a) => a.kind === "image");
  let attachmentsForApi = rawAttachments;
  if (
    rawAttachments.length === 0 &&
    state.activeMode !== "canvas" &&
    /(?:orqa\s*fon|fonni|fonini|foniga|ekran|noutb|kompyuter|telefon|wallpaper|mosla|o'lcham|razmer|kvadrat|background|shaffof|transparent)/i.test(clean)
  ) {
    for (let idx = state.transcript.length - 1; idx >= Math.max(0, state.transcript.length - 6); idx--) {
      const prev = state.transcript[idx];
      const prevImgs = (prev?.attachments || []).filter((a) => a.kind === "image");
      if (prevImgs.length) {
        attachmentsForApi = prevImgs;
        effectiveImageContext = prevImgs;
        break;
      }
    }
  }

  let truncateTo = opts.truncateTo ?? state.editTruncateTo;
  state.editTruncateTo = null;
  if (truncateTo !== null && truncateTo !== undefined) {
    state.transcript = state.transcript.slice(0, truncateTo);
    rerenderFromTranscript();
  }

  const historyFallback =
    isPublicGuestMode() && state.sessionId && state.transcript.length > 0
      ? state.transcript
          .slice(-20)
          .filter((item) => (item.role === "user" || item.role === "assistant") && String(item.text || "").trim())
          .map((item) => ({ role: item.role, text: String(item.text).slice(0, 4000) }))
      : null;

  setStreamingUI(true);
  el.promptInput.value = "";
  el.promptInput.style.height = "auto";
  if (opts.attachmentsOverride === undefined) {
    state.pendingAttachments = [];
    renderAttachmentTray();
  }

  const userIndex = appendUserMessage(clean, rawAttachments, true);
  const slot = createAssistantMessageSlot(null, userIndex);

  const thinkingDiv = document.createElement("div");
  thinkingDiv.className = "thinking-line";
  thinkingDiv.innerHTML = '<span class="spinner"></span><span>Javob tayyorlanmoqda...</span>';
  slot.contentBox.appendChild(thinkingDiv);

  const activeToolCards = new Map();
  const controller = new AbortController();
  state.abortController = controller;

  const payloadAttachments = attachmentsForApi.map((att) =>
    att.kind === "image"
      ? { kind: "image", name: att.name, mime_type: att.mime_type, data: att.data }
      : { kind: "text", name: att.name, text: att.text }
  );

  const requestBody = JSON.stringify({
    message: clean,
    session_id: state.sessionId,
    truncate_to: truncateTo,
    attachments: payloadAttachments,
    history_fallback: historyFallback,
    canvas_context: state.canvas.open && el.canvasEditor.value.trim()
      ? { language: state.canvas.language, content: el.canvasEditor.value }
      : null,
    preferences: {
      tone: state.prefs.tone,
      language: state.prefs.language,
      mode: state.activeMode,
    },
  });

  let receivedAnyEvent = false;
  const runStreamOnce = async () => {
    const res = await fetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: controller.signal,
      body: requestBody,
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
        receivedAnyEvent = true;
        const payload = JSON.parse(dataLine);

        if (eventType === "session") {
          state.sessionId = payload.session_id;
          el.chatTitle.textContent = payload.title || "Suhbat";
          persistCurrentSessionLocal();
          refreshSessions().catch(() => {});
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
          const totalTokens = payload.usage?.total_tokens || 0;
          state.totalTokens += totalTokens;
          state.transcript.push({
            role: "assistant",
            text: replyText,
            tool_steps: payload.tool_steps || [],
            sources: payload.sources || [],
            images: payload.images || [],
          });
          persistCurrentSessionLocal();
          updateStatsUI();

          const rendered = renderMarkdownSafe(replyText);
          if (rendered) slot.contentBox.appendChild(rendered);
          renderMissingGeneratedImages(slot.contentBox, payload.images, replyText);
          for (const act of payload.client_actions || []) {
            if (act?.type === "generate_image") {
              runClientImageGenerate(act, slot.contentBox);
              continue;
            }
            const targetIdx = Math.max(0, Number(act?.image_index || 1) - 1);
            const att = effectiveImageContext[targetIdx] || effectiveImageContext[0];
            if (!att) continue;
            if (act?.type === "remove_bg") {
              runClientBackgroundRemoval(att, slot.contentBox);
            } else if (act?.type === "adapt_image") {
              runClientImageAdapt(att, act, slot.contentBox);
            }
          }
          renderSourcesRow(slot.bubble, payload.sources);
          buildAssistantFooter(
            slot.bubble,
            replyText,
            { elapsedMs: payload.elapsed_ms, usage: payload.usage },
            userIndex
          );
          if (state.activeMode === "canvas" || state.canvas.open) {
            const extracted = extractFirstCodeBlock(replyText);
            if (extracted) {
              openCanvasWith(
                extracted.language,
                extracted.content,
                ["html", "htm", "svg"].includes(extracted.language)
              );
            }
          }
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
  };

  try {
    try {
      await runStreamOnce();
    } catch (firstErr) {
      const isTransientNetwork =
        !receivedAnyEvent &&
        firstErr?.name !== "AbortError" &&
        /failed to fetch|networkerror|load failed/i.test(String(firstErr?.message || ""));
      if (!isTransientNetwork) throw firstErr;
      const span = thinkingDiv.querySelector("span:last-child");
      if (span) span.textContent = "Serverga qayta ulanilmoqda...";
      await new Promise((r) => setTimeout(r, 1500));
      if (controller.signal.aborted) throw firstErr;
      await runStreamOnce();
    }
  } catch (err) {
    thinkingDiv.remove();
    if (err.name === "AbortError") {
      slot.contentBox.textContent = "Javob berish to'xtatildi.";
    } else {
      slot.bubble.classList.add("error-bubble");
      const errMsg = document.createElement("div");
      errMsg.textContent = `Xatolik: ${err.message}. Internet yoki server uyg'onishini tekshirib qayta urining.`;
      const retryBtn = document.createElement("button");
      retryBtn.type = "button";
      retryBtn.className = "copy-btn";
      retryBtn.style.marginTop = "8px";
      retryBtn.textContent = "↻ Qayta yuborish";
      retryBtn.addEventListener("click", () => {
        if (state.isBusy) return;
        sendMessage(clean, { attachmentsOverride: rawAttachments, truncateTo: userIndex });
      });
      slot.contentBox.replaceChildren(errMsg, retryBtn);
    }
  } finally {
    if (state.abortController === controller) {
      state.abortController = null;
      setStreamingUI(false);
    }
    refreshSessions().catch(() => {});
  }
}

/* Command Palette (Ctrl+K) */
function openCommandPalette() {
  el.commandPalette.classList.remove("hidden");
  el.paletteSearchInput.value = "";
  renderPaletteItems("");
  el.paletteSearchInput.focus();
}

function closeCommandPalette() {
  el.commandPalette.classList.add("hidden");
}

function renderPaletteItems(filter) {
  const q = filter.trim().toLowerCase();
  const commands = [
    { label: "+ Yangi suhbat boshlash", sub: "Buyruq", run: startNewChat },
    { label: "⚙ Sozlamalarni ochish", sub: "Buyruq", run: () => openSettingsModal("appearance") },
    { label: "🔗 Sayt havolasini nusxalash", sub: "Ulashish", run: copyShareLink },
    { label: "⬇ Suhbatni yuklab olish (.md)", sub: "Eksport", run: exportTranscriptMarkdown },
    ...THEMES.map((t) => ({
      label: `🎨 Stil: ${t.name}`,
      sub: "Dizayn",
      run: () => {
        state.prefs.theme = t.id;
        savePrefs(state.prefs);
        applyPrefs();
      },
    })),
    ...state.sessionsCache.map((s) => ({
      label: `💬 ${s.title}`,
      sub: "Suhbat",
      run: () => loadSession(s.id),
    })),
  ].filter((item) => !q || item.label.toLowerCase().includes(q) || item.sub.toLowerCase().includes(q));

  el.paletteList.innerHTML = "";
  if (!commands.length) {
    el.paletteList.innerHTML = '<div class="empty-hint">Mos natija topilmadi</div>';
    return;
  }
  commands.slice(0, 14).forEach((cmd, idx) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "palette-item" + (idx === 0 ? " active" : "");
    const left = document.createElement("span");
    left.textContent = cmd.label;
    const right = document.createElement("span");
    right.className = "palette-sub";
    right.textContent = cmd.sub;
    btn.append(left, right);
    btn.addEventListener("click", () => {
      closeCommandPalette();
      cmd.run();
    });
    el.paletteList.appendChild(btn);
  });
}

async function copyShareLink() {
  try {
    await navigator.clipboard.writeText(window.location.origin);
    el.shareLinkBtn.textContent = "✓ Havola nusxalandi";
    setTimeout(() => (el.shareLinkBtn.textContent = "🔗 Havolani nusxalash"), 1600);
  } catch {
    alert(window.location.origin);
  }
}

/* Voice Recognition */
function setupVoiceInput() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) return;
  el.micBtn.classList.remove("hidden");

  el.micBtn.addEventListener("click", () => {
    if (state.isRecording && state.recognition) {
      state.recognition.stop();
      return;
    }
    const rec = new SpeechRec();
    state.recognition = rec;
    rec.lang =
      state.prefs.language === "en" ? "en-US" : state.prefs.language === "ru" ? "ru-RU" : "uz-UZ";
    rec.interimResults = false;
    rec.maxAlternatives = 1;

    rec.onstart = () => {
      state.isRecording = true;
      el.micBtn.classList.add("recording");
    };
    rec.onresult = (event) => {
      const spoken = event.results?.[0]?.[0]?.transcript || "";
      if (spoken) {
        el.promptInput.value = (el.promptInput.value + " " + spoken).trim();
        el.promptInput.dispatchEvent(new Event("input"));
      }
    };
    rec.onend = () => {
      state.isRecording = false;
      el.micBtn.classList.remove("recording");
    };
    rec.onerror = rec.onend;
    rec.start();
  });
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
  updateStatsUI();
  el.settingsModal.classList.remove("hidden");
}

function closeSettingsModal() {
  el.settingsModal.classList.add("hidden");
}

setupVoiceInput();

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchSettingsTab(btn.getAttribute("data-tab")));
});

el.stylePopoverBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  el.stylePopover.classList.toggle("hidden");
});

function closePlusMenu() {
  el.plusMenu.classList.add("hidden");
  el.moreToolsSubmenu.classList.add("hidden");
  el.plusMenuBtn.classList.remove("open");
}

el.plusMenuBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  const willOpen = el.plusMenu.classList.contains("hidden");
  if (willOpen) {
    el.plusMenu.classList.remove("hidden");
    el.plusMenuBtn.classList.add("open");
  } else {
    closePlusMenu();
  }
});

el.moreToolsBtn.addEventListener("click", (e) => {
  e.stopPropagation();
  el.moreToolsSubmenu.classList.toggle("hidden");
});

document.querySelectorAll("#plusMenu .plus-item[data-mode]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const mode = btn.getAttribute("data-mode");
    setActiveMode(state.activeMode === mode ? "default" : mode);
    closePlusMenu();
    el.promptInput.focus();
  });
});

document.querySelectorAll("#plusMenu .plus-item[data-action]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const action = btn.getAttribute("data-action");
    closePlusMenu();
    if (action === "upload") {
      el.fileInput.click();
    } else if (action === "remove-bg") {
      const hasImg = state.pendingAttachments.some((a) => a.kind === "image");
      if (hasImg) {
        sendMessage("Ushbu rasmning orqa fonini olib tashla");
      } else {
        if (!el.promptInput.value.trim()) {
          el.promptInput.value = "Ushbu rasmning orqa fonini olib tashla";
          el.promptInput.dispatchEvent(new Event("input"));
        }
        el.fileInput.click();
      }
    } else if (action === "open-canvas") {
      openCanvasWith(state.canvas.language, state.canvas.content, false);
    } else if (action === "voice") {
      if (!el.micBtn.classList.contains("hidden")) {
        el.micBtn.click();
      } else {
        alert("Bu brauzerda ovozli yozish qo'llab-quvvatlanmaydi.");
      }
    }
  });
});

el.clearModeBtn.addEventListener("click", () => setActiveMode("default"));

document.addEventListener("click", (e) => {
  if (!el.stylePopover.classList.contains("hidden") && !el.stylePopover.contains(e.target)) {
    el.stylePopover.classList.add("hidden");
  }
  if (
    !el.plusMenu.classList.contains("hidden") &&
    !el.plusMenu.contains(e.target) &&
    !el.plusMenuBtn.contains(e.target)
  ) {
    closePlusMenu();
  }
});

el.canvasTabCode.addEventListener("click", () => setCanvasView("code"));
el.canvasTabPreview.addEventListener("click", () => setCanvasView("preview"));
el.canvasEditor.addEventListener("input", () => {
  state.canvas.content = el.canvasEditor.value;
});
el.canvasCopyBtn.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(el.canvasEditor.value);
    el.canvasCopyBtn.textContent = "✓";
    setTimeout(() => (el.canvasCopyBtn.textContent = "❐"), 1300);
  } catch {
    // Ignore clipboard failure
  }
});
el.canvasDownloadBtn.addEventListener("click", () => {
  const extMap = { html: "html", htm: "html", python: "py", py: "py", javascript: "js", js: "js", svg: "svg", markdown: "md", md: "md", css: "css", json: "json" };
  const ext = extMap[state.canvas.language] || "txt";
  downloadTextFile(`ai-agent-canvas.${ext}`, el.canvasEditor.value);
});
el.canvasCloseBtn.addEventListener("click", () => {
  state.canvas.open = false;
  el.canvasPanel.classList.add("hidden");
});

document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    if (el.commandPalette.classList.contains("hidden")) {
      openCommandPalette();
    } else {
      closeCommandPalette();
    }
  } else if (e.key === "Escape") {
    closeCommandPalette();
    closeSettingsModal();
  }
});

el.cmdPaletteBtn.addEventListener("click", openCommandPalette);
el.commandPalette.addEventListener("click", (e) => {
  if (e.target === el.commandPalette) closeCommandPalette();
});
el.paletteSearchInput.addEventListener("input", () => renderPaletteItems(el.paletteSearchInput.value));
el.paletteSearchInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    const first = el.paletteList.querySelector(".palette-item");
    if (first) first.click();
  }
});

el.sessionSearchInput.addEventListener("input", () => renderSessionList(el.sessionSearchInput.value));
el.shareLinkBtn.addEventListener("click", copyShareLink);

el.fileInput.addEventListener("change", () => {
  if (el.fileInput.files?.length) addFiles(el.fileInput.files);
  el.fileInput.value = "";
});

el.promptInput.addEventListener("paste", (e) => {
  const items = e.clipboardData?.items;
  if (!items) return;
  const files = [];
  for (const item of items) {
    if (item.kind === "file") {
      const f = item.getAsFile();
      if (f) files.push(f);
    }
  }
  if (files.length) addFiles(files);
});

el.composerShell.addEventListener("dragover", (e) => {
  e.preventDefault();
  el.composerShell.classList.add("drag-over");
});
el.composerShell.addEventListener("dragleave", () => {
  el.composerShell.classList.remove("drag-over");
});
el.composerShell.addEventListener("drop", (e) => {
  e.preventDefault();
  el.composerShell.classList.remove("drag-over");
  if (e.dataTransfer?.files?.length) addFiles(e.dataTransfer.files);
});

el.stopBtn.addEventListener("click", () => {
  if (state.abortController) {
    state.abortController.abort();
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

if (el.uzVoiceSelect) {
  el.uzVoiceSelect.addEventListener("change", () => {
    state.prefs.uzVoice = el.uzVoiceSelect.value;
    savePrefs(state.prefs);
    applyPrefs();
  });
}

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
  await refreshConfig();
  await refreshSessions();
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
  state.totalTokens = 0;
  el.messages.innerHTML = "";
  updateStatsUI();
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
