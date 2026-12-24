/* Confirm page. Clipboard API is HTTPS-only. On office HTTP the click uses execCommand. */
(function () {
  const THEMES = ["system", "light", "dark"];
  const pack = window.INTEGRA_I18N || {};
  const THEME_LABEL = { system: pack.system || "Как в системе", light: pack.light || "Светлая", dark: pack.dark || "Тёмная" };

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("integra-theme", theme); } catch (err) { /* private mode */ }
    const button = document.getElementById("theme-btn");
    if (button) button.textContent = THEME_LABEL[theme] || pack.theme || "Тема";
  }

  let stored = "system";
  try { stored = localStorage.getItem("integra-theme") || "system"; } catch (err) { stored = "system"; }
  if (THEMES.indexOf(stored) < 0) stored = "system";
  applyTheme(stored);
  const themeBtn = document.getElementById("theme-btn");
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      const current = document.documentElement.dataset.theme || "system";
      const next = THEMES[(THEMES.indexOf(current) + 1) % THEMES.length];
      applyTheme(next);
    });
  }

  const codeEl = document.getElementById("job-code");
  const copyBtn = document.getElementById("copy-code");
  const statusEl = document.getElementById("copy-status");
  const phrase = document.getElementById("phrase");
  let timer = 0;

  function selectCode() {
    if (!codeEl) return;
    const range = document.createRange();
    range.selectNodeContents(codeEl);
    const selection = window.getSelection();
    if (!selection) return;
    selection.removeAllRanges();
    selection.addRange(range);
  }

  if (codeEl) {
    codeEl.addEventListener("click", selectCode);
    codeEl.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        selectCode();
      }
    });
  }

  function showCopied() {
    if (!statusEl) return;
    statusEl.className = "copy-status copy-ok";
    statusEl.textContent = "";
    const mark = document.createElement("span");
    mark.className = "check";
    mark.setAttribute("aria-hidden", "true");
    mark.textContent = "✓";
    statusEl.appendChild(mark);
    statusEl.appendChild(document.createTextNode(pack.copied || "Скопировано"));
    if (phrase) phrase.focus();
    window.clearTimeout(timer);
    timer = window.setTimeout(function () {
      statusEl.textContent = "";
      statusEl.className = "copy-status";
    }, 2000);
  }

  function showFail() {
    selectCode();
    if (!statusEl) return;
    statusEl.className = "copy-status copy-fail";
    statusEl.textContent = pack.copy_failed || "Не удалось скопировать. Код выделен — скопируйте его вручную.";
  }

  function fallbackCopy(text) {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.top = "0";
    area.style.left = "0";
    area.style.width = "2em";
    area.style.height = "2em";
    area.style.padding = "0";
    area.style.border = "0";
    area.style.outline = "none";
    area.style.boxShadow = "none";
    area.style.background = "transparent";
    area.style.fontSize = "16px";
    document.body.appendChild(area);
    area.focus();
    area.select();
    area.setSelectionRange(0, text.length);
    let ok = false;
    try { ok = document.execCommand("copy") === true; } catch (err) { ok = false; }
    document.body.removeChild(area);
    return ok;
  }

  if (copyBtn && codeEl) {
    copyBtn.addEventListener("click", function () {
      const text = (codeEl.textContent || "").trim();
      if (!text) {
        showFail();
        return;
      }
      const clipboard = navigator.clipboard;
      const secure = window.isSecureContext && clipboard && typeof clipboard.writeText === "function";
      if (secure) {
        clipboard.writeText(text).then(showCopied, function () {
          if (fallbackCopy(text)) showCopied();
          else showFail();
        });
        return;
      }
      if (fallbackCopy(text)) showCopied();
      else showFail();
    });
  }

  const preview = document.getElementById("preview-open");
  const dialog = document.getElementById("label-zoom");
  if (preview && dialog && typeof dialog.showModal === "function") {
    preview.addEventListener("click", function () { dialog.showModal(); });
    dialog.addEventListener("click", function (ev) {
      if (ev.target === dialog) dialog.close();
    });
  }
})();
