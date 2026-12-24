/* Integra Print Studio shell. Russian UI. Physical print only in production mode. */
(function () {
  const screen = document.getElementById("screen");
  const offline = document.getElementById("offline");
  let draftTimer = 0;
  let currentDoc = null;
  let currentId = "";
  let currentRevision = null;
  let mode = "file";

  const THEMES = ["system", "light", "dark"];
  const THEME_LABEL = { system: "Как в системе", light: "Светлая", dark: "Тёмная" };

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("integra-theme", theme);
    const button = document.getElementById("theme-btn");
    if (button) button.textContent = THEME_LABEL[theme] || "Тема";
  }

  applyTheme(localStorage.getItem("integra-theme") || "system");
  document.getElementById("theme-btn").onclick = () => {
    const current = document.documentElement.dataset.theme || "system";
    applyTheme(THEMES[(THEMES.indexOf(current) + 1) % THEMES.length]);
  };
  document.getElementById("settings-btn").onclick = () => { location.hash = "#/settings"; };

  function paintChips(data) {
    const roll = document.getElementById("roll-chip");
    const printer = document.getElementById("printer-chip");
    if (!data || !roll || !printer) return;
    roll.textContent = data.roll.title;
    printer.textContent = (data.printer && data.printer.label) || "Нет связи с принтером";
    printer.title = data.printer.message;
  }
  document.querySelectorAll("[data-go]").forEach((button) => {
    button.addEventListener("click", () => { location.hash = "#/" + button.dataset.go; });
  });
  window.addEventListener("hashchange", () => render().catch(fail));
  window.addEventListener("offline", () => { offline.hidden = false; });
  window.addEventListener("online", () => { offline.hidden = true; });
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/static/sw.js").catch(() => {});

  async function api(path, options) {
    const response = await fetch(path, options);
    if (response.status === 401) throw new Error("auth");
    const type = response.headers.get("content-type") || "";
    const body = type.includes("json") ? await response.json() : await response.blob();
    if (!response.ok) {
      const error = new Error((body && body.error) || "Ошибка " + response.status);
      error.payload = body;
      error.status = response.status;
      throw error;
    }
    return body;
  }

  function fail(error) {
    if (!error || error.message === "auth") return;
    offline.hidden = navigator.onLine;
    screen.insertAdjacentHTML("afterbegin", `<p class="stop">${escapeHtml(error.message || "Не удалось выполнить действие.")}</p>`);
  }

  function statusText(status) {
    const fileOnly = { accepted_file: "Принято в файл", transferred_file: "Передано в файл" };
    const common = {
      PREPARED: "Подготовлено",
      prepared: "Подготовлено",
      PREVIEW_READY: "Предпросмотр готов",
      AWAITING_CONFIRMATION: "Ждёт подтверждения",
      QUEUED: "В очереди",
      PROCESSING: "Печатается",
      SENT_TO_PRINTER: "Передано в очередь",
      PHYSICAL_CONFIRMATION_PENDING: "Ждёт проверки листа",
      OWNER_VERIFIED: "Подтверждено владельцем",
      FAILED: "Ошибка",
      CANCELLED: "Отменено",
      error: "Ошибка",
      owner_verified: "Подтверждено владельцем"
    };
    if (mode !== "cups" && fileOnly[status]) return fileOnly[status];
    return common[status] || (mode === "cups" ? "Статус не подтверждён" : (status || ""));
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
  }

  function route() {
    const raw = (location.hash || "#/home").replace(/^#\/?/, "");
    const [name, query] = raw.split("?");
    return { name: name || "home", query: new URLSearchParams(query || "") };
  }

  function go(name) { location.hash = "#/" + name; }

  async function render() {
    if (draftTimer) { clearInterval(draftTimer); draftTimer = 0; }
    if (window.IntegraEditor) window.IntegraEditor.unmount();
    const { name, query } = route();
    screen.className = name === "editor" ? "editor-host" : "screen";
    document.body.classList.toggle("editor-mode", name === "editor");
    document.querySelectorAll(".bottom-nav button").forEach((button) => {
      button.setAttribute("aria-current", button.dataset.go === name ? "page" : "false");
    });
    if (name === "home") return home();
    if (name === "templates") return templates(query);
    if (name === "create") return create(query);
    if (name === "editor") return editor(query);
    if (name === "fill") return fill(query);
    if (name === "batch") return batch(query);
    if (name === "file") return filePrint();
    if (name === "assistant") return assistant(query);
    if (name === "service") return service();
    if (name === "history") return history();
    if (name === "settings") return settings();
    return home();
  }

  function thumbCard(item) {
    const wide = item.media_id === "THERMO-ECO-100x50";
    const format = wide ? "100×50" : "75×120";
    return `<button class="thumb-card card" data-fill="${item.id}">
      <img alt="${item.empty ? "Пустой макет" : "Миниатюра макета"}" src="/api/templates/${item.id}/thumb" style="aspect-ratio:${wide ? "2 / 1" : "5 / 8"}">
      <span><strong>${escapeHtml(item.name)}</strong><span class="muted">${item.empty ? "Пустой макет" : format}</span><span class="muted">${escapeHtml(item.updated_at || "")}</span></span>
    </button>`;
  }

  async function home() {
    const data = await api("/api/home");
    paintChips(data);
    const view = localStorage.getItem("integra-home-view") || "tile";
    mode = data.mode || mode;
    const cards = (list, empty) => (list || []).length ? `<div class="board ${view}">${list.map(thumbCard).join("")}</div>` : `<p class="muted">${empty}</p>`;
    screen.innerHTML = `<section>
        <p class="muted">${escapeHtml(data.printer.message)} ${escapeHtml(data.queue.message)}</p>
        <div class="launch">
          <button type="button" class="primary" id="act-create"><span>Новая этикетка</span><span class="muted">Пустой макет выбранного рулона</span></button>
          <button type="button" id="act-open"><span>Общие шаблоны</span></button>
          <button type="button" id="act-file"><span>Печать документа</span></button>
          <button type="button" id="act-batch"><span>Массовая печать</span></button>
          <button type="button" id="act-assistant"><span>Помощник</span></button>
        </div>
        <div class="tabs"><button type="button" id="view-tile">Плитка</button><button type="button" id="view-list">Список</button><button type="button" id="to-service">Обслуживание</button></div>
        <h2>Избранное</h2>${cards(data.favorites, "Избранных шаблонов нет. Откройте библиотеку и отметьте нужный шаблон.")}
        <h2>Недавние шаблоны</h2>${cards(data.recent_templates, "Недавних шаблонов нет. Создайте этикетку или откройте библиотеку.")}
        <h2>Последние задания</h2>
        ${(data.recent_jobs || []).map((job) => `<p>${escapeHtml(job.created_at)} · ${escapeHtml(job.template_name || "без названия")} · ${escapeHtml(statusText(job.status))}</p>`).join("") || `<p class="muted">${mode === "cups" ? "Заданий ещё нет." : "Заданий ещё нет. Подготовка файла появится здесь. Физической печати из студии нет."}</p>`}
      </section>`;
    screen.querySelector("#view-tile").onclick = () => { localStorage.setItem("integra-home-view", "tile"); home(); };
    screen.querySelector("#view-list").onclick = () => { localStorage.setItem("integra-home-view", "list"); home(); };
    screen.querySelector("#act-create").onclick = () => go("create");
    screen.querySelector("#act-open").onclick = () => go("templates");
    screen.querySelector("#act-file").onclick = () => go("file");
    screen.querySelector("#act-batch").onclick = () => go("batch");
    screen.querySelector("#act-assistant").onclick = () => go("assistant");
    screen.querySelector("#to-service").onclick = () => go("service");
    screen.querySelectorAll("[data-fill]").forEach((button) => { button.onclick = () => go("fill?id=" + button.dataset.fill); });
  }

  async function templates(query) {
    const trash = query.get("trash") === "1";
    const shelf = query.get("shelf") === "archive" ? "archive" : "work";
    const data = await api("/api/templates?" + (trash ? "trash=1&" : "") + "shelf=" + shelf);
    screen.innerHTML = `<div class="tabs">
      <input id="q" placeholder="Поиск" value="${escapeHtml(query.get("q") || "")}">
      <select id="size"><option value="">Все размеры</option><option value="THERMO-ECO-100x50">100×50</option><option value="THERMO-ECO-75x120">75×120</option></select>
      <button type="button" id="trash">${trash ? "К шаблонам" : "Корзина"}</button>
      <button type="button" id="archive">${shelf === "archive" ? "К рабочим" : "Пустые и демонстрационные"}</button>
      <button type="button" id="import">Импорт</button>
      <input id="import-file" type="file" accept=".json,.zip" hidden>
    </div><div id="list" class="rail"></div>`;
    const size = screen.querySelector("#size");
    size.value = query.get("size") || "";
    const draw = () => {
      const q = screen.querySelector("#q").value.trim().toLowerCase();
      const rows = data.templates.filter((item) => (!q || (item.name || "").toLowerCase().includes(q)) && (!size.value || item.media_id === size.value));
      screen.querySelector("#list").innerHTML = rows.map((item) => `<article class="card">
        <img alt="${item.empty ? "Пустой макет" : "Миниатюра макета"}" src="/api/templates/${item.id}/thumb">
        <strong>${escapeHtml(item.name)}</strong>${item.empty ? `<span class="muted">Пустой макет</span>` : ""}
        <span class="muted">${escapeHtml(item.updated_by || item.created_by || "")}</span>
        <button type="button" data-fill="${item.id}">Заполнить и напечатать</button>
        <button type="button" data-edit="${item.id}">Изменить дизайн</button>
        <button type="button" data-fav="${item.id}">${item.favorite ? "Убрать из избранного" : "В избранное"}</button>
        <button type="button" data-copy="${item.id}">Дублировать</button>
        ${trash ? `<button type="button" data-restore="${item.id}">Восстановить</button>` : `<button type="button" data-del="${item.id}">В корзину</button>`}
        <a href="/api/templates/${item.id}/export">Экспорт</a>
      </article>`).join("") || `<p class="muted">Ничего не найдено.</p>`;
      screen.querySelectorAll("[data-fill]").forEach((button) => { button.onclick = () => go("fill?id=" + button.dataset.fill); });
      screen.querySelectorAll("[data-edit]").forEach((button) => { button.onclick = () => go("editor?id=" + button.dataset.edit); });
      screen.querySelectorAll("[data-fav]").forEach((button) => { button.onclick = async () => { await api("/api/templates/" + button.dataset.fav + "/favorite", { method: "POST" }); render(); }; });
      screen.querySelectorAll("[data-copy]").forEach((button) => { button.onclick = async () => { const saved = await api("/api/templates/" + button.dataset.copy + "/copy", { method: "POST" }); go("editor?id=" + saved.template.id); }; });
      screen.querySelectorAll("[data-del]").forEach((button) => { button.onclick = async () => { if (!confirm("Переместить шаблон в корзину?")) return; await api("/api/templates/" + button.dataset.del, { method: "DELETE" }); render(); }; });
      screen.querySelectorAll("[data-restore]").forEach((button) => { button.onclick = async () => { await api("/api/templates/" + button.dataset.restore + "/restore", { method: "POST" }); render(); }; });
    };
    screen.querySelector("#q").oninput = draw;
    size.onchange = draw;
    screen.querySelector("#trash").onclick = () => go(trash ? "templates" : "templates?trash=1");
    screen.querySelector("#archive").onclick = () => go(shelf === "archive" ? "templates" : "templates?shelf=archive");
    screen.querySelector("#import").onclick = () => screen.querySelector("#import-file").click();
    screen.querySelector("#import-file").onchange = async (event) => {
      const body = new FormData();
      body.append("file", event.target.files[0]);
      const saved = await api("/api/templates/import", { method: "POST", body });
      go("editor?id=" + saved.template.id);
    };
    draw();
  }

  async function create() {
    screen.innerHTML = `<h1>Новая этикетка</h1>
      <p>Размер берётся из записанного рулона. Другой размер можно открыть, но подготовка заблокируется, пока рулон не совпадёт.</p>
      <div class="actions">
        <button type="button" data-media="THERMO-ECO-75x120">Термо ЭКО 75×120 мм</button>
        <button type="button" data-media="THERMO-ECO-100x50">Термо ЭКО 100×50 мм</button>
      </div>`;
    const formats = await api("/api/formats");
    screen.querySelectorAll("[data-media]").forEach((button) => {
      if (button.dataset.media === formats.recorded_roll) button.classList.add("primary");
      button.onclick = async () => {
        const blank = blankDocument(button.dataset.media);
        const saved = await api("/api/templates", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ document: blank }) });
        go("editor?id=" + saved.template.id);
      };
    });
  }

  function blankDocument(media) {
    const wide = media === "THERMO-ECO-100x50";
    return {
      format: "layout-1", name: "Новая этикетка", media_id: media, category: "пусто",
      width_mm: wide ? 100 : 75, height_mm: wide ? 50 : 120, variables: [], objects: []
    };
  }

  async function loadTemplate(id) {
    const item = await api("/api/templates/" + id);
    currentId = item.id;
    currentRevision = item.revision;
    currentDoc = item.document;
    let draft = null;
    try {
      const saved = JSON.parse(localStorage.getItem("integra-draft-" + id) || "null");
      if (saved && saved.document) draft = { document: saved.document, updated_at: new Date(saved.at).toLocaleString("ru-RU") };
    } catch (error) {
      draft = null;
    }
    return { item, draft };
  }

  async function editor(query) {
    const id = query.get("id");
    if (!id) { go("create"); return; }
    const loaded = await loadTemplate(id);
    if (loaded.draft && loaded.draft.document && confirm("Есть несохранённый черновик от " + loaded.draft.updated_at + ". Открыть его?")) {
      currentDoc = loaded.draft.document;
    }
    screen.innerHTML = `<div id="editor"></div><div id="preview"></div>`;
    window.IntegraEditor.mount(screen.querySelector("#editor"), currentDoc, {
      onDirty: (doc) => { currentDoc = doc; },
      onSave: () => saveCurrent(false),
      onPrepare: () => prepareCurrent(),
      onPreview: () => showPreview()
    });
    draftTimer = setInterval(() => saveDraft(), 4000);
    window.addEventListener("pagehide", saveDraft, { once: true });
  }

  async function saveDraft() {
    if (!currentDoc) return;
    const key = "integra-draft-" + (currentId || "new");
    try {
      localStorage.setItem(key, JSON.stringify({ document: currentDoc, at: Date.now() }));
    } catch (error) {
      offline.hidden = false;
    }
  }

  async function saveCurrent(asNew) {
    const name = prompt("Название шаблона", currentDoc.name || "Этикетка");
    if (!name) return;
    currentDoc.name = name;
    const body = JSON.stringify({ document: currentDoc, revision: asNew ? undefined : currentRevision });
    try {
      const saved = await api(asNew || !currentId ? "/api/templates" : "/api/templates/" + currentId, {
        method: asNew || !currentId ? "POST" : "PUT",
        headers: { "Content-Type": "application/json" },
        body
      });
      currentId = saved.template.id;
      currentRevision = saved.template.revision;
      alert("Шаблон сохранён. Он общий.");
    } catch (error) {
      if (error.status === 409) alert(error.message);
      else fail(error);
    }
  }

  async function showPreview(data) {
    const report = await api("/api/render", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ document: currentDoc, data: data || {} }) });
    const host = screen.querySelector("#preview") || screen;
    const node = document.createElement("div");
    node.className = "preview-panel";
    const machine = /^(bounds|code|image|overflow):[a-z0-9]+$|^collision$/i;
    const warnings = (report.warnings || []).concat(report.errors || []).concat(report.validation || []).filter((item) => !machine.test(item));
    const layout = report.layout_ok
      ? `<p class="ok">Макет корректен. Его можно редактировать.</p>`
      : `<p class="warn">В макете есть ошибки. Печать заблокирована, правка доступна.</p>${warnings.length ? `<p class="warn">${warnings.map(escapeHtml).join("<br>")}</p>` : ""}`;
    let ready = "";
    if (report.print_block === "roll" || report.roll_match === false) {
      ready = `<p class="warn">Печать заблокирована: рулон и макет разного размера.</p>
        <p>Установленный формат: ${escapeHtml(report.roll_title || report.roll || "")}.</p>
        <p>Формат документа: ${escapeHtml(report.media_title || report.media_id || "")}.</p>
        <p>Редактирование доступно. Запишите рулон этого размера или откройте макет под установленный рулон.</p>`;
    } else if (report.empty) {
      ready = `<p class="warn">Макет пустой. Печать заблокирована, пока на этикетке нет содержимого.</p>`;
    } else if (report.print_ready) {
      ready = `<p class="ok">${mode === "cups" ? "К печати готов. Бумага выйдет только после отдельного подтверждения." : "Проверка макета не нашла блокирующих ошибок. Это файловый режим, на принтер ничего не уйдёт."}</p>`;
    }
    node.innerHTML = `${layout}${ready}<img alt="Серверный растр" src="data:image/png;base64,${report.png}">`;
    host.prepend(node);
    return report;
  }

  async function prepareCurrent(data) {
    const report = await showPreview(data);
    if (report.empty || report.print_block === "empty") { alert("Макет пустой. Печать заблокирована."); return; }
    if (!report.roll_match) return;
    if (!report.layout_ok || (report.errors || []).length) { alert("Сначала исправьте ошибки макета. Подготовка остановлена."); return; }
    const ask = mode === "cups" ? "Сколько экземпляров подготовить для TSC TE200?" : "Сколько экземпляров подготовить в файловую очередь?";
    const copies = Math.max(1, Math.min(50, Number(prompt(ask, "1")) || 0));
    if (!copies) return;
    const sure = mode === "cups"
      ? "Подготовить " + copies + " шт. На принтер они уйдут только после следующего подтверждения."
      : "Подготовить " + copies + " файл(ов)? На принтер ничего не уйдёт.";
    if (!confirm(sure)) return;
    const clientKey = (window.crypto && crypto.randomUUID ? crypto.randomUUID() : "k" + Date.now());
    const body = JSON.stringify({ document: currentDoc, data: data || {}, copies, template_id: currentId, client_key: clientKey });
    const send = () => api("/api/prepare", { method: "POST", headers: { "Content-Type": "application/json" }, body });
    try {
      let result;
      try {
        result = await send();
      } catch (error) {
        result = await send();
      }
      if (mode === "cups" && result.print_token) {
        if (!confirm("Печатать подготовленное задание на TSC TE200?")) { alert(result.note || "Задание подготовлено и не отправлено."); return; }
        const printed = await api("/api/print", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token: result.print_token, phrase: "ПЕЧАТАТЬ" }) });
        alert(printed.note || "Задание передано в очередь. Выход бумаги ещё не подтверждён.");
        return;
      }
      alert(result.note || "Файл подготовлен. Физической печати не было.");
    } catch (error) {
      alert(error.message);
    }
  }

  const FIELD_TITLES = { name: "Название", sku: "Артикул", barcode: "Штрихкод", qr: "QR", price: "Цена", qty: "Количество" };

  function fieldTitle(key, title) {
    if (title && title !== key) return title;
    return FIELD_TITLES[key] || title || key;
  }

  function variableList(doc) {
    const map = new Map();
    (doc.variables || []).forEach((item) => map.set(item.key, item));
    const text = JSON.stringify(doc.objects || []);
    const re = /\{\{\s*([A-Za-z0-9_]+)\s*\}\}/g;
    let match;
    while ((match = re.exec(text))) {
      if (!map.has(match[1])) map.set(match[1], { key: match[1], title: fieldTitle(match[1], match[1]), type: "text", required: false, default: "" });
    }
    return [...map.values()];
  }

  async function fill(query) {
    const id = query.get("id");
    if (!id) { go("templates"); return; }
    const loaded = await loadTemplate(id);
    const vars = variableList(currentDoc);
    screen.innerHTML = `<h1>${escapeHtml(currentDoc.name)}</h1>
      <p>Режим заполнения. Дизайн не меняется.</p>
      <p><button type="button" id="to-design">Изменить дизайн</button></p>
      <form id="fill-form"></form>
      <p><button type="button" id="scan">Сканировать камерой</button> <span class="muted" id="scan-note"></span></p>
      <label>Экземпляры<input id="copies" type="number" min="1" max="50" value="1"></label>
      <p><button type="button" class="primary" id="do-preview">Показать результат</button> <button type="button" id="do-prepare">Подготовить</button></p>
      <div id="preview"></div>`;
    const form = screen.querySelector("#fill-form");
    vars.forEach((item) => {
      form.insertAdjacentHTML("beforeend", `<label>${escapeHtml(fieldTitle(item.key, item.title))}${item.required ? " *" : ""}<input name="${escapeHtml(item.key)}" value="${escapeHtml(item.default || "")}" ${item.required ? "required" : ""}></label>`);
    });
    if (!vars.length) form.insertAdjacentHTML("beforeend", `<p class="muted">В этом шаблоне нет переменных. Можно сразу подготовить его как есть.</p>`);
    const values = () => Object.fromEntries(new FormData(form).entries());
    screen.querySelector("#to-design").onclick = () => go("editor?id=" + id);
    screen.querySelector("#do-preview").onclick = () => showPreview(values());
    screen.querySelector("#do-prepare").onclick = () => prepareCurrent(values());
    const note = screen.querySelector("#scan-note");
    if (!window.isSecureContext || !("BarcodeDetector" in window)) {
      note.textContent = "Камера для кодов доступна только в защищённом контексте. Здесь можно ввести значение вручную.";
      screen.querySelector("#scan").disabled = true;
    } else {
      screen.querySelector("#scan").onclick = () => scanInto(form);
    }
  }

  async function scanInto(form) {
    const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
    const video = document.createElement("video");
    video.autoplay = true;
    video.srcObject = stream;
    screen.prepend(video);
    const detector = new BarcodeDetector({ formats: ["qr_code", "code_128", "ean_13", "code_39"] });
    const timer = setInterval(async () => {
      const codes = await detector.detect(video);
      if (!codes.length) return;
      clearInterval(timer);
      stream.getTracks().forEach((track) => track.stop());
      video.remove();
      const input = form.querySelector("input");
      if (input) input.value = codes[0].rawValue;
    }, 400);
  }

  async function batch(query) {
    const templatesData = await api("/api/templates");
    const picked = query.get("id") || "";
    screen.innerHTML = `<h1>Массовая печать</h1>
      <label>Шаблон<select id="tpl">${templatesData.templates.map((item) => `<option value="${item.id}" ${item.id === picked ? "selected" : ""}>${escapeHtml(item.name)}</option>`).join("")}</select></label>
      <p><a href="/api/samples/etiketki.csv">Образец CSV</a> · <a href="/api/samples/etiketki.xlsx">Образец Excel</a> · <a href="/api/samples/etiketki-10.csv">10</a> · <a href="/api/samples/etiketki-100.csv">100</a> · <a href="/api/samples/etiketki-1000.csv">1000</a></p>
      <div class="drop" id="drop">Перетащите CSV или XLSX либо выберите файл<input id="table" type="file" accept=".csv,.xlsx"></div>
      <div id="map"></div>
      <h2>Последовательные номера</h2>
      <div class="inline"><input id="prefix" placeholder="Префикс" value="SN-"><input id="start" type="number" value="1"><input id="step" type="number" value="1"><input id="count" type="number" value="5"><button type="button" id="seq">Собрать номера</button></div>
      <div id="seq-out"></div>`;
    const drop = screen.querySelector("#drop");
    drop.ondragover = (event) => event.preventDefault();
    drop.ondrop = (event) => { event.preventDefault(); inspect(event.dataTransfer.files[0]); };
    screen.querySelector("#table").onchange = (event) => inspect(event.target.files[0]);
    screen.querySelector("#seq").onclick = async () => {
      const rows = await api("/api/sequence", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prefix: screen.querySelector("#prefix").value, start: Number(screen.querySelector("#start").value), step: Number(screen.querySelector("#step").value), count: Number(screen.querySelector("#count").value) }) });
      screen.querySelector("#seq-out").textContent = rows.rows.map((row) => row.serial_number).join(", ") + ". Эти номера не напечатаны.";
    };

    async function inspect(file) {
      if (!file) return;
      const body = new FormData();
      body.append("file", file);
      const table = await api("/api/batch/inspect", { method: "POST", body });
      const item = await api("/api/templates/" + screen.querySelector("#tpl").value);
      currentDoc = item.document;
      currentId = item.id;
      const suggested = Object.values(table.suggestion).filter((key) => key && key !== "copies");
      const keys = [...new Set(variableList(item.document).map((variable) => variable.key).concat(suggested))];
      const host = screen.querySelector("#map");
      host.innerHTML = `<p>${table.warnings.map(escapeHtml).join(" ")}</p>
        ${table.headers.map((header, index) => `<label>${escapeHtml(header)}<select data-col="${index}"><option value="">Не использовать</option><option value="copies" ${table.suggestion[String(index)] === "copies" ? "selected" : ""}>Экземпляры</option>${keys.map((key) => `<option value="${key}" ${table.suggestion[String(index)] === key ? "selected" : ""}>${escapeHtml(fieldTitle(key, key))}</option>`).join("")}</select></label>`).join("")}
        <div id="grid"></div>
        <p id="total"></p>
        <button type="button" class="primary" id="send">Подтвердить и подготовить</button>`;
      const mapping = () => [...host.querySelectorAll("[data-col]")].map((select) => ({ index: Number(select.dataset.col), key: select.value }));
      const paint = () => {
        const map = mapping();
        const copiesCol = map.find((item) => item.key === "copies");
        const copiesOf = (row) => {
          if (!copiesCol) return 1;
          const raw = parseInt(String(row[copiesCol.index] || "").replace(/\s/g, ""), 10);
          return Number.isFinite(raw) && raw > 0 ? Math.min(50, raw) : 1;
        };
        host.querySelector("#grid").innerHTML = `<table><thead><tr><th></th><th>Экз.</th>${table.headers.map((header) => `<th>${escapeHtml(header)}</th>`).join("")}</tr></thead><tbody>
          ${table.rows.map((row, index) => `<tr><td><input type="checkbox" data-row="${index}" checked></td><td><input data-copies="${index}" type="number" min="1" value="${copiesOf(row)}"></td>${row.map((cell) => `<td>${escapeHtml(cell)}</td>`).join("")}</tr>`).join("")}
        </tbody></table>`;
        const count = () => [...host.querySelectorAll("[data-row]")].filter((box) => box.checked).reduce((sum, box) => sum + Number(host.querySelector(`[data-copies="${box.dataset.row}"]`).value || 1), 0);
        host.querySelector("#total").textContent = "Будет подготовлено этикеток: " + count() + ". На принтер ничего не уйдёт.";
        host.querySelector("#send").onclick = async () => {
          const rows = table.rows.map((row, index) => {
            const data = {};
            map.forEach((itemMap) => { if (itemMap.key && itemMap.key !== "copies") data[itemMap.key] = row[itemMap.index] || ""; });
            return { row: index + 2, selected: host.querySelector(`[data-row="${index}"]`).checked, copies: Number(host.querySelector(`[data-copies="${index}"]`).value || 1), data };
          });
          const total = rows.filter((row) => row.selected).reduce((sum, row) => sum + row.copies, 0);
          if (!confirm("Подготовить " + total + " этикеток в файловую очередь?")) return;
          const result = await api("/api/batch/prepare", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ document: currentDoc, template_id: currentId, confirm: true, rows }) });
          alert("Подготовлено файлов: " + result.jobs.length + ". Физической печати не было.");
        };
      };
      host.querySelectorAll("select").forEach((select) => { select.onchange = paint; });
      paint();
    }
  }

  async function filePrint() {
    const formats = await api("/api/formats");
    screen.innerHTML = `<h1>Напечатать файл</h1>
      <p>После загрузки ничего не печатается. Сначала посмотрите чёрно-белый результат.</p>
      <label>Размер<select id="media">${formats.formats.map((item) => `<option value="${item.id}" ${item.id === formats.recorded_roll ? "selected" : ""}>${escapeHtml(item.short_ru || item.id)}</option>`).join("")}</select></label>
      <label>Страница PDF<input id="page" type="number" min="1" value="1"></label>
      <label>Поворот<select id="rotate"><option value="0">0°</option><option value="90">90°</option><option value="180">180°</option><option value="270">270°</option></select></label>
      <label>Масштаб<select id="fit"><option value="contain">Вписать</option><option value="cover">Заполнить</option><option value="actual">Реальный размер</option></select></label>
      <label>Экземпляры<input id="copies" type="number" min="1" max="50" value="1"></label>
      <div class="drop" id="drop">PDF, PNG, JPG или WebP<input id="file" type="file" accept=".pdf,image/png,image/jpeg,image/webp"></div>
      <div id="preview"></div>`;
    let token = "";
    const send = async (file) => {
      const body = new FormData();
      body.append("file", file);
      body.append("media_id", screen.querySelector("#media").value);
      body.append("page", screen.querySelector("#page").value);
      body.append("rotate", screen.querySelector("#rotate").value);
      body.append("fit", screen.querySelector("#fit").value);
      const result = await api("/api/files/preview", { method: "POST", body });
      token = result.token;
      screen.querySelector("#preview").innerHTML = `${(result.warnings || []).map((item) => `<p class="warn">${escapeHtml(item)}</p>`).join("")}
        <img alt="Растр файла" src="data:image/png;base64,${result.png}">
        <p><button type="button" id="confirm" class="primary">Подготовить файл</button></p>`;
      screen.querySelector("#confirm").onclick = async () => {
        if (!confirm("Подготовить файл в очередь? На принтер он не уйдёт.")) return;
        const prepared = await api("/api/files/prepare", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token, confirm: true, copies: Number(screen.querySelector("#copies").value || 1) }) });
        alert(prepared.note || "Файл подготовлен.");
      };
    };
    const drop = screen.querySelector("#drop");
    drop.ondragover = (event) => event.preventDefault();
    drop.ondrop = (event) => { event.preventDefault(); if (event.dataTransfer.files[0]) send(event.dataTransfer.files[0]); };
    screen.querySelector("#file").onchange = (event) => { if (event.target.files[0]) send(event.target.files[0]); };
  }

  async function assistant() {
    screen.innerHTML = `<h1>Помощник</h1>
      <p>Помощник предлагает макет. Он не отправляет задание на принтер и не пишет команды принтера.</p>
      <p id="assistant-status" class="muted">Статус помощника проверяется.</p>
      <div class="actions">
        <button type="button" data-prompt="Создай этикетку 100×50 для кабеля HDMI длиной 2 метра, артикул HDMI-2M. Название сверху, штрихкод снизу.">Кабель HDMI</button>
        <button type="button" data-prompt="Размести название по центру и QR.">Название и QR</button>
      </div>
      <label>Запрос<textarea id="prompt" rows="4"></textarea></label>
      <button type="button" class="primary" id="ask">Предложить макет</button>
      <div id="out"></div>`;
    api("/api/assistant/status").then((status) => { const node = screen.querySelector("#assistant-status"); if (node) node.textContent = status.label; }).catch(() => {});
    screen.querySelectorAll("[data-prompt]").forEach((button) => { button.onclick = () => { screen.querySelector("#prompt").value = button.dataset.prompt; }; });
    screen.querySelector("#ask").onclick = async () => {
      const result = await api("/api/assistant", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt: screen.querySelector("#prompt").value, document: currentDoc }) });
      const proposal = result.document;
      const report = await api("/api/render", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ document: proposal }) });
      const source = result.source === "model"
        ? "настроенная модель. На принтер не отправлено."
        : (result.model_error ? "правила студии после отказа модели. Это не принятый ответ модели." : "правила студии, модель не вызывалась.");
      screen.querySelector("#out").innerHTML = `<p>${escapeHtml(result.note || "")}</p>
        <p class="muted">Источник: ${source}</p>
        <img alt="Предложение" src="data:image/png;base64,${report.png}">
        <p><button type="button" class="primary" id="apply">Принять и открыть</button> <button type="button" id="discard">Отменить</button></p>`;
      screen.querySelector("#discard").onclick = () => { screen.querySelector("#out").innerHTML = "<p>Предложение отменено. Текущий макет не изменён.</p>"; };
      screen.querySelector("#apply").onclick = async () => {
        currentDoc = proposal;
        const saved = await api("/api/templates", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ document: currentDoc }) });
        go("editor?id=" + saved.template.id);
      };
    };
  }

  async function service() {
    const formats = await api("/api/formats");
    const diag = await api("/api/diagnostics");
    const stand = diag.transport !== "cups";
    screen.innerHTML = `<h1>Принтер</h1>
      ${stand ? `<p class="warn">Тестовая версия не связана с принтером. Калибровка, подача и тест здесь выключены.</p>` : `<p>${escapeHtml((diag.printer && diag.printer.message) || "")}</p><p>${escapeHtml((diag.canon && diag.canon.message) || "")}</p>`}
      <p>Записанный рулон: <strong data-recorded-roll>${escapeHtml(formats.recorded_roll)}</strong></p>
      <label>Сменить запись рулона<select id="roll">${formats.formats.map((item) => `<option value="${item.id}" ${item.id === formats.recorded_roll ? "selected" : ""}>${escapeHtml(item.short_ru || item.id)}</option>`).join("")}</select></label>
      <button type="button" id="save-roll">Записать рулон</button>
      <h2>Очередь файлов</h2>
      <label>Фраза<input id="phrase" placeholder="ПРИОСТАНОВИТЬ"></label>
      <div class="inline"><button type="button" id="pause">Приостановить</button><button type="button" id="resume">Возобновить</button></div>
      <h2>Обслуживание</h2>
      <div class="inline"><button type="button" data-act="calibrate">Калибровка</button><button type="button" data-act="feed">Подать одну этикетку</button><button type="button" data-act="test">Тестовая печать</button></div>
      <p id="service-note" class="muted"></p>
      <details><summary>Диагностика</summary><pre id="diag"></pre></details>`;
    screen.querySelector("#diag").textContent = JSON.stringify(diag, null, 2);
    screen.querySelector("#save-roll").onclick = async () => {
      try {
        const result = await api("/api/roll", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ media_id: screen.querySelector("#roll").value }) });
        const fresh = await api("/api/formats");
        const shown = screen.querySelector("[data-recorded-roll]");
        if (shown) shown.textContent = fresh.recorded_roll;
        screen.querySelector("#service-note").textContent = result.note + " Сейчас записан " + fresh.recorded_roll + ".";
      } catch (error) {
        fail(error);
      }
    };
    screen.querySelector("#pause").onclick = () => queue("pause", "ПРИОСТАНОВИТЬ");
    screen.querySelector("#resume").onclick = () => queue("resume", "ВОЗОБНОВИТЬ ПЕЧАТЬ");
    async function queue(action, expected) {
      const phrase = screen.querySelector("#phrase").value;
      if (phrase !== expected) { screen.querySelector("#service-note").textContent = "Введите фразу «" + expected + "»."; return; }
      const result = await api("/api/queue", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action, phrase }) });
      screen.querySelector("#service-note").textContent = result.paused ? "Файловая очередь на паузе. Принтер не трогали." : "Файловая очередь продолжается. Принтер не трогали.";
    }
    screen.querySelectorAll("[data-act]").forEach((button) => {
      button.onclick = async () => {
        try {
          await api("/api/maintenance", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action: button.dataset.act }) });
        } catch (error) {
          screen.querySelector("#service-note").textContent = error.message;
        }
      };
    });
  }

  async function history() {
    const [jobs, stats] = await Promise.all([api("/api/jobs"), api("/api/stats")]);
    screen.innerHTML = `<h1>История</h1>
      <div class="stats">
        <div class="stat"><strong>${stats.jobs}</strong><div>Заданий</div></div>
        <div class="stat"><strong>${stats.mode === "cups" ? stats.jobs : stats.labels_accepted_file}</strong><div>${stats.mode === "cups" ? "Подготовлено" : "Принято в файл"}</div></div>
        <div class="stat"><strong>${stats.labels_owner_confirmed}</strong><div>Подтверждено владельцем</div></div>
        <div class="stat"><strong>${stats.errors}</strong><div>Ошибок</div></div>
      </div>
      <p class="muted">${escapeHtml(stats.note)} Время: ${escapeHtml(jobs.zone)}.</p>
      <label>Пользователь<input id="user-filter"></label>
      <label>Формат<select id="media-filter"><option value="">Все</option><option>THERMO-ECO-100x50</option><option>THERMO-ECO-75x120</option></select></label>
      <table id="jobs"><thead><tr><th>Время</th><th>Кто</th><th>Шаблон</th><th>Формат</th><th>Шт.</th><th>Статус</th><th></th></tr></thead><tbody></tbody></table>
      <p><button type="button" id="to-settings">Настройки</button></p>`;
    const paint = () => {
      const user = screen.querySelector("#user-filter").value.trim().toLowerCase();
      const media = screen.querySelector("#media-filter").value;
      const rows = jobs.jobs.filter((job) => (!user || (job.user || "").toLowerCase().includes(user)) && (!media || job.media_id === media));
      screen.querySelector("tbody").innerHTML = rows.map((job) => `<tr>
        <td>${escapeHtml(job.created_at)}</td><td>${escapeHtml(job.user)}</td><td>${escapeHtml(job.template_name)}</td>
        <td>${escapeHtml(job.media_id)}</td><td>${job.copies}</td><td>${escapeHtml(statusText(job.status))}</td>
        <td><button type="button" data-again="${job.id}">Подготовить повтор</button></td></tr>`).join("");
      screen.querySelectorAll("[data-again]").forEach((button) => {
        button.onclick = async () => {
          if (!confirm("Подготовить ещё один файл по этому заданию? Повтор сам не уйдёт на принтер.")) return;
          const result = await api("/api/jobs/" + button.dataset.again + "/again", { method: "POST" });
          alert(result.note || "Файл подготовлен.");
          render();
        };
      });
    };
    screen.querySelector("#user-filter").oninput = paint;
    screen.querySelector("#media-filter").onchange = paint;
    screen.querySelector("#to-settings").onclick = () => go("settings");
    paint();
  }

  async function settings() {
    screen.innerHTML = `<h1>Настройки</h1>
      <p class="muted">Шаблоны, изображения, история и записанный рулон общие. Тема и черновик остаются в этом браузере.</p>
      <h2>Тема</h2>
      <div class="inline"><button type="button" data-theme="light">Светлая</button><button type="button" data-theme="dark">Тёмная</button><button type="button" data-theme="system">Как в системе</button></div>
      <h2>Свой шрифт</h2>
      <input id="font" type="file" accept=".ttf,.otf">
      <p class="muted">Шрифт остаётся на этом компьютере и используется в макетах.</p>`;
    screen.querySelectorAll("[data-theme]").forEach((button) => { button.onclick = () => applyTheme(button.dataset.theme); });
    screen.querySelector("#font").onchange = async (event) => {
      const body = new FormData();
      body.append("file", event.target.files[0]);
      const result = await api("/api/fonts", { method: "POST", body });
      alert("Шрифт загружен: " + result.family);
    };
  }

  api("/api/diagnostics").then((diag) => { mode = diag.transport === "cups" ? "cups" : "file"; }).finally(() => {
    if (!location.hash) location.hash = "#/home";
    render().catch(fail);
  });
})();
