/* Integra Print Studio editor. SVG stage, 1 unit = 1 printer dot. The server raster stays the print master. */
(function () {
  const DOT = 8;
  const FONTS = ["PT Sans", "PT Serif", "Noto Sans", "Roboto", "Liberation Sans", "Liberation Serif", "Liberation Mono", "DejaVu Sans", "DejaVu Serif", "DejaVu Sans Mono"];
  const PREF_KEY = "integra-editor-prefs";

  let root = null;
  let doc = null;
  let hooks = {};
  let svg = null;
  let layer = null;
  let stage = null;
  let context = null;
  let side = null;
  let drawer = null;
  let ui = null;
  let prefs = {};
  let phoneSheet = "";
  let zoom = 1;
  let panX = 0;
  let panY = 0;
  let selected = new Set();
  let tool = "select";
  let space = false;
  let alt = false;
  let drag = null;
  let history = [];
  let future = [];
  let styleBrush = null;
  let stageSize = { w: 0, h: 0 };
  let stageObserver = null;
  let imageTimer = 0;

  function snapDot(mm) {
    return Math.round(Number(mm) * DOT) / DOT;
  }

  function pxFont(pt) {
    return Math.max(1, Math.round(Number(pt) * 203 / 72));
  }

  function uid() {
    return Math.random().toString(16).slice(2, 10);
  }

  function loadPrefs() {
    try { return JSON.parse(localStorage.getItem(PREF_KEY) || "{}"); } catch (error) { return {}; }
  }

  function savePrefs() {
    localStorage.setItem(PREF_KEY, JSON.stringify(prefs));
  }

  function defaults() {
    prefs = Object.assign({
      grid: true, rulers: true, guides: true, safe: true, bounds: true, distances: true, snap: true, phoneRulers: false,
      side: 280, drawer: true, sideOpen: true
    }, loadPrefs());
  }

  function mount(container, document, hookMap) {
    unmount();
    root = container;
    doc = document;
    hooks = hookMap || {};
    if (!Array.isArray(doc.guides)) doc.guides = [];
    defaults();
    selected = new Set();
    history = [];
    future = [];
    root.innerHTML = shell();
    svg = root.querySelector("#sheet");
    layer = root.querySelector("#layer");
    stage = root.querySelector(".stage");
    context = root.querySelector(".context");
    side = root.querySelector(".side");
    drawer = root.querySelector(".drawer");
    ui = {
      rail: root.querySelector(".tool-rail"),
      status: root.querySelector(".status"),
      handles: root.querySelector("#handles"),
      menu: root.querySelector("#menu")
    };
    bind();
    paintChrome();
    fit(true);
    paintObjects();
    paintSide();
  }

  function unmount() {
    if (!root) return;
    window.removeEventListener("keydown", onKey);
    window.removeEventListener("keyup", onKeyUp);
    window.removeEventListener("resize", onResize);
    if (stageObserver) { stageObserver.disconnect(); stageObserver = null; }
    root.innerHTML = "";
    root = null;
    doc = null;
  }

  function shell() {
    return `<div class="vps">
      <header class="phone-top">
        <button type="button" data-phone="back" aria-label="Назад">←</button>
        <strong class="phone-title"></strong>
        <button type="button" data-act="undo" aria-label="Отмена">${icon(ICONS.undo)}</button>
        <button type="button" data-act="redo" aria-label="Повтор">${icon(ICONS.redo)}</button>
        <button type="button" data-act="save">Сохранить</button>
        <button type="button" data-phone="more" aria-label="Меню">⋯</button>
      </header>
      <div class="context"></div>
      <div class="studio-body">
        <nav class="tool-rail" aria-label="Инструменты"></nav>
        <aside class="drawer"></aside>
        <div class="stage" id="stage">
          <div class="ruler ruler-x" title="Потяните или щёлкните, чтобы поставить горизонтальную направляющую"></div>
          <div class="ruler ruler-y" title="Щёлкните, чтобы поставить вертикальную направляющую"></div>
          <svg id="sheet" class="studio-sheet" xmlns="http://www.w3.org/2000/svg">
            <g id="layer"></g>
          </svg>
          <div id="handles"></div>
        </div>
        <div class="side-resizer" title="Ширина панели слоёв"></div>
        <aside class="side"></aside>
      </div>
      <nav class="phone-dock" aria-label="Инструменты этикетки">
        <button type="button" data-phone="add">Добавить</button>
        <button type="button" data-phone="text">Текст</button>
        <button type="button" data-phone="image">Изображение</button>
        <button type="button" data-phone="code">Код</button>
        <button type="button" data-phone="props">Свойства</button>
        <button type="button" data-phone="preview">Просмотр</button>
      </nav>
      <div id="phone-menu" class="phone-menu" hidden></div>
      <div class="status"></div>
      <div id="menu" class="menu" hidden></div>
    </div>`;
  }

  function icon(path) {
    return `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"></path></svg>`;
  }

  const ICONS = {
    select: "M5 3l7 17 2-7 7-2z",
    move: "M12 2v20M2 12h20M12 2l-3 3M12 2l3 3M12 22l-3-3M12 22l3-3M2 12l3-3M2 12l3 3M22 12l-3-3M22 12l-3 3",
    text: "M5 6h14M12 6v13",
    barcode: "M4 5h2v14H4zM8 5h1v14H8zM11 5h3v14h-3zM16 5h2v14h-2z",
    qr: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 14h2v2h-2zM14 18h2v2h-2zM18 18h2v2h-2z",
    image: "M4 6h16v12H4zM8 14l3-3 5 5",
    shape: "M5 5h14v14H5z",
    line: "M5 19L19 5",
    table: "M4 5h16v14H4zM4 10h16M4 15h16M10 5v14",
    variable: "M7 8c2 0 2 8 4 8s2-8 4-8",
    layers: "M12 3l9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5",
    undo: "M8 8H4v4M4 8c3-4 12-4 14 2",
    redo: "M16 8h4v4M20 8c-3-4-12-4-14 2",
    save: "M5 4h11l3 3v13H5zM8 4v5h8M8 20v-6h8",
    prepare: "M7 3h10v4H7zM6 7h12v14H6zM9 12h6M9 16h4",
    preview: "M2 12s4-6 10-6 10 6 10 6-4 6-10 6S2 12 2 12zM12 9a3 3 0 100 6 3 3 0 000-6z",
    check: "M5 13l4 4 10-11",
    fit: "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5",
    zoom: "M10 5a5 5 0 100 10 5 5 0 000-10zM14 14l5 5M10 8v4M8 10h4",
    full: "M8 4H4v4M16 4h4v4M8 20H4v-4M20 16v4h-4",
    panels: "M4 5h16v14H4zM10 5v14",
    assistant: "M12 3l1.5 5L19 9.5 13.5 11 12 16l-1.5-5L5 9.5 10.5 8z",
    align: "M4 5h16M8 9h8M4 13h16M8 17h8"
  };

  function paintChrome() {
    const tools = [
      ["select", "Выделение", "select"],
      ["move", "Перемещение холста", "move"],
      ["text", "Текст", "text"],
      ["barcode", "Штрихкоды", "barcode"],
      ["qr", "QR и Data Matrix", "qr"],
      ["image", "Изображения", "image"],
      ["shape", "Фигуры", "shape"],
      ["line", "Линии", "line"],
      ["table", "Таблицы", "table"],
      ["variable", "Переменные", "variable"],
      ["layers", "Слои", "layers"]
    ];
    ui.rail.innerHTML = tools.map(([id, label, glyph]) => `<button type="button" class="icon-btn ${tool === id ? "is-on" : ""}" data-tool="${id}" title="${label}" aria-label="${label}">${icon(ICONS[glyph])}</button>`).join("");
    drawer.hidden = !prefs.drawer;
    side.hidden = !prefs.sideOpen;
    const shell = root.querySelector(".vps");
    if (shell) {
      shell.classList.toggle("layers-open", tool === "layers");
      shell.classList.toggle("phone-rulers", !!prefs.phoneRulers);
      ["add", "text", "image", "code", "props"].forEach((name) => shell.classList.toggle("sheet-" + name, phoneSheet === name));
    }
    const title = root.querySelector(".phone-title");
    if (title) title.textContent = doc.name || "Этикетка";
    side.style.width = (prefs.side || 280) + "px";
    const resizer = root.querySelector(".side-resizer");
    if (resizer) resizer.hidden = !prefs.sideOpen;
    paintDrawer();
    paintContext();
  }

  function paintDrawer() {
    const add = (kind, label) => `<button type="button" data-add="${kind}">${label}</button>`;
    const map = {
      select: `<p class="muted">Щелчок выбирает объект. Рамка на пустом месте выбирает несколько. Пробел и мышь двигают холст.</p>`,
      move: `<p class="muted">Потяните холст. Колёсико с Ctrl или Cmd меняет масштаб у курсора.</p>`,
      text: add("text-name", "Название {{name}}") + add("text-sku", "Артикул {{sku}}"),
      barcode: add("barcode", "Code 128") + add("ean13", "EAN-13") + add("code39", "Code 39"),
      qr: add("qr", "QR") + add("datamatrix", "Data Matrix"),
      image: add("image", "Загрузить изображение") + add("underlay", "Подложка из файла") + `<p class="muted">Подложка по умолчанию не печатается.</p>`,
      shape: add("rect", "Прямоугольник") + add("roundrect", "Скругление") + add("ellipse", "Эллипс") + add("circle", "Круг"),
      line: add("hline", "Горизонталь") + add("vline", "Вертикаль") + add("arrow", "Стрелка"),
      table: add("table", "Таблица"),
      variable: `<p class="muted">Переменные подставляются при заполнении. Оператор может заполнить шаблон, не открывая редактор.</p>`,
      layers: `<p class="muted">Список объектов справа. Перетащите строку, чтобы изменить порядок.</p>`
    };
    const common = `${add("text", "Текст")}${add("barcode", "Штрихкод")}${add("qr", "QR")}`;
    const codeTools = `${add("barcode", "Code 128")}${add("ean13", "EAN-13")}${add("ean8", "EAN-8")}${add("upca", "UPC-A")}${add("code39", "Code 39")}${add("qr", "QR")}${add("datamatrix", "Data Matrix")}`;
    const body = phoneSheet === "code" ? codeTools : phoneSheet === "add" ? common + (map.shape || "") + (map.line || "") : `${common}${map[tool] || ""}`;
    drawer.innerHTML = `<div class="drawer-body">${body}</div>`;
    drawer.querySelectorAll("[data-add]").forEach((button) => { button.draggable = true; });
  }

  function bind() {
    ui.rail.addEventListener("click", (event) => {
      const button = event.target.closest("[data-tool]");
      if (!button) return;
      tool = button.dataset.tool;
      if (tool === "layers") prefs.sideOpen = true;
      paintChrome();
    });
    drawer.addEventListener("click", (event) => {
      const button = event.target.closest("[data-add]");
      if (!button) return;
      addKind(button.dataset.add);
    });
    drawer.addEventListener("dragstart", (event) => {
      const button = event.target.closest("[data-add]");
      if (!button) return;
      event.dataTransfer.setData("text/studio-add", button.dataset.add);
    });
    root.querySelector(".ruler-x").addEventListener("pointerdown", (event) => addGuide(event, "y"));
    root.querySelector(".ruler-y").addEventListener("pointerdown", (event) => addGuide(event, "x"));
    root.querySelector(".side-resizer").addEventListener("pointerdown", startSideResize);
    stage.addEventListener("pointerdown", onPointerDown);
    stage.addEventListener("pointermove", onPointerMove);
    stage.addEventListener("pointerup", onPointerUp);
    stage.addEventListener("wheel", onWheel, { passive: false });
    stage.addEventListener("dragover", (event) => event.preventDefault());
    stage.addEventListener("drop", onDrop);
    stage.addEventListener("dblclick", onDouble);
    stage.addEventListener("contextmenu", onMenu);
    root.addEventListener("click", onPhoneClick);
    context.addEventListener("change", onContextChange);
    context.addEventListener("click", onContextClick);
    context.addEventListener("input", onContextInput);
    side.addEventListener("click", onSideClick);
    side.addEventListener("change", onSideChange);
    side.addEventListener("input", onSideInput);
    window.addEventListener("keydown", onKey);
    window.addEventListener("keyup", onKeyUp);
    window.addEventListener("resize", onResize);
    if (stageObserver) stageObserver.disconnect();
    stageObserver = new ResizeObserver(() => { if (doc) onResize(); });
    stageObserver.observe(stage);
  }

  function labelDots() {
    if (!doc) return { w: 600, h: 960 };
    return { w: Math.round(doc.width_mm * DOT), h: Math.round(doc.height_mm * DOT) };
  }

  function fit(center) {
    const box = stage.getBoundingClientRect();
    const size = labelDots();
    const next = Math.max(0.2, Math.min(6, Math.min((box.width - 72) / size.w, (box.height - 72) / size.h)));
    zoom = Number.isFinite(next) ? next : 1;
    if (center || !panX) {
      panX = (box.width - size.w * zoom) / 2;
      panY = (box.height - size.h * zoom) / 2;
    }
    stageSize = { w: box.width, h: box.height };
    applyTransform();
  }

  function setZoom(value) {
    zoom = Math.max(0.15, Math.min(8, Number(value) || 1));
    applyTransform();
  }

  function applyTransform() {
    if (!layer) return;
    layer.setAttribute("transform", `translate(${panX} ${panY}) scale(${zoom})`);
    const read = root && root.querySelector(".zoom-read");
    if (read) read.textContent = Math.round(zoom * 100) + "%";
    const size = labelDots();
    svg.setAttribute("width", "100%");
    svg.setAttribute("height", "100%");
    paintStatus();
    placeHandles();
  }

  function onResize() {
    if (!stage) return;
    const box = stage.getBoundingClientRect();
    if (!stageSize.w) { stageSize = { w: box.width, h: box.height }; return; }
    panX += (box.width - stageSize.w) / 2;
    panY += (box.height - stageSize.h) / 2;
    stageSize = { w: box.width, h: box.height };
    applyTransform();
  }

  function clientToDots(clientX, clientY) {
    const rect = svg.getBoundingClientRect();
    return {
      x: (clientX - rect.left - panX) / zoom,
      y: (clientY - rect.top - panY) / zoom
    };
  }

  function paintObjects(quiet) {
    const size = labelDots();
    const grid = prefs.grid ? `<pattern id="mm" width="8" height="8" patternUnits="userSpaceOnUse"><path d="M8 0H0V8" fill="none" stroke="rgba(28,36,40,0.08)" stroke-width="0.35"></path></pattern>` : "";
    const safe = prefs.safe ? `<rect x="16" y="16" width="${Math.max(0, size.w - 32)}" height="${Math.max(0, size.h - 32)}" fill="none" stroke="rgba(31,78,95,0.28)" stroke-dasharray="4 3" stroke-width="0.5"></rect>` : "";
    const guides = (doc.guides || []).map((guide, index) => guide.axis === "x"
      ? `<line data-guide="${index}" x1="${guide.mm * DOT}" y1="0" x2="${guide.mm * DOT}" y2="${size.h}" stroke="#1f4e5f" stroke-width="0.6"></line>`
      : `<line data-guide="${index}" x1="0" y1="${guide.mm * DOT}" x2="${size.w}" y2="${guide.mm * DOT}" stroke="#1f4e5f" stroke-width="0.6"></line>`).join("");
    const objects = [...doc.objects].sort((a, b) => (a.z || 0) - (b.z || 0)).map(drawObject).join("");
    layer.innerHTML = `<g>
      <rect class="stock" x="0" y="0" width="${size.w}" height="${size.h}" fill="#fffdf8" stroke="#c5ced6" stroke-width="1"></rect>
      ${grid ? `<defs>${grid}</defs><rect width="${size.w}" height="${size.h}" fill="url(#mm)"></rect>` : ""}
      ${safe}${prefs.guides ? guides : ""}${objects}
    </g>`;
    paintRulers();
    if (!quiet) {
      paintContext();
      paintSide();
    }
    placeHandles();
    paintStatus();
    if (hooks.onDirty) hooks.onDirty(doc);
  }

  function drawObject(obj) {
    if (obj.hidden && !selected.has(obj.id)) return "";
    const x = obj.x_mm * DOT;
    const y = obj.y_mm * DOT;
    const w = obj.w_mm * DOT;
    const h = obj.h_mm * DOT;
    const selectedMark = selected.has(obj.id) && prefs.bounds ? "is-selected" : "";
    const body = drawBody(obj, w, h);
    const angle = obj.rotation || 0;
    return `<g class="obj ${selectedMark}" data-id="${obj.id}" transform="translate(${x} ${y}) rotate(${angle} ${w / 2} ${h / 2})" opacity="${obj.hidden ? 0.35 : 1}">${body}</g>`;
  }

  function drawBody(obj, w, h) {
    if (obj.type === "text") return drawText(obj, w, h);
    if (obj.type === "barcode") return `<rect width="${w}" height="${h}" fill="#fff" stroke="#1c2428" stroke-width="0.8"></rect><g>${bars(w, h)}</g>`;
    if (obj.type === "qr" || obj.type === "datamatrix") return `<rect width="${w}" height="${h}" fill="#fff" stroke="#1c2428"></rect>${matrix(w, h, obj.type === "datamatrix")}`;
    if (obj.type === "image") {
      const mark = obj.underlay ? "подложка" : "изображение";
      return `<rect width="${w}" height="${h}" fill="${obj.underlay ? "rgba(31,78,95,0.08)" : "#f4f1ea"}" stroke="#1f4e5f" stroke-dasharray="${obj.print === false ? "3 2" : "0"}"></rect><text x="${w / 2}" y="${h / 2}" text-anchor="middle" font-size="10" fill="#1f4e5f">${mark}</text>`;
    }
    if (obj.type === "group") return "";
    return drawShape(obj, w, h);
  }

  function drawText(obj, w, h) {
    const fitted = fittedSize(obj);
    const size = pxFont(fitted.size);
    const anchor = obj.align === "center" ? "middle" : obj.align === "right" ? "end" : "start";
    const x = obj.align === "center" ? w / 2 : obj.align === "right" ? w - 2 : 2;
    const lines = fitted.lines;
    const linePx = size * (obj.line_height || 1.15);
    const block = lines.length * linePx;
    let y = size;
    if (obj.valign === "middle") y = Math.max(size, (h - block) / 2 + size * 0.8);
    if (obj.valign === "bottom") y = Math.max(size, h - block + size * 0.8);
    const fill = obj.color === "white" ? "#fffdf8" : "#1c2428";
    const weight = obj.bold ? 700 : 400;
    const style = obj.italic ? "italic" : "normal";
    const deco = [obj.underline ? "underline" : "", obj.strike ? "line-through" : ""].filter(Boolean).join(" ");
    const back = obj.fill === "black" ? `<rect width="${w}" height="${h}" fill="#1c2428"></rect>` : obj.fill === "white" ? `<rect width="${w}" height="${h}" fill="#fff"></rect>` : `<rect width="${w}" height="${h}" fill="transparent"></rect>`;
    const text = lines.map((line, index) => `<tspan x="${x}" dy="${index === 0 ? 0 : linePx}">${escapeXml(line || " ")}</tspan>`).join("");
    const warn = fitted.overflow ? `<rect width="${w}" height="${h}" fill="none" stroke="#8e2f2f" stroke-width="1"></rect>` : "";
    return `${back}<text x="${x}" y="${y}" fill="${fill}" font-family="${escapeXml(obj.font || "PT Sans")}" font-size="${size}" font-weight="${weight}" font-style="${style}" text-decoration="${deco}" text-anchor="${anchor}">${text}</text>${warn}`;
  }

  function fittedSize(obj) {
    const requested = Number(obj.size_pt) || 12;
    const minPt = Number(obj.min_pt) || 6;
    if (!obj.autofit) return { size: requested, lines: wrapLines(obj, requested), overflow: overflows(obj, requested) };
    let size = requested;
    let lines = wrapLines(obj, size);
    while (size > minPt + 0.01 && overflows(obj, size, lines)) {
      size = Math.max(minPt, size - 0.5);
      lines = wrapLines(obj, size);
    }
    return { size, lines, overflow: overflows(obj, size, lines) };
  }

  function wrapLines(obj, sizePt) {
    const text = String(obj.text || "");
    const paragraphs = obj.wrap === false ? text.split("\n") : text.split("\n");
    if (obj.wrap === false) return paragraphs;
    const width = Math.max(8, obj.w_mm * DOT - 4);
    const canvas = wrapLines._canvas || (wrapLines._canvas = document.createElement("canvas"));
    const ctx = canvas.getContext("2d");
    ctx.font = `${obj.bold ? "700" : "400"} ${pxFont(sizePt)}px ${obj.font || "PT Sans"}`;
    const lines = [];
    paragraphs.forEach((paragraph) => {
      const words = paragraph.split(/\s+/);
      let line = "";
      words.forEach((word) => {
        const trial = line ? line + " " + word : word;
        if (ctx.measureText(trial).width <= width || !line) line = trial;
        else { lines.push(line); line = word; }
      });
      lines.push(line);
    });
    return lines.length ? lines : [""];
  }

  function overflows(obj, sizePt, lines) {
    const used = (lines || wrapLines(obj, sizePt));
    const linePx = pxFont(sizePt) * (obj.line_height || 1.15);
    const canvas = wrapLines._canvas || (wrapLines._canvas = document.createElement("canvas"));
    const ctx = canvas.getContext("2d");
    ctx.font = `${obj.bold ? "700" : "400"} ${pxFont(sizePt)}px ${obj.font || "PT Sans"}`;
    const width = Math.max(8, obj.w_mm * DOT - 4);
    const tooWide = obj.wrap === false && used.some((line) => ctx.measureText(line).width > width + 1);
    return tooWide || used.length * linePx > obj.h_mm * DOT + 1;
  }

  function bars(w, h) {
    let x = 8;
    let out = "";
    for (let i = 0; i < 32 && x < w - 8; i += 1) {
      const width = i % 3 === 0 ? 3 : 1.5;
      out += `<rect x="${x}" y="4" width="${width}" height="${Math.max(8, h - 18)}" fill="#1c2428"></rect>`;
      x += width + 2;
    }
    return out;
  }

  function matrix(w, h, dense) {
    const cells = dense ? 12 : 8;
    const step = Math.min(w, h) / (cells + 2);
    let out = "";
    for (let y = 0; y < cells; y += 1) {
      for (let x = 0; x < cells; x += 1) {
        if ((x * 3 + y * 5) % 4 === 0 || (x < 3 && y < 3) || (x > cells - 4 && y < 3)) {
          out += `<rect x="${step + x * step}" y="${step + y * step}" width="${step}" height="${step}" fill="#1c2428"></rect>`;
        }
      }
    }
    return out;
  }

  function drawShape(obj, w, h) {
    if ((obj.opacity || 1) <= 0) return `<rect width="${w}" height="${h}" fill="transparent"></rect>`;
    const stroke = Math.max(1, (obj.stroke_mm || 0.25) * DOT);
    const ink = obj.color === "white" ? "#fffdf8" : "#1c2428";
    const fill = obj.fill === "black" ? "#1c2428" : obj.fill === "white" ? "#fff" : "none";
    if (obj.shape === "ellipse" || obj.shape === "circle") return `<ellipse cx="${w / 2}" cy="${h / 2}" rx="${w / 2 - 1}" ry="${h / 2 - 1}" fill="${fill}" stroke="${ink}" stroke-width="${stroke}"></ellipse>`;
    if (obj.shape === "line" || obj.shape === "hline") return `<line x1="0" y1="${h / 2}" x2="${w}" y2="${h / 2}" stroke="${ink}" stroke-width="${stroke}"></line>`;
    if (obj.shape === "vline") return `<line x1="${w / 2}" y1="0" x2="${w / 2}" y2="${h}" stroke="${ink}" stroke-width="${stroke}"></line>`;
    if (obj.shape === "arrow") return `<line x1="0" y1="${h / 2}" x2="${w - 10}" y2="${h / 2}" stroke="${ink}" stroke-width="${stroke}"></line><polygon points="${w},${h / 2} ${w - 12},${h / 2 - 6} ${w - 12},${h / 2 + 6}" fill="${ink}"></polygon>`;
    if (obj.shape === "table") {
      const rows = obj.rows || 2;
      const cols = obj.cols || 2;
      let lines = "";
      for (let i = 1; i < rows; i += 1) lines += `<line x1="0" y1="${h * i / rows}" x2="${w}" y2="${h * i / rows}" stroke="${ink}" stroke-width="${stroke}"></line>`;
      for (let i = 1; i < cols; i += 1) lines += `<line x1="${w * i / cols}" y1="0" x2="${w * i / cols}" y2="${h}" stroke="${ink}" stroke-width="${stroke}"></line>`;
      return `<rect width="${w}" height="${h}" fill="${fill}" stroke="${ink}" stroke-width="${stroke}"></rect>${lines}`;
    }
    const radius = (obj.radius_mm || 0) * DOT;
    return `<rect width="${w}" height="${h}" rx="${radius}" fill="${fill}" stroke="${ink}" stroke-width="${stroke}"></rect>`;
  }

  function escapeXml(value) {
    return String(value).replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));
  }

  function selectedObjects() {
    return doc.objects.filter((obj) => selected.has(obj.id));
  }

  function addKind(kind) {
    pushHistory();
    const y = nextY(kind === "barcode" || kind === "ean13" || kind === "code39" ? 18 : 12);
    const base = { id: uid(), x_mm: 4, y_mm: y, z: doc.objects.length + 1, rotation: 0, print: true };
    let obj = null;
    if (kind === "text" || kind === "text-name" || kind === "text-sku") {
      obj = Object.assign(base, { type: "text", name: "Текст", w_mm: Math.min(60, doc.width_mm - 8), h_mm: 10, text: kind === "text-name" ? "{{name}}" : kind === "text-sku" ? "{{sku}}" : "Текст", font: "PT Sans", size_pt: 14, bold: kind !== "text", align: "left", valign: "middle", wrap: true, autofit: true, min_pt: 7, color: "black", fill: "transparent", line_height: 1.15 });
    } else if (kind === "barcode" || kind === "ean13" || kind === "ean8" || kind === "upca" || kind === "code39") {
      const symbology = { ean13: "ean13", ean8: "ean8", upca: "upca", code39: "code39" }[kind] || "code128";
      const sample = { ean13: "4600000000015", ean8: "46000019", upca: "012345678905" }[kind] || "{{barcode}}";
      obj = Object.assign(base, { type: "barcode", name: "Штрихкод", w_mm: Math.min(64, doc.width_mm - 8), h_mm: 18, symbology, value: sample, module_dots: 2, human: true, human_pos: "bottom", human_pt: 8 });
    } else if (kind === "qr" || kind === "datamatrix") {
      obj = Object.assign(base, { type: kind === "qr" ? "qr" : "datamatrix", name: kind === "qr" ? "QR" : "Data Matrix", w_mm: 22, h_mm: 22, symbology: kind === "qr" ? "qr" : "datamatrix", value: kind === "qr" ? "{{qr}}" : "{{sku}}", ecc: "M", module_dots: 2, human: false });
    } else if (kind === "image" || kind === "underlay") {
      pickImage(kind === "underlay");
      return;
    } else {
      const shape = kind === "table" ? "table" : kind;
      obj = Object.assign(base, { type: "shape", name: "Фигура", shape, w_mm: shape === "vline" ? 2 : Math.min(40, doc.width_mm - 8), h_mm: shape === "hline" ? 2 : 12, stroke_mm: 0.3, color: "black", fill: "transparent", radius_mm: shape === "roundrect" ? 1 : 0, rows: 2, cols: 2, opacity: 1 });
    }
    doc.objects.push(obj);
    selected = new Set([obj.id]);
    closePhoneSheet();
    paintObjects();
  }

  function nextY(height) {
    let y = 4;
    doc.objects.forEach((obj) => { if (!obj.hidden) y = Math.max(y, obj.y_mm + obj.h_mm + 2); });
    if (y + height > doc.height_mm - 2) y = 4;
    return snapDot(y);
  }

  function pickImage(underlay) {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = underlay ? "image/*,.pdf" : "image/png,image/jpeg,image/webp,.svg";
    input.onchange = async () => {
      const file = input.files && input.files[0];
      if (!file) return;
      const body = new FormData();
      body.append("file", file);
      const response = await fetch("/api/assets", { method: "POST", body });
      const payload = await response.json();
      if (!response.ok) { alert(payload.error || "Файл не принят."); return; }
      pushHistory();
      doc.objects.push({
        id: uid(), type: "image", name: underlay ? "Подложка" : "Изображение", asset_id: payload.id,
        x_mm: 4, y_mm: nextY(30), w_mm: Math.min(40, doc.width_mm - 8), h_mm: 24, z: doc.objects.length + 1,
        fit: "contain", brightness: 1, contrast: 1, threshold: 160, dither_mode: "floyd",
        underlay, print: !underlay, rotation: 0
      });
      selected = new Set([doc.objects[doc.objects.length - 1].id]);
      closePhoneSheet();
      paintObjects();
    };
    input.click();
  }

  const activePointers = new Map();
  let pinch = null;

  function trackPointers(event, phase) {
    if (phase === "down") activePointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    else if (phase === "move" && activePointers.has(event.pointerId)) activePointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    else activePointers.delete(event.pointerId);
    if (activePointers.size < 2) {
      pinch = null;
      return false;
    }
    const points = [...activePointers.values()];
    const dist = Math.hypot(points[0].x - points[1].x, points[0].y - points[1].y) || 1;
    const midX = (points[0].x + points[1].x) / 2;
    const midY = (points[0].y + points[1].y) / 2;
    if (!pinch) pinch = { dist, zoom };
    const rect = svg.getBoundingClientRect();
    const localX = midX - rect.left;
    const localY = midY - rect.top;
    const beforeX = (localX - panX) / zoom;
    const beforeY = (localY - panY) / zoom;
    zoom = Math.max(0.15, Math.min(8, pinch.zoom * (dist / pinch.dist)));
    panX = localX - beforeX * zoom;
    panY = localY - beforeY * zoom;
    drag = null;
    applyTransform();
    return true;
  }

  function addGuide(event, axis) {
    event.preventDefault();
    const point = clientToDots(event.clientX, event.clientY);
    const mm = snapDot((axis === "x" ? point.x : point.y) / DOT);
    if (mm < 0 || mm > (axis === "x" ? doc.width_mm : doc.height_mm)) return;
    pushHistory();
    doc.guides.push({ axis, mm });
    paintObjects();
  }

  function startSideResize(event) {
    event.preventDefault();
    const startX = event.clientX;
    const startW = prefs.side || 280;
    const move = (ev) => {
      prefs.side = Math.max(200, Math.min(480, startW - (ev.clientX - startX)));
      side.style.width = prefs.side + "px";
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      savePrefs();
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }

  function paintRulers() {
    const x = root.querySelector(".ruler-x");
    const y = root.querySelector(".ruler-y");
    if (!x || !y) return;
    x.hidden = !prefs.rulers;
    y.hidden = !prefs.rulers;
  }

  function onPointerDown(event) {
    if (trackPointers(event, "down")) return;
    if (event.target.closest("#handles") || event.target.closest(".ruler")) return;
    const point = clientToDots(event.clientX, event.clientY);
    if (tool === "move" || space || event.button === 1) {
      drag = { kind: "pan", x: event.clientX, y: event.clientY, panX, panY };
      stage.setPointerCapture(event.pointerId);
      return;
    }
    const hit = event.target.closest(".obj");
    if (!hit) {
      selected = new Set();
      drag = { kind: "marquee", x: point.x, y: point.y, cx: point.x, cy: point.y };
      paintObjects();
      return;
    }
    const id = hit.dataset.id;
    const obj = doc.objects.find((item) => item.id === id);
    if (!obj || obj.locked) {
      selected = new Set([id]);
      paintObjects();
      return;
    }
    if (event.shiftKey) selected.has(id) ? selected.delete(id) : selected.add(id);
    else if (obj.group_id) selected = new Set(doc.objects.filter((item) => item.group_id === obj.group_id).map((item) => item.id));
    else if (!selected.has(id)) selected = new Set([id]);
    pushHistory();
    drag = { kind: "move", x: point.x, y: point.y, start: selectedObjects().map((item) => ({ id: item.id, x: item.x_mm, y: item.y_mm })) };
    stage.setPointerCapture(event.pointerId);
    paintObjects();
  }

  function onPointerMove(event) {
    if (trackPointers(event, "move")) return;
    if (!drag) return;
    if (drag.kind === "pan") {
      panX = drag.panX + (event.clientX - drag.x);
      panY = drag.panY + (event.clientY - drag.y);
      applyTransform();
      return;
    }
    const point = clientToDots(event.clientX, event.clientY);
    if (drag.kind === "marquee") {
      drag.cx = point.x;
      drag.cy = point.y;
      showMarquee();
      return;
    }
    if (drag.kind === "move") {
      const dx = (point.x - drag.x) / DOT;
      const dy = (point.y - drag.y) / DOT;
      drag.start.forEach((item) => {
        const obj = doc.objects.find((entry) => entry.id === item.id);
        if (!obj || obj.locked) return;
        let x = item.x + dx;
        let y = item.y + dy;
        if (prefs.snap && !alt && !event.altKey) {
          const snapped = snapMove(obj, x, y);
          x = snapped.x;
          y = snapped.y;
          showGuides(snapped.guides);
        }
        obj.x_mm = snapDot(x);
        obj.y_mm = snapDot(y);
      });
      paintObjects(true);
    }
  }

  function onPointerUp(event) {
    if (event && event.pointerId) activePointers.delete(event.pointerId);
    if (activePointers.size < 2) pinch = null;
    const moved = drag && drag.kind === "move";
    if (drag && drag.kind === "marquee") finishMarquee();
    drag = null;
    clearGuides();
    if (moved) paintObjects();
  }

  function showMarquee() {
    let node = stage.querySelector(".marquee");
    if (!node) {
      node = document.createElement("div");
      node.className = "marquee";
      stage.appendChild(node);
    }
    const rect = svg.getBoundingClientRect();
    const stageRect = stage.getBoundingClientRect();
    const x1 = Math.min(drag.x, drag.cx) * zoom + panX;
    const y1 = Math.min(drag.y, drag.cy) * zoom + panY;
    const x2 = Math.max(drag.x, drag.cx) * zoom + panX;
    const y2 = Math.max(drag.y, drag.cy) * zoom + panY;
    node.style.left = (rect.left - stageRect.left + x1) + "px";
    node.style.top = (rect.top - stageRect.top + y1) + "px";
    node.style.width = (x2 - x1) + "px";
    node.style.height = (y2 - y1) + "px";
  }

  function finishMarquee() {
    const x1 = Math.min(drag.x, drag.cx) / DOT;
    const y1 = Math.min(drag.y, drag.cy) / DOT;
    const x2 = Math.max(drag.x, drag.cx) / DOT;
    const y2 = Math.max(drag.y, drag.cy) / DOT;
    selected = new Set(doc.objects.filter((obj) => !obj.hidden && obj.x_mm < x2 && obj.y_mm < y2 && obj.x_mm + obj.w_mm > x1 && obj.y_mm + obj.h_mm > y1).map((obj) => obj.id));
    const node = stage.querySelector(".marquee");
    if (node) node.remove();
    paintObjects();
  }

  function snapMove(obj, x, y) {
    const guides = [];
    let sx = x;
    let sy = y;
    const threshold = 0.7;
    const peers = doc.objects.filter((item) => item.id !== obj.id && !item.hidden);
    const xs = [0, doc.width_mm, doc.width_mm / 2];
    const ys = [0, doc.height_mm, doc.height_mm / 2];
    peers.forEach((peer) => {
      xs.push(peer.x_mm, peer.x_mm + peer.w_mm, peer.x_mm + peer.w_mm / 2);
      ys.push(peer.y_mm, peer.y_mm + peer.h_mm, peer.y_mm + peer.h_mm / 2);
    });
    (doc.guides || []).forEach((guide) => (guide.axis === "x" ? xs : ys).push(guide.mm));
    const selfX = [x, x + obj.w_mm, x + obj.w_mm / 2];
    const selfY = [y, y + obj.h_mm, y + obj.h_mm / 2];
    let bestX = threshold;
    let bestY = threshold;
    let guideX = null;
    let guideY = null;
    selfX.forEach((edge) => {
      xs.forEach((target) => {
        const delta = Math.abs(edge - target);
        if (delta < bestX) {
          bestX = delta;
          sx = x + (target - edge);
          guideX = { axis: "x", mm: target };
        }
      });
    });
    selfY.forEach((edge) => {
      ys.forEach((target) => {
        const delta = Math.abs(edge - target);
        if (delta < bestY) {
          bestY = delta;
          sy = y + (target - edge);
          guideY = { axis: "y", mm: target };
        }
      });
    });
    if (guideX && bestX < threshold) guides.push(guideX);
    else {
      const gap = equalGap(obj, x, y, "x");
      if (gap) { sx = gap.value; guides.push(...gap.guides); }
    }
    if (guideY && bestY < threshold) guides.push(guideY);
    else {
      const gap = equalGap(obj, sx, sy, "y");
      if (gap) { sy = gap.value; guides.push(...gap.guides); }
    }
    return { x: sx, y: sy, guides };
  }

  function equalGap(obj, x, y, axis) {
    const peers = doc.objects.filter((item) => item.id !== obj.id && !item.hidden);
    const horizontal = axis === "x";
    const pos = horizontal ? x : y;
    const size = horizontal ? obj.w_mm : obj.h_mm;
    const cross0 = horizontal ? y : x;
    const cross1 = cross0 + (horizontal ? obj.h_mm : obj.w_mm);
    const overlaps = (peer) => {
      const a0 = horizontal ? peer.y_mm : peer.x_mm;
      const a1 = a0 + (horizontal ? peer.h_mm : peer.w_mm);
      return a1 > cross0 + 0.2 && a0 < cross1 - 0.2;
    };
    const band = peers.filter(overlaps);
    const pool = band.length >= 2 ? band : peers;
    const startOf = (item) => horizontal ? item.x_mm : item.y_mm;
    const endOf = (item) => startOf(item) + (horizontal ? item.w_mm : item.h_mm);
    const threshold = 0.9;
    let best = threshold;
    let value = pos;
    let marks = [];
    const mark = (from, to, gap) => ({
      kind: "measure",
      axis: horizontal ? "h" : "v",
      from, to,
      cross: (cross0 + cross1) / 2,
      gap
    });
    pool.forEach((left) => {
      pool.forEach((right) => {
        if (left === right || endOf(left) >= startOf(right)) return;
        const span = startOf(right) - endOf(left) - size;
        if (span < 0.4) return;
        const gap = span / 2;
        const target = endOf(left) + gap;
        const delta = Math.abs(pos - target);
        if (delta < best) {
          best = delta;
          value = target;
          marks = [mark(endOf(left), target, gap), mark(target + size, startOf(right), gap)];
        }
      });
    });
    const sorted = [...pool].sort((a, b) => startOf(a) - startOf(b));
    const known = [];
    for (let i = 0; i < sorted.length - 1; i += 1) {
      const gap = startOf(sorted[i + 1]) - endOf(sorted[i]);
      if (gap > 0.4) known.push(gap);
    }
    sorted.forEach((peer) => {
      known.forEach((gap) => {
        [[endOf(peer) + gap, endOf(peer), endOf(peer) + gap], [startOf(peer) - gap - size, startOf(peer) - gap, startOf(peer)]].forEach(([target, from, to]) => {
          const delta = Math.abs(pos - target);
          if (delta < best) {
            best = delta;
            value = target;
            marks = [mark(from, to, gap)];
          }
        });
      });
    });
    if (best >= threshold) return null;
    return { value, guides: marks };
  }

  function showGuides(guides) {
    const host = layer.querySelector("g");
    host.querySelectorAll(".smart").forEach((node) => node.remove());
    const size = labelDots();
    guides.forEach((guide) => {
      if (guide.kind === "measure") {
        const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
        line.setAttribute("class", "smart");
        line.setAttribute("stroke", "#1f4e5f");
        line.setAttribute("stroke-width", "0.7");
        const label = document.createElementNS("http://www.w3.org/2000/svg", "text");
        label.setAttribute("class", "smart");
        label.setAttribute("fill", "#1f4e5f");
        label.setAttribute("font-size", "7");
        label.setAttribute("font-family", "PT Sans, sans-serif");
        label.textContent = (Math.round(guide.gap * 10) / 10) + " мм";
        if (guide.axis === "h") {
          line.setAttribute("x1", guide.from * DOT);
          line.setAttribute("x2", guide.to * DOT);
          line.setAttribute("y1", guide.cross * DOT);
          line.setAttribute("y2", guide.cross * DOT);
          label.setAttribute("x", ((guide.from + guide.to) / 2) * DOT);
          label.setAttribute("y", guide.cross * DOT - 1.5);
          label.setAttribute("text-anchor", "middle");
        } else {
          line.setAttribute("y1", guide.from * DOT);
          line.setAttribute("y2", guide.to * DOT);
          line.setAttribute("x1", guide.cross * DOT);
          line.setAttribute("x2", guide.cross * DOT);
          label.setAttribute("x", guide.cross * DOT + 1.5);
          label.setAttribute("y", ((guide.from + guide.to) / 2) * DOT);
        }
        host.appendChild(line);
        if (prefs.distances) host.appendChild(label);
        return;
      }
      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("class", "smart");
      line.setAttribute("stroke", "#1f4e5f");
      line.setAttribute("stroke-width", "0.8");
      if (guide.axis === "x") {
        line.setAttribute("x1", guide.mm * DOT);
        line.setAttribute("x2", guide.mm * DOT);
        line.setAttribute("y1", 0);
        line.setAttribute("y2", size.h);
      } else {
        line.setAttribute("y1", guide.mm * DOT);
        line.setAttribute("y2", guide.mm * DOT);
        line.setAttribute("x1", 0);
        line.setAttribute("x2", size.w);
      }
      host.appendChild(line);
    });
  }

  function clearGuides() {
    if (layer) layer.querySelectorAll(".smart").forEach((node) => node.remove());
  }

  function onWheel(event) {
    if (!(event.ctrlKey || event.metaKey || event.altKey)) return;
    event.preventDefault();
    const rect = svg.getBoundingClientRect();
    const localX = event.clientX - rect.left;
    const localY = event.clientY - rect.top;
    const beforeX = (localX - panX) / zoom;
    const beforeY = (localY - panY) / zoom;
    const factor = event.deltaY < 0 ? 1.08 : 0.92;
    zoom = Math.max(0.15, Math.min(8, zoom * factor));
    panX = localX - beforeX * zoom;
    panY = localY - beforeY * zoom;
    applyTransform();
  }

  function onDrop(event) {
    event.preventDefault();
    const kind = event.dataTransfer.getData("text/studio-add");
    if (!kind) return;
    addKind(kind);
    const point = clientToDots(event.clientX, event.clientY);
    const obj = doc.objects[doc.objects.length - 1];
    if (obj) {
      obj.x_mm = snapDot(point.x / DOT);
      obj.y_mm = snapDot(point.y / DOT);
      paintObjects();
    }
  }

  function onDouble(event) {
    const hit = event.target.closest(".obj");
    if (!hit) return;
    const obj = doc.objects.find((item) => item.id === hit.dataset.id);
    if (!obj || obj.type !== "text" || obj.locked) return;
    const box = hit.getBoundingClientRect();
    const area = document.createElement("textarea");
    area.className = "inline-text";
    area.value = obj.text || "";
    area.style.left = (box.left - stage.getBoundingClientRect().left) + "px";
    area.style.top = (box.top - stage.getBoundingClientRect().top) + "px";
    area.style.width = Math.max(80, box.width) + "px";
    area.style.height = Math.max(40, box.height) + "px";
    area.style.fontFamily = obj.font || "PT Sans";
    stage.appendChild(area);
    area.focus();
    const commit = () => {
      pushHistory();
      obj.text = area.value;
      area.remove();
      paintObjects();
    };
    area.addEventListener("paste", (pasteEvent) => {
      const text = pasteEvent.clipboardData && pasteEvent.clipboardData.getData("text/plain");
      if (!text) return;
      pasteEvent.preventDefault();
      const start = area.selectionStart;
      const end = area.selectionEnd;
      area.value = area.value.slice(0, start) + text.replace(/\r\n/g, "\n") + area.value.slice(end);
    });
    area.addEventListener("blur", commit);
    area.addEventListener("keydown", (key) => {
      if (key.key === "Escape") { area.removeEventListener("blur", commit); area.remove(); }
      if (key.key === "Enter" && (key.metaKey || key.ctrlKey)) area.blur();
    });
  }

  function placeHandles() {
    ui.handles.innerHTML = "";
    const many = selectedObjects();
    if (many.length !== 1) return;
    const obj = many[0];
    const node = layer.querySelector(`[data-id="${obj.id}"]`);
    if (!node) return;
    const box = node.getBoundingClientRect();
    const host = stage.getBoundingClientRect();
    const left = box.left - host.left;
    const top = box.top - host.top;
    const handles = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];
    handles.forEach((name) => {
      const handle = document.createElement("button");
      handle.type = "button";
      handle.className = "handle " + name;
      handle.dataset.handle = name;
      handle.style.left = (left + ("ew".includes(name[0]) || name === "e" ? box.width : name.includes("w") ? 0 : box.width / 2) - 6) + "px";
      const x = name.includes("w") ? 0 : name.includes("e") ? box.width : box.width / 2;
      const y = name.includes("n") ? 0 : name.includes("s") ? box.height : box.height / 2;
      handle.style.left = (left + x - 6) + "px";
      handle.style.top = (top + y - 6) + "px";
      handle.addEventListener("pointerdown", (event) => startResize(event, obj, name));
      ui.handles.appendChild(handle);
    });
    const rotate = document.createElement("button");
    rotate.type = "button";
    rotate.className = "handle rotate";
    rotate.style.left = (left + box.width / 2 - 6) + "px";
    rotate.style.top = (top - 22) + "px";
    rotate.title = "Поворот";
    rotate.addEventListener("pointerdown", (event) => startRotate(event, obj));
    ui.handles.appendChild(rotate);
  }

  function startResize(event, obj, name) {
    event.stopPropagation();
    event.preventDefault();
    pushHistory();
    const start = { x: obj.x_mm, y: obj.y_mm, w: obj.w_mm, h: obj.h_mm, cx: event.clientX, cy: event.clientY };
    const move = (ev) => {
      const dx = (ev.clientX - start.cx) / zoom / DOT;
      const dy = (ev.clientY - start.cy) / zoom / DOT;
      let x = start.x;
      let y = start.y;
      let w = start.w;
      let h = start.h;
      if (name.includes("e")) w = start.w + dx;
      if (name.includes("s")) h = start.h + dy;
      if (name.includes("w")) { x = start.x + dx; w = start.w - dx; }
      if (name.includes("n")) { y = start.y + dy; h = start.h - dy; }
      if (ev.shiftKey) {
        const ratio = start.w / start.h;
        if (name.includes("e") || name.includes("w")) h = w / ratio;
        else w = h * ratio;
      }
      obj.x_mm = snapDot(x);
      obj.y_mm = snapDot(y);
      obj.w_mm = snapDot(Math.max(1, w));
      obj.h_mm = snapDot(Math.max(1, h));
      paintObjects();
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }

  function startRotate(event, obj) {
    event.stopPropagation();
    pushHistory();
    const node = layer.querySelector(`[data-id="${obj.id}"]`);
    const box = node.getBoundingClientRect();
    const cx = box.left + box.width / 2;
    const cy = box.top + box.height / 2;
    const move = (ev) => {
      let angle = Math.atan2(ev.clientY - cy, ev.clientX - cx) * 180 / Math.PI + 90;
      if (!ev.shiftKey) angle = Math.round(angle / 15) * 15;
      obj.rotation = ((Math.round(angle) % 360) + 360) % 360;
      paintObjects();
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }

  function paintContext() {
    const objs = selectedObjects();
    const zoomLabel = Math.round(zoom * 100) + "%";
    const toggles = [
      ["grid", "Сетка"], ["rulers", "Линейки"], ["guides", "Направляющие"],
      ["safe", "Поля"], ["bounds", "Границы"], ["distances", "Расстояния"], ["snap", "Привязка"]
    ].map(([key, label]) => `<button type="button" data-pref="${key}" class="${prefs[key] ? "is-on" : ""}" title="${label}">${label}</button>`).join("");
    let fields = "";
    if (objs.length === 1) fields = fieldsFor(objs[0]);
    const cmd = (act, label, glyph) => `<button type="button" class="icon-btn" data-act="${act}" title="${label}" aria-label="${label}">${icon(ICONS[glyph])}</button>`;
    context.innerHTML = `<div class="context-row command">
      <button type="button" class="icon-btn" id="save-btn" title="Сохранить" aria-label="Сохранить">${icon(ICONS.save)}</button>
      <button type="button" class="icon-btn primary" id="prepare-btn" title="Подготовить" aria-label="Подготовить">${icon(ICONS.prepare)}</button>
      ${cmd("preview", "Предпросмотр", "preview")}
      ${cmd("check", "Проверить", "check")}
      <span class="bar-gap"></span>
      ${cmd("fit", "По окну", "fit")}
      ${cmd("zoom100", "100%", "zoom")}
      ${cmd("zoomsel", "К объекту", "zoom")}
      <span class="zoom-read" aria-live="polite">${zoomLabel}</span>
      <details class="view-menu"><summary class="icon-btn" title="Вид" aria-label="Вид">${icon(ICONS.panels)}</summary><div class="view-grid">${toggles}</div></details>
      ${cmd("full", "На весь экран", "full")}
      ${cmd("panels", prefs.drawer && prefs.sideOpen ? "Скрыть панели" : "Панели", "panels")}
      ${cmd("assistant", "Помощник", "assistant")}
    </div><div class="context-fields">${fields}</div><div id="check-list"></div><div id="assistant-box" hidden></div>`;
  }

  function fieldsFor(obj) {
    const num = (field, label) => `<label>${label}<input data-field="${field}" type="number" step="0.125" value="${obj[field] ?? ""}"></label>`;
    const place = `<details class="prop-group" open><summary>Положение</summary>${num("x_mm", "X")}${num("y_mm", "Y")}${num("w_mm", "Ширина")}${num("h_mm", "Высота")}${num("rotation", "°")}<button type="button" class="icon-btn" data-align="label" title="По центру этикетки" aria-label="По этикетке">${icon(ICONS.align)}</button></details>`;
    const mark = (flag, label, on) => `<button type="button" class="icon-btn ${on ? "is-on" : ""}" data-flag="${flag}" title="${label}" aria-label="${label}">${label.slice(0, 1)}</button>`;
    if (obj.type === "text") {
      const fonts = FONTS.map((font) => `<option ${obj.font === font ? "selected" : ""}>${font}</option>`).join("");
      const text = `<details class="prop-group" open><summary>Текст</summary>
        <select data-field="font">${fonts}</select>
        ${num("size_pt", "Кегль")}
        ${mark("bold", "Жирный", obj.bold)}
        ${mark("italic", "Курсив", obj.italic)}
        ${mark("underline", "Подчёркнутый", obj.underline)}
        ${mark("strike", "Зачёркнутый", obj.strike)}
        <button type="button" class="icon-btn ${obj.align === "left" || !obj.align ? "is-on" : ""}" data-align-text="left" title="Слева" aria-label="Слева">Л</button>
        <button type="button" class="icon-btn ${obj.align === "center" ? "is-on" : ""}" data-align-text="center" title="По центру" aria-label="По центру">Ц</button>
        <button type="button" class="icon-btn ${obj.align === "right" ? "is-on" : ""}" data-align-text="right" title="Справа" aria-label="Справа">П</button>
        <button type="button" class="icon-btn ${obj.align === "justify" ? "is-on" : ""}" data-align-text="justify" title="По ширине" aria-label="По ширине">Ш</button>
        <select data-field="valign"><option value="top">Сверху</option><option value="middle" ${obj.valign === "middle" ? "selected" : ""}>Посередине</option><option value="bottom" ${obj.valign === "bottom" ? "selected" : ""}>Снизу</option></select>
        ${num("line_height", "Интервал")}
        ${num("letter_spacing_mm", "Трекинг")}
        <label>Автоподбор<input data-flag="autofit" type="checkbox" ${obj.autofit ? "checked" : ""}></label>
        <label>Перенос<input data-flag="wrap" type="checkbox" ${obj.wrap !== false ? "checked" : ""}></label>
        ${mark("invert", "Инверсия", obj.color === "white")}
        ${fittedSize(obj).overflow ? `<span class="warn">Текст не помещается даже после уменьшения.</span>` : ""}
      </details>`;
      return place + text;
    }
    if (obj.type === "barcode") {
      return place + `<details class="prop-group" open><summary>Код</summary>
        <select data-field="symbology"><option>code128</option><option ${obj.symbology === "ean13" ? "selected" : ""}>ean13</option><option ${obj.symbology === "code39" ? "selected" : ""}>code39</option><option ${obj.symbology === "ean8" ? "selected" : ""}>ean8</option><option ${obj.symbology === "upca" ? "selected" : ""}>upca</option></select>
        <label>Значение<input data-field="value" value="${escapeXml(obj.value || "")}"></label>
        ${num("module_dots", "Модуль")}
        <label>Подпись<input data-flag="human" type="checkbox" ${obj.human ? "checked" : ""}></label>
        <select data-field="human_pos"><option value="bottom">Снизу</option><option value="top" ${obj.human_pos === "top" ? "selected" : ""}>Сверху</option></select>
        ${num("human_pt", "Кегль подписи")}
      </details>`;
    }
    if (obj.type === "qr" || obj.type === "datamatrix") {
      return place + `<details class="prop-group" open><summary>Код</summary>
        <label>Содержимое<input data-field="value" value="${escapeXml(obj.value || "")}"></label>
        <select data-field="ecc"><option>L</option><option ${obj.ecc === "M" ? "selected" : ""}>M</option><option ${obj.ecc === "Q" ? "selected" : ""}>Q</option><option ${obj.ecc === "H" ? "selected" : ""}>H</option></select>
      </details>`;
    }
    if (obj.type === "image") {
      return place + `<details class="prop-group" open><summary>Изображение</summary>
        <button type="button" data-act="replace">Заменить</button>
        ${num("brightness", "Яркость")} ${num("contrast", "Контраст")} ${num("threshold", "Порог")}
        <select data-field="dither_mode"><option value="floyd">Флойд</option><option value="bayer" ${obj.dither_mode === "bayer" ? "selected" : ""}>Байер</option><option value="none" ${obj.dither_mode === "none" ? "selected" : ""}>Порог</option></select>
        ${mark("remove_white", "Убрать белый", obj.remove_white)}
        ${mark("invert", "Инверсия", obj.invert)}
        ${mark("flip_x", "Отразить", obj.flip_x)}
        <label>В печать<input data-flag="print" type="checkbox" ${obj.print !== false ? "checked" : ""}></label>
        <label>Обрезка X<input data-crop="x" type="number" min="0" max="1" step="0.05" value="${(obj.crop || {}).x || 0}"></label>
        <label>Y<input data-crop="y" type="number" min="0" max="1" step="0.05" value="${(obj.crop || {}).y || 0}"></label>
        <label>Доля ширины<input data-crop="w" type="number" min="0.05" max="1" step="0.05" value="${(obj.crop || {}).w ?? 1}"></label>
        <label>Доля высоты<input data-crop="h" type="number" min="0.05" max="1" step="0.05" value="${(obj.crop || {}).h ?? 1}"></label>
        <select data-field="fit"><option value="contain">Вписать</option><option value="cover" ${obj.fit === "cover" ? "selected" : ""}>Заполнить</option><option value="actual" ${obj.fit === "actual" ? "selected" : ""}>Как есть</option></select>
        <button type="button" data-act="reset-image">Исходник</button>
        <button type="button" data-act="thermal">Термо</button>
        <img id="thermal-live" alt="Монохром термопринтера" class="thermal" hidden>
      </details>`;
    }
    return place + `<details class="prop-group" open><summary>Фигура</summary>
      ${num("stroke_mm", "Линия")}
      <select data-field="fill"><option value="transparent">Без заливки</option><option value="black" ${obj.fill === "black" ? "selected" : ""}>Чёрная</option><option value="white" ${obj.fill === "white" ? "selected" : ""}>Белая</option></select>
      ${num("radius_mm", "Скругление")} ${num("opacity", "Прозрачность")}
    </details>`;
  }

  function closePhoneSheet() {
    phoneSheet = "";
    const shell = root && root.querySelector(".vps");
    if (!shell) return;
    ["add", "text", "image", "code", "props"].forEach((name) => shell.classList.remove("sheet-" + name));
  }

  function togglePhoneMenu() {
    const menu = root.querySelector("#phone-menu");
    if (!menu) return;
    menu.hidden = !menu.hidden;
    if (menu.hidden) return;
    const keys = [["grid", "Сетка"], ["phoneRulers", "Линейки"], ["guides", "Направляющие"], ["safe", "Поля"], ["bounds", "Границы"], ["distances", "Расстояния"], ["snap", "Привязка"]];
    menu.innerHTML = keys.map(([key, label]) => `<button type="button" data-pref="${key}" class="${prefs[key] ? "is-on" : ""}">${label}</button>`).join("") + `<button type="button" data-act="fit">По окну</button>`;
  }

  function onPhoneClick(event) {
    const pref = event.target.closest("#phone-menu [data-pref]");
    if (pref) {
      prefs[pref.dataset.pref] = !prefs[pref.dataset.pref];
      savePrefs();
      paintObjects();
      paintChrome();
      togglePhoneMenu();
      togglePhoneMenu();
      return;
    }
    const phone = event.target.closest("[data-phone]");
    if (phone) {
      const name = phone.dataset.phone;
      if (name === "back") { location.hash = "#/home"; return; }
      if (name === "more") { togglePhoneMenu(); return; }
      if (name === "preview") {
        closePhoneSheet();
        if (hooks.onPreview) hooks.onPreview();
        return;
      }
      phoneSheet = phoneSheet === name ? "" : name;
      if (name === "text") tool = "text";
      if (name === "image") tool = "image";
      if (name === "code") tool = "barcode";
      paintChrome();
      return;
    }
    const topAct = event.target.closest(".phone-top [data-act], #phone-menu [data-act]");
    if (!topAct) return;
    const act = topAct.dataset.act;
    if (act === "undo") restore(history, future);
    if (act === "redo") restore(future, history);
    if (act === "save" && hooks.onSave) hooks.onSave();
    if (act === "fit") fit(true);
  }

  let thermalTimer = 0;

  function scheduleThermal() {
    clearTimeout(thermalTimer);
    thermalTimer = setTimeout(() => thermalPreview(), 280);
  }

  function onContextChange(event) {
    const obj = selectedObjects()[0];
    if (!obj) return;
    if (event.target.dataset.crop) {
      pushHistory();
      obj.crop = Object.assign({ x: 0, y: 0, w: 1, h: 1 }, obj.crop || {});
      obj.crop[event.target.dataset.crop] = Number(event.target.value);
      scheduleThermal();
      return;
    }
    const field = event.target.dataset.field;
    if (!field) return;
    pushHistory();
    const numeric = ["size_pt", "y_mm", "x_mm", "w_mm", "h_mm", "line_height", "letter_spacing_mm", "module_dots", "human_pt", "rotation", "brightness", "contrast", "threshold", "stroke_mm", "radius_mm", "opacity"];
    obj[field] = numeric.includes(field) ? Number(event.target.value) : event.target.value;
    if (field === "dither_mode") obj.dither = field !== "none";
    if (["y_mm", "x_mm", "w_mm", "h_mm", "stroke_mm", "radius_mm"].includes(field)) obj[field] = snapDot(obj[field]);
    paintObjects();
    if (obj.type === "image" && ["brightness", "contrast", "threshold", "dither_mode", "fit"].includes(field)) scheduleThermal();
  }

  function onContextInput(event) {
    if (event.target.dataset.field === "value" || event.target.dataset.field === "text") {
      const obj = selectedObjects()[0];
      if (!obj) return;
      obj[event.target.dataset.field] = event.target.value;
    }
  }

  function onContextClick(event) {
    const pref = event.target.closest("[data-pref]");
    if (pref) {
      prefs[pref.dataset.pref] = !prefs[pref.dataset.pref];
      savePrefs();
      paintObjects();
      return;
    }
    const flag = event.target.closest("[data-flag]");
    const obj = selectedObjects()[0];
    if (flag && obj) {
      pushHistory();
      const key = flag.dataset.flag;
      if (flag.type === "checkbox") obj[key] = flag.checked;
      else if (key === "invert") {
        if (obj.type === "text") obj.color = obj.color === "white" ? "black" : "white";
        else obj.invert = !obj.invert;
      } else obj[key] = !obj[key];
      paintObjects();
      return;
    }
    const alignText = event.target.closest("[data-align-text]");
    if (alignText && obj) {
      pushHistory();
      obj.align = alignText.dataset.alignText;
      paintObjects();
      return;
    }
    if (event.target.closest("[data-align=label]") && obj) {
      pushHistory();
      obj.x_mm = snapDot((doc.width_mm - obj.w_mm) / 2);
      paintObjects();
      return;
    }
    if (event.target.closest("#save-btn") && hooks.onSave) {
      hooks.onSave();
      return;
    }
    if (event.target.closest("#prepare-btn") && hooks.onPrepare) {
      hooks.onPrepare();
      return;
    }
    const action = event.target.closest("[data-act]");
    if (!action) return;
    const name = action.dataset.act;
    if (name === "preview" && hooks.onPreview) hooks.onPreview();
    if (name === "fit") fit(true);
    if (name === "zoom100") { zoom = 1; applyTransform(); }
    if (name === "zoomsel") zoomSelection();
    if (name === "full") document.documentElement.requestFullscreen && document.documentElement.requestFullscreen();
    if (name === "panels") { prefs.drawer = !prefs.drawer; prefs.sideOpen = prefs.drawer; savePrefs(); paintChrome(); }
    if (name === "check") runCheck();
    if (name === "assistant") openAssistant();
    if (name === "replace") pickImage(false);
    if (name === "reset-image" && obj) {
      pushHistory();
      obj.crop = { x: 0, y: 0, w: 1, h: 1 };
      obj.brightness = 1;
      obj.contrast = 1;
      obj.threshold = 160;
      obj.invert = false;
      obj.remove_white = false;
      obj.flip_x = false;
      obj.flip_y = false;
      obj.dither_mode = "floyd";
      obj.fit = "contain";
      paintObjects();
      scheduleThermal();
    }
    if (name === "thermal") thermalPreview();
  }

  function zoomSelection() {
    const obj = selectedObjects()[0];
    if (!obj) return;
    const box = stage.getBoundingClientRect();
    zoom = Math.max(0.2, Math.min(8, Math.min((box.width - 80) / (obj.w_mm * DOT), (box.height - 80) / (obj.h_mm * DOT))));
    panX = box.width / 2 - (obj.x_mm * DOT + obj.w_mm * DOT / 2) * zoom;
    panY = box.height / 2 - (obj.y_mm * DOT + obj.h_mm * DOT / 2) * zoom;
    applyTransform();
  }

  async function runCheck() {
    const response = await fetch("/api/render", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ document: doc }) });
    const report = await response.json();
    const list = root.querySelector("#check-list");
    const items = [...(report.errors || []), ...(report.warnings || [])];
    list.innerHTML = items.length ? items.map((item) => `<button type="button" data-issue="${escapeXml(item)}">${escapeXml(item)}</button>`).join("") : `<p class="ok">Проверка не нашла ошибок.</p>`;
    list.querySelectorAll("[data-issue]").forEach((button) => {
      button.onclick = () => {
        const id = (button.dataset.issue.match(/:([a-z0-9]+)/i) || [])[1];
        if (id) { selected = new Set([id]); paintObjects(); }
      };
    });
  }

  async function thermalPreview() {
    const obj = selectedObjects()[0];
    if (!obj || obj.type !== "image") return;
    const response = await fetch("/api/image-preview", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ object: obj }) });
    const payload = await response.json();
    if (!payload.ok) { alert(payload.error || "Нет превью."); return; }
    const live = root.querySelector("#thermal-live");
    if (live) {
      live.hidden = false;
      live.src = "data:image/png;base64," + payload.png;
      return;
    }
    const box = root.querySelector("#check-list");
    if (box) box.innerHTML = `<img alt="Термопросмотр" class="thermal" src="data:image/png;base64,${payload.png}">`;
  }

  async function openAssistant() {
    const box = root.querySelector("#assistant-box");
    box.hidden = false;
    const status = await fetch("/api/assistant/status").then((response) => response.json()).catch(() => ({ label: "Помощник недоступен", status: "unavailable" }));
    box.innerHTML = `<p>${escapeXml(status.label || "")}</p>
      <textarea id="assistant-prompt" rows="3" placeholder="Например: выровняй название по центру"></textarea>
      <button type="button" id="assistant-ask">Спросить</button>
      <div id="assistant-out"></div>`;
    box.querySelector("#assistant-ask").onclick = async () => {
      box.querySelector("#assistant-out").textContent = "Помощник обрабатывает запрос.";
      const result = await fetch("/api/assistant", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ prompt: box.querySelector("#assistant-prompt").value, document: doc }) }).then((response) => response.json());
      const source = result.source === "model"
        ? "Ответ модели. Координаты прислала модель. На принтер не отправлен."
        : result.source === "instrument"
          ? "Модель выбрала функцию. Миллиметры посчитал сервер. Это не самостоятельный расчёт модели."
          : (result.model_error
            ? "Правила студии после отказа модели. Это не принятый ответ модели. На принтер не отправлено."
            : "Локальная обработка правилами. Модель не вызывалась.");
      box.querySelector("#assistant-out").innerHTML = `<p>${escapeXml(result.note || "")}</p><p class="muted">${source}</p>
        <button type="button" id="assistant-accept">Принять</button> <button type="button" id="assistant-cancel">Отменить</button>`;
      box.querySelector("#assistant-accept").onclick = () => {
        if (!result.document) return;
        pushHistory();
        doc.objects = result.document.objects || doc.objects;
        doc.variables = result.document.variables || doc.variables;
        doc.guides = result.document.guides || doc.guides;
        paintObjects();
      };
      box.querySelector("#assistant-cancel").onclick = () => { box.hidden = true; };
    };
  }

  function paintSide() {
    if (!side) return;
    const query = (side.querySelector("#layer-q") || {}).value || "";
    const rows = [...doc.objects].sort((a, b) => (b.z || 0) - (a.z || 0)).filter((obj) => !query || (obj.name || obj.type || "").toLowerCase().includes(query.toLowerCase()));
    side.innerHTML = `<div class="side-head"><strong>Слои</strong><input id="layer-q" placeholder="Поиск" value="${escapeXml(query)}"></div>
      <div class="side-actions"><button type="button" data-side="group">Группа</button><button type="button" data-side="ungroup">Разгруппировать</button><button type="button" data-side="style">Копировать вид</button><button type="button" data-side="dist-x">По горизонтали</button><button type="button" data-side="dist-y">По вертикали</button></div>
      <ol class="layers">${rows.map((obj) => `<li draggable="true" data-id="${obj.id}" class="${selected.has(obj.id) ? "is-on" : ""}">
        <button type="button" data-eye="${obj.id}" title="Видимость">${obj.hidden ? "○" : "●"}</button>
        <button type="button" data-lock="${obj.id}" title="Блокировка">${obj.locked ? "■" : "□"}</button>
        <span class="layer-name" data-id="${obj.id}">${escapeXml(obj.name || obj.type)}</span>
        <em>${escapeXml(obj.type)}</em>
      </li>`).join("")}</ol>
      <p class="muted">Точное положение в миллиметрах ставится на целые точки принтера.</p>`;
    side.querySelectorAll(".layers li").forEach((row) => {
      row.addEventListener("dragstart", (event) => event.dataTransfer.setData("text/studio-layer", row.dataset.id));
      row.addEventListener("dragover", (event) => event.preventDefault());
      row.addEventListener("drop", (event) => {
        event.preventDefault();
        const id = event.dataTransfer.getData("text/studio-layer");
        reorder(id, row.dataset.id);
      });
    });
  }

  function onSideClick(event) {
    const eye = event.target.closest("[data-eye]");
    const lock = event.target.closest("[data-lock]");
    if (eye || lock) {
      const obj = doc.objects.find((item) => item.id === (eye || lock).dataset[eye ? "eye" : "lock"]);
      if (!obj) return;
      pushHistory();
      if (eye) obj.hidden = !obj.hidden;
      else obj.locked = !obj.locked;
      if (obj.group_id) doc.objects.filter((item) => item.group_id === obj.group_id).forEach((item) => { item.hidden = obj.hidden; item.locked = obj.locked; });
      paintObjects();
      return;
    }
    const row = event.target.closest(".layers li");
    if (row && !event.target.closest("button")) {
      selected = new Set([row.dataset.id]);
      paintObjects();
    }
    const name = event.target.closest(".layer-name");
    if (name && event.detail === 2) {
      const obj = doc.objects.find((item) => item.id === name.dataset.id);
      const next = prompt("Имя объекта", obj.name || obj.type);
      if (next && obj) { obj.name = next.slice(0, 80); paintSide(); }
    }
    const action = event.target.closest("[data-side]");
    if (!action) return;
    if (action.dataset.side === "group") group(true);
    if (action.dataset.side === "ungroup") group(false);
    if (action.dataset.side === "style") copyStyle();
    if (action.dataset.side === "dist-x") distribute("x");
    if (action.dataset.side === "dist-y") distribute("y");
  }

  function onSideChange() {}

  function onSideInput(event) {
    if (event.target.id === "layer-q") paintSide();
  }

  function reorder(sourceId, targetId) {
    if (!sourceId || sourceId === targetId) return;
    const source = doc.objects.find((item) => item.id === sourceId);
    const target = doc.objects.find((item) => item.id === targetId);
    if (!source || !target) return;
    pushHistory();
    const z = source.z;
    source.z = target.z;
    target.z = z;
    paintObjects();
  }

  function group(make) {
    const objs = selectedObjects();
    if (objs.length < 2 && make) return;
    pushHistory();
    if (make) {
      const id = uid();
      objs.forEach((obj) => { obj.group_id = id; });
    } else objs.forEach((obj) => { obj.group_id = ""; });
    paintObjects();
  }

  function copyStyle() {
    const obj = selectedObjects()[0];
    if (!obj) return;
    styleBrush = JSON.parse(JSON.stringify(obj));
    ui.status.textContent = "Оформление скопировано. Выберите похожий объект и нажмите Cmd+Alt+V.";
  }

  function pasteStyle() {
    const source = styleBrush;
    const obj = selectedObjects()[0];
    if (!source || !obj || source.type !== obj.type) return;
    pushHistory();
    ["font", "size_pt", "bold", "italic", "align", "valign", "fill", "color", "stroke_mm", "dither_mode", "threshold", "brightness", "contrast"].forEach((key) => {
      if (source[key] !== undefined) obj[key] = source[key];
    });
    paintObjects();
  }

  function pushHistory() {
    history.push(JSON.stringify({ objects: doc.objects, guides: doc.guides, variables: doc.variables }));
    if (history.length > 40) history.shift();
    future = [];
  }

  function restore(stack, other) {
    const raw = stack.pop();
    if (!raw) return;
    other.push(JSON.stringify({ objects: doc.objects, guides: doc.guides, variables: doc.variables }));
    const data = JSON.parse(raw);
    doc.objects = data.objects;
    doc.guides = data.guides || [];
    doc.variables = data.variables || [];
    paintObjects();
  }

  function duplicate() {
    const copies = selectedObjects().map((obj) => Object.assign(JSON.parse(JSON.stringify(obj)), { id: uid(), x_mm: snapDot(obj.x_mm + 2), y_mm: snapDot(obj.y_mm + 2) }));
    if (!copies.length) return;
    pushHistory();
    doc.objects.push(...copies);
    selected = new Set(copies.map((obj) => obj.id));
    paintObjects();
  }

  function removeSelected() {
    if (!selected.size) return;
    pushHistory();
    doc.objects = doc.objects.filter((obj) => !selected.has(obj.id) || obj.locked);
    selected = new Set();
    paintObjects();
  }

  function nudge(dx, dy) {
    pushHistory();
    selectedObjects().forEach((obj) => {
      if (obj.locked) return;
      obj.x_mm = snapDot(obj.x_mm + dx);
      obj.y_mm = snapDot(obj.y_mm + dy);
    });
    paintObjects();
  }

  function onKey(event) {
    if (!root || event.target.closest("input, textarea, select")) return;
    if (event.code === "Space") { space = true; event.preventDefault(); }
    if (event.key === "Alt") alt = true;
    const meta = event.metaKey || event.ctrlKey;
    if (meta && event.key.toLowerCase() === "z") { event.preventDefault(); event.shiftKey ? restore(future, history) : restore(history, future); }
    if (meta && event.key.toLowerCase() === "d") { event.preventDefault(); duplicate(); }
    if (meta && event.key.toLowerCase() === "c") { localStorage.setItem("integra-clip", JSON.stringify(selectedObjects())); }
    if (meta && event.key.toLowerCase() === "x") { localStorage.setItem("integra-clip", JSON.stringify(selectedObjects())); removeSelected(); }
    if (meta && event.key.toLowerCase() === "v" && event.altKey) { event.preventDefault(); pasteStyle(); }
    if (meta && event.key.toLowerCase() === "v" && !event.altKey) pasteClip();
    if (meta && event.key.toLowerCase() === "g") { event.preventDefault(); group(!event.shiftKey); }
    if (event.key === "Delete" || event.key === "Backspace") removeSelected();
    if (event.key.startsWith("Arrow")) {
      event.preventDefault();
      const step = event.shiftKey ? 1 : 0.125;
      const map = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
      nudge(...map[event.key]);
    }
    if (event.key === "g" && !meta) { prefs.grid = !prefs.grid; savePrefs(); paintObjects(); }
  }

  function onKeyUp(event) {
    if (event.code === "Space") space = false;
    if (event.key === "Alt") alt = false;
  }

  function pasteClip() {
    const raw = localStorage.getItem("integra-clip");
    if (!raw) return;
    const copies = JSON.parse(raw).map((obj) => Object.assign(obj, { id: uid(), x_mm: snapDot(obj.x_mm + 2), y_mm: snapDot(obj.y_mm + 2) }));
    pushHistory();
    doc.objects.push(...copies);
    selected = new Set(copies.map((obj) => obj.id));
    paintObjects();
  }

  function onMenu(event) {
    const hit = event.target.closest(".obj");
    if (!hit) return;
    event.preventDefault();
    selected = new Set([hit.dataset.id]);
    ui.menu.hidden = false;
    ui.menu.style.left = event.clientX + "px";
    ui.menu.style.top = event.clientY + "px";
    ui.menu.innerHTML = ["Дублировать", "Удалить", "Блокировать", "На передний план", "Копировать вид"].map((label) => `<button type="button">${label}</button>`).join("");
    ui.menu.querySelectorAll("button").forEach((button) => {
      button.onclick = () => {
        const label = button.textContent;
        if (label === "Дублировать") duplicate();
        if (label === "Удалить") removeSelected();
        if (label === "Блокировать") { const obj = selectedObjects()[0]; if (obj) obj.locked = !obj.locked; paintObjects(); }
        if (label === "На передний план") { const obj = selectedObjects()[0]; if (obj) obj.z = Math.max(...doc.objects.map((item) => item.z || 0)) + 1; paintObjects(); }
        if (label === "Копировать вид") copyStyle();
        ui.menu.hidden = true;
      };
    });
  }

  window.addEventListener("paste", async (event) => {
    if (!root) return;
    const items = event.clipboardData && event.clipboardData.items;
    if (!items) return;
    for (const item of items) {
      if (item.type.startsWith("image/")) {
        const file = item.getAsFile();
        const body = new FormData();
        body.append("file", file, "clipboard.png");
        const response = await fetch("/api/assets", { method: "POST", body });
        const payload = await response.json();
        if (!payload.id) return;
        pushHistory();
        doc.objects.push({ id: uid(), type: "image", name: "Из буфера", asset_id: payload.id, x_mm: 4, y_mm: nextY(24), w_mm: 30, h_mm: 20, z: doc.objects.length + 1, fit: "contain", dither_mode: "floyd", print: true, brightness: 1, contrast: 1, threshold: 160 });
        paintObjects();
      }
    }
  });

  function paintStatus() {
    if (!ui || !doc) return;
    const obj = selectedObjects()[0];
    const where = obj ? `${obj.w_mm.toFixed(2)} × ${obj.h_mm.toFixed(2)} мм, x ${obj.x_mm.toFixed(2)}, y ${obj.y_mm.toFixed(2)}` : "Ничего не выбрано";
    ui.status.textContent = `Масштаб ${Math.round(zoom * 100)}%. ${where}. ${Math.round(doc.width_mm)}×${Math.round(doc.height_mm)} мм.`;
  }

  function distribute(axis) {
    const objs = selectedObjects().slice().sort((a, b) => a[axis === "x" ? "x_mm" : "y_mm"] - b[axis === "x" ? "x_mm" : "y_mm"]);
    if (objs.length < 3) return;
    pushHistory();
    const first = objs[0];
    const last = objs[objs.length - 1];
    const span = axis === "x" ? last.x_mm - first.x_mm : last.y_mm - first.y_mm;
    objs.forEach((obj, index) => {
      const value = (axis === "x" ? first.x_mm : first.y_mm) + span * index / (objs.length - 1);
      obj[axis === "x" ? "x_mm" : "y_mm"] = snapDot(value);
    });
    paintObjects();
  }

  window.IntegraEditor = {
    mount, unmount, setZoom,
    get document() { return doc; },
    distribute
  };
})();
