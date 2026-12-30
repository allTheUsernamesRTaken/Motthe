"use strict";
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const NS = "http://www.w3.org/2000/svg";
const S = { info: null, id: null, proj: null, page: null, sel: null, line: null, mode: "select", view: "result", v: { s: 1, x: 0, y: 0 }, undo: [], report: null, busy: 0, hit: null };
const uid = p => p + Math.random().toString(16).slice(2, 10);

function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (k in e && k !== "list") e[k] = v; else e.setAttribute(k, v);
  }
  e.append(...kids.flat().filter(k => k != null && k !== false));
  return e;
}
function sv(tag, attrs) { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; }
let toastTimer;
function toast(msg, ms = 6000) { const t = $("#toast"); t.replaceChildren(...[].concat(msg)); t.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => t.hidden = true, ms); }

async function api(path, opt = {}) {
  const o = { method: opt.method || (opt.json || opt.body ? "POST" : "GET"), headers: { "X-Motthe": "1" } };
  if (opt.json) { o.body = JSON.stringify(opt.json); o.headers["Content-Type"] = "application/json"; }
  if (opt.body) o.body = opt.body;
  let r;
  try { r = await fetch(path, o); } catch { throw Error("Motthe is not answering. Is it still running in the terminal?"); }
  const d = await r.json();
  if (!r.ok) { const e = Error(d.error || r.statusText); e.status = r.status; throw e; }
  return d;
}
async function job(path, json) {
  const { job } = await api(path, { json });
  for (;;) {
    await new Promise(r => setTimeout(r, 500));
    const j = await api("/api/job/" + job);
    if (j.state === "done") return j.result;
    if (j.state === "failed") throw Error(j.error);
  }
}

/* ---------- start screen ---------- */
async function start() {
  S.info = await api("/api/info");
  S.id = S.proj = null;
  $("#app").hidden = true; $("#start").hidden = false; document.title = "Motthe";
  const row = (p, go) => el("li", {}, el("button", { onclick: go }, el("span", {}, p.name), el("small", {}, p.pages != null ? `${p.pages} page${p.pages === 1 ? "" : "s"}` : "")));
  $("#projects").replaceChildren(...(S.info.projects.length ? S.info.projects.map(p => row(p, () => go(p.id))) : [el("li", { class: "hint" }, "Nothing yet.")]));
  $("#examples").replaceChildren(...S.info.examples.map(p => row(p, async () => { toast("Opening the example. The first time, its scan has to be downloaded, which can take a minute.", 60000); await guard(async () => go((await job("/api/example/" + p.id, {})).id)); })));
}
const guard = async f => { try { return await f(); } catch (e) { toast(e.message, 10000); } };
const go = id => { $("#toast").hidden = true; location.hash = id; };
async function openFiles(files, into) {
  files = [...files].filter(f => /\.(jpe?g|png|tiff?|webp|bmp)$/i.test(f.name)).sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
  if (!files.length) return toast("No images found. Motthe reads JPEG, PNG, TIFF, WebP and BMP.");
  await guard(async () => {
    const id = into || (await api("/api/new", { json: { name: files.length > 1 && files[0].webkitRelativePath ? files[0].webkitRelativePath.split("/")[0] : files[0].name.replace(/\.[^.]+$/, "") } })).id;
    let last;
    for (const [i, f] of files.entries()) { toast(`Opening ${f.name} (${i + 1} of ${files.length})`); last = (await api(`/api/project/${id}/upload?name=${encodeURIComponent(f.name)}`, { body: f })).page; }
    $("#toast").hidden = true;
    into ? await load(id, last) : go(id);
  });
}

/* ---------- project ---------- */
const page = () => S.proj.pages.find(p => p.id === S.page);
const region = () => S.sel && S.sel.type === "region" ? page().regions.find(r => r.id === S.sel.id) : null;
async function load(id, pageId) {
  const p = await api("/api/project/" + id);
  S.id = id; S.proj = p; S.undo = [];
  $("#start").hidden = true; $("#app").hidden = false;
  $("#projectName").value = p.name; document.title = p.name + " · Motthe";
  if (!p.pages.length) { toast("This project has no pages yet. Add a scan."); S.page = null; $("#pages").replaceChildren(); $("#panel").replaceChildren(); return; }
  showPage(pageId && p.pages.some(x => x.id === pageId) ? pageId : S.page && p.pages.some(x => x.id === S.page) ? S.page : p.pages[0].id);
}
function pagesNav() {
  $("#pages").replaceChildren(...(S.proj.pages.length > 1 ? S.proj.pages.map(p => el("button", { "aria-pressed": p.id === S.page, onclick: () => showPage(p.id) }, p.name)) : []));
}
function showPage(id) {
  const fresh = S.page !== id || !$("#left img").src.includes(id);
  S.page = id; S.report = null; S.hit = null;
  const pg = page();
  S.sel = S.sel && [...pg.regions, ...pg.protected].some(x => x.id === S.sel.id) ? S.sel : pg.regions[0] ? { type: "region", id: pg.regions[0].id } : null; S.line = null;
  pagesNav();
  for (const p of ["#left", "#right"]) { const g = $(p + " svg"); g.setAttribute("width", pg.width); g.setAttribute("height", pg.height); g.setAttribute("viewBox", `0 0 ${pg.width} ${pg.height}`); const i = $(p + " img"); i.width = pg.width; i.height = pg.height; }
  if (fresh) { const u = `/api/project/${S.id}/page/${id}/image/original`; $("#left img").src = u; $("#right img").src = u; fit(); }
  draw(); panel(); refresh();
}
let saveTimer, saving = null;
function snap() { const now = JSON.stringify({ ...S.proj, rev: 0 }); if (S.undo.at(-1) !== now) { S.undo.push(now); if (S.undo.length > 60) S.undo.shift(); } $("#undo").disabled = false; }
function changed(redraw = true) {
  $("#saved").textContent = "Unsaved changes"; clearTimeout(saveTimer); saveTimer = setTimeout(() => save(), 550);
  if (redraw) draw();
}
async function save() {
  clearTimeout(saveTimer);
  if (saving) { await saving; return save(); }
  const id = S.id;
  saving = (async () => {
    try {
      const body = JSON.parse(JSON.stringify(S.proj));
      const r = await api("/api/project/" + id, { method: "PUT", json: body });
      if (S.id !== id) return; S.proj.rev = r.rev; $("#saved").textContent = "Saved";
    } catch (e) {
      if (e.status === 409) { toast("This project was changed in another window. Showing the newest version."); await load(S.id); } else { $("#saved").textContent = "Not saved"; toast(e.message); }
    }
  })();
  await saving; saving = null; refresh();
}
let refreshing = 0;
async function refresh() {
  if (!S.page) return;
  const mine = ++refreshing, pg = S.page, v = S.proj.rev, base = `/api/project/${S.id}/page/${pg}`;
  busy("Updating");
  try {
    const rep = await api(base + "/report");
    if (mine !== refreshing) return;
    S.report = rep;
    const i = new Image(); i.src = `${base}/image/${S.view}?v=${v}`; await i.decode();
    if (mine !== refreshing) return;
    $("#right img").src = i.src; drawIssues(); live();
  } catch (e) { if (mine === refreshing) toast(e.message); }
  if (mine === refreshing) busy("");
}
function busy(t) { const b = $("#busy"); t = S.task || t; b.hidden = !t; b.textContent = t; }
function undo() {
  if (!S.undo.length) return;
  const rev = S.proj.rev; S.proj = { ...JSON.parse(S.undo.pop()), rev }; $("#undo").disabled = !S.undo.length;
  if (S.sel && ![...page().regions, ...page().protected].some(x => x.id === S.sel.id)) S.sel = null;
  pagesNav(); changed(); panel();
}

/* ---------- view ---------- */
function applyView() { for (const s of $$(".stage")) s.style.transform = `translate(${S.v.x}px,${S.v.y}px) scale(${S.v.s})`; for (const h of $$("svg .h")) h.setAttribute("r", 6 / S.v.s); }
function fit() { const b = $("#left").getBoundingClientRect(), p = page(); const s = Math.min(b.width / p.width, b.height / p.height) * .97; S.v = { s, x: (b.width - p.width * s) / 2, y: (b.height - p.height * s) / 2 }; applyView(); }
function zoom(f, cx, cy) { const b = $("#left").getBoundingClientRect(); cx ??= b.width / 2; cy ??= b.height / 2; const s = Math.min(8, Math.max(.05, S.v.s * f)), k = s / S.v.s; S.v = { s, x: cx - (cx - S.v.x) * k, y: cy - (cy - S.v.y) * k }; applyView(); }
function look(box, pad = 90) { const b = $("#left").getBoundingClientRect(), w = box[2] - box[0] + 2 * pad, h = box[3] - box[1] + 2 * pad, s = Math.min(3, b.width / w, b.height / h); S.v = { s, x: b.width / 2 - (box[0] + box[2]) / 2 * s, y: b.height / 2 - (box[1] + box[3]) / 2 * s }; applyView(); }
const bbox = poly => [Math.min(...poly.map(p => p[0])), Math.min(...poly.map(p => p[1])), Math.max(...poly.map(p => p[0])), Math.max(...poly.map(p => p[1]))];
const at = (pane, e) => { const b = pane.getBoundingClientRect(); return [(e.clientX - b.left - S.v.x) / S.v.s, (e.clientY - b.top - S.v.y) / S.v.s]; };

/* ---------- overlay ---------- */
function draw() {
  const g = $("#left svg"), pg = page(); g.replaceChildren();
  if (!pg) return;
  pg.regions.forEach((r, i) => {
    const on = S.sel?.id === r.id;
    g.append(sv("polygon", { points: r.polygon.join(" "), class: "r" + (on ? " sel" : "") + (r.mode === "keep" ? " keep" : ""), "data-id": r.id, "data-type": "region" }));
    r.lines.forEach(l => g.append(sv("line", { x1: l.x0, y1: l.y0, x2: l.x1, y2: l.y1, class: "l " + l.kind + (on ? " on" : "") + (S.line === l.id ? " focus" : "") })));
    const [x, y] = [Math.min(...r.polygon.map(p => p[0])), Math.min(...r.polygon.map(p => p[1]))];
    g.append(sv("rect", { x: x - 32, y, width: 28, height: 28, rx: 4, class: "nb" })); const t = sv("text", { x: x - 18, y: y + 21, "text-anchor": "middle", class: "n" }); t.textContent = i + 1; g.append(t);
  });
  pg.protected.forEach(k => g.append(sv("polygon", { points: k.polygon.join(" "), class: `k ${k.kind}` + (S.sel?.id === k.id ? " sel" : ""), "data-id": k.id, "data-type": "protected" })));
  const s = selected();
  if (s) {
    const r = region();
    if (r) r.lines.forEach(l => {
      g.append(sv("line", { x1: l.x0, y1: l.y0, x2: l.x1, y2: l.y1, class: "lh", "data-line": l.id }));
      for (const e of [0, 1]) g.append(sv("circle", { cx: l["x" + e], cy: l["y" + e], r: 6 / S.v.s, class: "h", "data-line": l.id, "data-end": e }));
    });
    s.polygon.forEach((p, i) => g.append(sv("circle", { cx: p[0], cy: p[1], r: 6 / S.v.s, class: "h", "data-corner": i })));
  }
}
const selected = () => S.sel && [...page().regions, ...page().protected].find(x => x.id === S.sel.id);
function drawIssues() {
  const g = $("#right svg"); g.replaceChildren();
  if (!S.report || !$("#marks").checked || S.view !== "result") { if (S.hit) g.append(box(S.hit, "hit")); return; }
  S.report.issues.filter(i => i.box).forEach(i => g.append(box(i.box, i.level)));
  if (S.hit) g.append(box(S.hit, "hit"));
}
const box = (b, c) => sv("rect", { x: b[0] - 2, y: b[1] - 2, width: b[2] - b[0] + 4, height: b[3] - b[1] + 4, class: "iss " + c });
function select(type, id, line = null) { const same = S.sel?.id === id; S.sel = id ? { type, id } : null; S.line = line; draw(); if (!same) panel(); }

/* ---------- pointer ---------- */
function isRect(p) { return p.length === 4 && p[0][1] === p[1][1] && p[1][0] === p[2][0] && p[2][1] === p[3][1] && p[3][0] === p[0][0]; }
const clampPt = ([x, y]) => [Math.round(Math.max(0, Math.min(page().width, x))), Math.round(Math.max(0, Math.min(page().height, y)))];
for (const pane of [$("#left"), $("#right")]) {
  pane.addEventListener("wheel", e => { e.preventDefault(); const b = pane.getBoundingClientRect(); zoom(Math.exp(-e.deltaY * .0015), e.clientX - b.left, e.clientY - b.top); }, { passive: false });
  pane.addEventListener("pointerdown", e => {
    if (!S.page || e.button > 1) return;
    document.activeElement?.blur?.();
    pane.setPointerCapture(e.pointerId);
    const t = e.target, a = at(pane, e), left = pane.id === "left"; let move, end = () => { };
    const s = selected();
    if (left && S.mode !== "select" && e.button === 0) {
      const shape = { id: uid(S.mode === "region" ? "r" : "k"), polygon: [a, a, a, a] };
      const ghost = sv("polygon", { class: S.mode === "region" ? "r sel" : "k sel" }); $("#left svg").append(ghost);
      move = p => { shape.polygon = [[a[0], a[1]], [p[0], a[1]], [p[0], p[1]], [a[0], p[1]]].map(clampPt); ghost.setAttribute("points", shape.polygon.join(" ")); };
      end = () => {
        const [x0, y0, x1, y1] = bbox(shape.polygon); const kind = S.mode; setMode("select");
        if (x1 - x0 < 12 || y1 - y0 < 12) return draw();
        shape.polygon = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]; snap();
        if (kind === "region") { page().regions.push({ ...shape, mode: "replace", english: "", english_status: "empty", source_status: "empty", lines: guessLines(x0, y0, x1, y1) }); }
        else page().protected.push({ ...shape, kind: "manual" });
        select(kind === "region" ? "region" : "protected", shape.id); changed();
      };
    } else if (left && t.dataset.corner != null && s) {
      snap(); const i = +t.dataset.corner, rect = isRect(s.polygon) && !e.altKey;
      move = p => { p = clampPt(p); if (rect) { const [h, v] = [[3, 1], [2, 0], [1, 3], [0, 2]][i]; const nx = i === 0 || i === 3 ? [0, 3] : [1, 2], ny = i < 2 ? [0, 1] : [2, 3]; nx.forEach(k => s.polygon[k][0] = p[0]); ny.forEach(k => s.polygon[k][1] = p[1]); } else s.polygon[i] = p; draw(); };
      end = () => changed();
    } else if (left && t.dataset.line && s) {
      snap(); const l = s.lines.find(l => l.id === t.dataset.line), o = { ...l }; focusLine(l.id);
      move = p => {
        const dx = p[0] - a[0], dy = p[1] - a[1];
        if (t.dataset.end == null) { l.y0 = Math.round((o.y0 + dy) * 2) / 2; l.y1 = Math.round((o.y1 + dy) * 2) / 2; }
        else { l["x" + t.dataset.end] = Math.round(o["x" + t.dataset.end] + dx); l["y" + t.dataset.end] = Math.round((o["y" + t.dataset.end] + dy) * 2) / 2; }
        draw();
      };
      end = () => changed();
    } else if (left && t.dataset.id && S.sel?.id === t.dataset.id && e.button === 0) {
      const o = JSON.parse(JSON.stringify(s)); let moved = false;
      move = p => { const dx = Math.round(p[0] - a[0]), dy = Math.round(p[1] - a[1]); if (!moved && Math.hypot(dx, dy) * S.v.s < 4) return; if (!moved) { snap(); moved = true; } s.polygon = o.polygon.map(q => [q[0] + dx, q[1] + dy]); s.lines?.forEach((l, i) => { const q = o.lines[i]; l.x0 = q.x0 + dx; l.x1 = q.x1 + dx; l.y0 = q.y0 + dy; l.y1 = q.y1 + dy; }); draw(); };
      end = () => { if (moved) changed(); };
    } else {
      const o = { ...S.v }, sx = e.clientX, sy = e.clientY; pane.classList.add("panning"); let moved = false;
      move = (p, ev) => { moved ||= Math.hypot(ev.clientX - sx, ev.clientY - sy) > 4; if (moved) { S.v = { ...o, x: o.x + ev.clientX - sx, y: o.y + ev.clientY - sy }; applyView(); } };
      end = () => { pane.classList.remove("panning"); if (!moved && left) t.dataset.id ? select(t.dataset.type, t.dataset.id) : select(null, null); };
    }
    const mv = ev => move(at(pane, ev), ev), up = () => { pane.removeEventListener("pointermove", mv); pane.removeEventListener("pointerup", up); pane.removeEventListener("pointercancel", up); end(); };
    pane.addEventListener("pointermove", mv); pane.addEventListener("pointerup", up); pane.addEventListener("pointercancel", up);
  });
}
$("#left").addEventListener("dblclick", e => {  // add a corner on the nearest edge of the selected shape
  const s = selected(); if (!s || e.target.dataset.id !== s.id) return;
  const [x, y] = at($("#left"), e); let best = [1e9];
  s.polygon.forEach((p, i) => { const q = s.polygon[(i + 1) % s.polygon.length], dx = q[0] - p[0], dy = q[1] - p[1], t = Math.max(0, Math.min(1, ((x - p[0]) * dx + (y - p[1]) * dy) / (dx * dx + dy * dy || 1))), d = Math.hypot(x - p[0] - t * dx, y - p[1] - t * dy); if (d < best[0]) best = [d, i]; });
  if (best[0] * S.v.s < 14) { snap(); s.polygon.splice(best[1] + 1, 0, clampPt([x, y])); changed(); }
});
function pitch() { const g = []; page().regions.forEach(r => r.lines.forEach((l, i) => i && g.push(l.y0 - r.lines[i - 1].y0))); g.sort((a, b) => a - b); const m = g[g.length >> 1]; return m > 8 ? m : (page().letter_height || 34) * 1.56; }
function guessLines(x0, y0, x1, y1) {
  const h = page().letter_height ||= 34, p = pitch(), out = []; let y = y0 + 1.32 * h;
  if (y > y1) y = y1 - .2 * h;
  for (; y <= y1 - .15 * h || !out.length; y += p) { out.push({ id: uid("l"), kind: "text", x0: Math.round(x0 + .2 * h), x1: Math.round(x1 - .3 * h), y0: Math.round(y), y1: Math.round(y), source: "" }); if (out.length > 60) break; }
  return out;
}
function setMode(m) { S.mode = m; $$("#modes button").forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === m)); $("#left").classList.toggle("draw", m !== "select"); }
function remove() { const s = selected(); if (!s) return; snap(); const pg = page(); pg.regions = pg.regions.filter(r => r.id !== s.id); pg.protected = pg.protected.filter(r => r.id !== s.id); S.sel = null; changed(); panel(); }

/* ---------- side panel ---------- */
const CHIP = { empty: "Empty", draft: "Machine draft", edited: "Edited, not checked", checked: "Checked" };
const chip = s => el("span", { class: "chip " + (s || "empty") }, CHIP[s || "empty"]);
function panel() {
  const p = $("#panel"), pg = page(); if (!pg) return;
  const keep = p.scrollTop, r = region(), tr = S.info.translators[0];
  const hasText = pg.regions.some(r => r.lines.some(l => (l.source || "").trim()));
  const step = (label, note, fn, off) => el("div", {}, el("button", { onclick: fn, disabled: !!off || !!S.task, style: "width:100%" }, label), el("small", {}, off || note));
  p.replaceChildren(
    el("section", {}, el("div", { class: "steps" },
      step(pg.regions.length ? "1. Find text again" : "1. Find text and artwork", S.info.ocr ? "Proposes regions, lines, order and protected areas. Correct them on the scan." : "Uses the built-in line finder. Correct the result on the scan.", findText),
      step("2. Read the source text", "Drafts a transcription. Checked regions are left alone.", () => run("Reading the page", "read", {}), !pg.regions.length ? "Needs a text region first." : !S.info.ocr && "Automatic reading is not installed. Type or paste the text below."),
      step("3. Draft the English", tr ? tr.note : "", () => run("Translating", "translate", { backend: tr.id }), !tr ? "No translation service found. Type or paste the English below." : !hasText && "Needs source text first.")),
      ...(pg.notes || []).map(n => el("p", { class: "note" }, n))),
    el("section", {}, el("div", { class: "head" }, el("h3", {}, "Reading order")),
      ...pg.regions.map((q, i) => el("div", { class: "reg" + (S.sel?.id === q.id ? " sel" : "") }, el("span", { class: "num" }, i + 1),
        el("button", { class: "name", onclick: () => { select("region", q.id); look(bbox(q.polygon), 60); } }, q.mode === "keep" ? "Left as it is" : q.english || (q.lines.find(l => l.source)?.source ?? "No text yet")), chip(q.mode === "keep" ? "empty" : q.english_status),
        el("button", { class: "mini", title: "Earlier", "aria-label": "Move earlier", disabled: !i, onclick: () => reorder(i, -1) }, "↑"), el("button", { class: "mini", title: "Later", "aria-label": "Move later", disabled: i === pg.regions.length - 1, onclick: () => reorder(i, 1) }, "↓"))),
      !pg.regions.length && el("p", { class: "hint" }, "No text regions. The page will be exported unchanged.")),
    r ? regionPanel(r) : S.sel ? protectedPanel(selected()) : el("p", { class: "hint" }, "Click a region or protected area on the scan to edit it. Drag its corners to reshape it, or press Delete to remove it. Everything outside the blue regions stays untouched."),
    settingsPanel());
  p.scrollTop = keep; live();
}
function reorder(i, d) { snap(); const a = page().regions;[a[i], a[i + d]] = [a[i + d], a[i]]; changed(); panel(); }
function protectedPanel(k) {
  return el("section", {}, el("div", { class: "head" }, el("h3", {}, "Protected area")), el("p", { class: "hint" }, "Nothing inside is erased or written over, and pen-work growing out of it is kept too."),
    el("button", { onclick: remove }, "Remove protection"));
}
function setStatus(r, key, v) { r[key] = v; }
function regionPanel(r) {
  const n = page().regions.indexOf(r) + 1, box = el("section", { id: "detail" });
  const strip = el("canvas", { class: "strip", hidden: true });
  const srcChip = chip(r.source_status), engChip = chip(r.english_status);
  const mark = (c, s) => { c.className = "chip " + s; c.textContent = CHIP[s]; };
  const check = (key, c, label) => { const b = el("button", { onclick: () => { snap(); r[key] = r[key] === "checked" ? "edited" : "checked"; mark(c, r[key]); b.textContent = r[key] === "checked" ? "Reopen" : label; changed(); } }, r[key] === "checked" ? "Reopen" : label); return b; };
  const lines = r.lines.map((l, i) => {
    if (l.kind === "blank") return el("div", { class: "line" }, el("span", { class: "no" }, i + 1), el("span", { class: "hint" }, "Blank ruled line, free for English"), el("button", { class: "mini", onclick: () => dropLine(r, i), "aria-label": "Remove line " + (i + 1) }, "×"));
    const doubt = el("div", { class: "doubt" }); showDoubt(doubt, l);
    const inp = el("input", { value: l.source || "", spellcheck: false, "aria-label": `Source line ${i + 1}`, "data-line": l.id,
      onfocus: () => { snap(); S.line = l.id; draw(); drawStrip(strip, l); },
      oninput: () => { l.source = inp.value; delete l.conf; doubt.replaceChildren(); if (r.source_status !== "edited") { r.source_status = "edited"; mark(srcChip, "edited"); } changed(false); },
      onpaste: e => { const t = e.clipboardData.getData("text").replace(/\r/g, "").replace(/\n+$/, ""); if (!t.includes("\n")) return; e.preventDefault(); const rows = t.split("\n"), tl = r.lines.filter(x => x.kind === "text"), k = tl.indexOf(l); rows.forEach((s, j) => { if (tl[k + j]) { tl[k + j].source = s.trim(); delete tl[k + j].conf; } }); r.source_status = "edited"; changed(); panel(); if (rows.length > tl.length - k) toast(`${rows.length - tl.length + k} pasted lines had no line on the page. Add lines, or check the paste.`); } });
    return el("div", { class: "line" }, el("span", { class: "no" }, i + 1), inp, el("button", { class: "mini", title: "Remove this line", "aria-label": "Remove line " + (i + 1), onclick: () => dropLine(r, i) }, "×"), doubt);
  });
  const ta = el("textarea", { value: r.english || "", id: "english", spellcheck: true, "aria-label": "Modern English", onfocus: snap,
    oninput: () => { r.english = ta.value; const s = ta.value.trim() ? "edited" : "empty"; if (r.english_status !== s) { r.english_status = s; mark(engChip, s); } changed(false); } });
  const unsure = (r.uncertain || []);
  box.append(...[
    el("div", { class: "head" }, el("h3", {}, `Region ${n}`), el("label", { class: "check" }, el("input", { type: "checkbox", checked: r.mode === "keep", onchange: e => { snap(); r.mode = e.target.checked ? "keep" : "replace"; changed(); panel(); } }), "Leave as it is")),
    el("div", { class: "head" }, el("h3", {}, "Source text"), srcChip, check("source_status", srcChip, "Mark checked")),
    strip, ...lines,
    el("div", { class: "row" }, el("button", { onclick: () => addLine(r, "blank") }, "Add blank line below"), el("button", { onclick: () => addLine(r, "text") }, "Add written line")),
    el("p", { class: "hint" }, "Highlighted letters are ones the reader was unsure of. You can paste several lines at once."),
    r.expanded && el("details", {}, el("summary", {}, `Expanded reading${r.language ? " (" + r.language + ")" : ""}`), el("p", {}, r.expanded)),
    unsure.length > 0 && el("details", { open: r.english_status !== "checked" }, el("summary", {}, `${unsure.length} uncertain reading${unsure.length > 1 ? "s" : ""}`), ...unsure.map(u => el("p", { class: "note" }, el("b", {}, u.source), " ", u.note))),
    el("div", { class: "head", style: "margin-top:12px" }, el("h3", {}, "Modern English"), engChip, check("english_status", engChip, "Mark checked")),
    ta, (r.alternatives || []).length > 0 && el("details", {}, el("summary", {}, `${r.alternatives.length} other wording${r.alternatives.length > 1 ? "s" : ""}`),
      ...r.alternatives.map((a, i) => el("p", {}, a, " ", el("button", { class: "mini", onclick: () => { snap(); r.alternatives[i] = r.english; r.english = a; r.english_status = "draft"; changed(); panel(); } }, "Use this")))),
    el("div", { class: "meter", id: "meter" }), el("p", { class: "hint" }, "Press Enter to force a line break. Everything else is broken evenly for you."),
    el("div", { id: "live" }), el("div", { class: "row", style: "margin-top:10px;flex-wrap:wrap" }, S.info.translators[0] && el("button", { onclick: () => run("Translating", "translate", { backend: S.info.translators[0].id, region: r.id }) }, "Redraft region"), S.info.translators[0] && (r.english || "").trim() && el("button", { onclick: () => run("Shortening", "shorten", { region: r.id }) }, "Make it shorter"), el("button", { onclick: remove }, "Delete region"))].filter(Boolean));
  return box;
}
function showDoubt(d, l) {
  if (!l.conf || !l.conf.some((c, i) => c < .7 && l.source[i]?.trim())) return d.replaceChildren();
  d.replaceChildren(...[...l.source].map((ch, i) => (l.conf[i] ?? 1) < .7 && ch.trim() ? el("mark", { title: `Confidence ${Math.round(l.conf[i] * 100)}%` }, ch) : ch));
}
function drawStrip(c, l) {
  const h = page().letter_height || 34, x = Math.max(0, Math.min(l.x0, l.x1) - .4 * h), w = Math.min(page().width - x, Math.abs(l.x1 - l.x0) + .8 * h), y = Math.max(0, Math.min(l.y0, l.y1) - 1.5 * h), H = 2.2 * h + Math.abs(l.y1 - l.y0);
  c.hidden = false; c.width = 1100; c.height = Math.round(1100 * H / w); c.getContext("2d").drawImage($("#left img"), x, y, w, H, 0, 0, c.width, c.height);
}
function focusLine(id) { S.line = id; const i = $(`#panel input[data-line="${id}"]`), l = region()?.lines.find(l => l.id === id); if (i && l) { drawStrip($("canvas.strip"), l); i.scrollIntoView({ block: "nearest" }); } }
function dropLine(r, i) { snap(); r.lines.splice(i, 1); changed(); panel(); }
function addLine(r, kind) {
  snap(); const last = r.lines.at(-1), p = pitch(), h = page().letter_height || 34, b = bbox(r.polygon);
  const wide = r.lines.length ? [Math.min(...r.lines.map(l => l.x0)), Math.max(...r.lines.map(l => l.x1))] : [b[0] + .2 * h, b[2] - .3 * h];
  const y0 = last ? last.y0 + p : b[1] + 1.3 * h, y1 = last ? last.y1 + p : y0; const l = { id: uid("l"), kind, x0: Math.round(wide[0]), x1: Math.round(wide[1]), y0, y1, source: "" };
  const at = kind === "text" ? r.lines.filter(x => x.kind === "text").length : r.lines.length;
  if (kind === "text" && at < r.lines.length) { r.lines[at].kind = "text"; } else r.lines.push(l);
  const need = Math.max(...r.lines.map(l => Math.max(l.y0, l.y1))) + .52 * h; if (need > b[3]) { const m = b[3]; r.polygon.forEach(q => { if (q[1] === m) q[1] = Math.min(page().height, Math.round(need)); }); }
  changed(); panel();
}
function live() {
  const r = region(), box = $("#live"), m = $("#meter"), info = r && S.report?.regions?.[r.id]; if (!box) return;
  const stubs = (S.report?.issues || []).filter(i => i.kind === "stub");
  if (!info) { m.textContent = ""; box.replaceChildren(r && !(r.english || "").trim() && r.mode !== "keep" ? el("p", { class: "note" }, "No English yet, so the original writing here stays.") : ""); return; }
  m.className = "meter" + (info.characters > info.room ? " over" : "");
  m.replaceChildren(el("span", {}, `${info.characters} characters; about ${info.room} fit at full size`), el("span", {}, `Set at ${Math.round(info.size * 100)}%`));
  const mine = S.report.issues.filter(i => i.region === r.id), out = [], n = info.letters, total = Object.values(n).reduce((a, b) => a + b, 0);
  const jump = i => el("button", { class: "issue " + i.level, onclick: () => { S.hit = i.box; drawIssues(); i.box && look(i.box, 150); } }, i.text);
  mine.filter(i => i.level === "error" || i.level === "warn").forEach(i => out.push(jump(i)));
  const fb = Object.entries(info.fallback);
  if (fb.length) out.push(el("p", { class: "hint", style: "margin:8px 0 0" }, `${fb.reduce((a, [, c]) => a + c, 0)} of ${total} letters come from the font, because the scribe's hand has no usable example: `),
    el("div", { class: "row", style: "flex-wrap:wrap" }, ...fb.map(([c, k]) => { let at = 0; const w = mine.filter(i => i.kind === "fallback" && i.text.startsWith(c + " ")); return el("button", { class: "mini", title: "Show on the page", onclick: () => { const i = w[at++ % w.length]; if (i) { S.hit = i.box; drawIssues(); look(i.box, 150); } } }, `${c} ×${k}`); })));
  if (stubs.length) out.push(...stubs.slice(0, 6).map(jump), ...(stubs.length > 6 ? [el("p", { class: "hint" }, `and ${stubs.length - 6} more like this`)] : []));
  if (!out.some(o => o.className?.includes("issue"))) out.unshift(el("p", { class: "note ok" }, "Everything fits, and nothing is cut."));
  out.push(el("details", {}, el("summary", {}, "Line breaks"), el("ol", { class: "broken" }, ...info.lines.map(l => el("li", {}, l || "(empty)")))));
  box.replaceChildren(...out);
}
function settingsPanel() {
  const st = S.proj.settings, set = (k, v) => { snap(); st[k] = v; changed(); panel(); };
  const sel = (k, opts) => el("select", { id: "set-" + k, onchange: e => set(k, e.target.value) }, ...opts.map(([v, t]) => el("option", { value: v, selected: st[k] === v }, t)));
  const fitted = st.size === "fit", cur = fitted ? Math.round((S.report?.size || 1) * 100) : Math.round(st.size * 100);
  return el("section", { style: "border:0" }, el("div", { class: "head" }, el("h3", {}, "Look")),
    el("div", { class: "setgrid" },
      el("label", { for: "set-size" }, "Letter size"), el("div", { class: "row" }, el("select", { id: "set-size", onchange: e => set("size", e.target.value === "fit" ? "fit" : Math.max(.6, Math.min(1.3, cur / 100))) }, el("option", { value: "fit", selected: fitted }, "Fit the text"), el("option", { value: "own", selected: !fitted }, "Fixed")), !fitted && el("input", { type: "number", min: 50, max: 150, value: cur, "aria-label": "Percent of original size", onchange: e => set("size", Math.max(.5, Math.min(1.5, (+e.target.value || 100) / 100))) }), !fitted && "%"),
      el("span"), el("label", { class: "check" }, el("input", { type: "checkbox", checked: st.one_size, disabled: !fitted, onchange: e => set("one_size", e.target.checked) }), "Same size in all regions of a page"),
      el("label", { for: "set-align" }, "Lines"), sel("align", [["justify", "Even right edge where natural"], ["left", "Ragged right"], ["center", "Centred"]]),
      el("label", { for: "set-letters" }, "Letter choice"), sel("letters", [["modern", "Modern spelling"], ["scribal", "Scribal (long s, u for v)"]]),
      el("span"), el("label", { class: "check" }, el("input", { type: "checkbox", checked: st.red_touches, onchange: e => set("red_touches", e.target.checked) }), "Red touches on capitals"),
      el("span", {}, "Variants"), el("button", { onclick: () => set("seed", (st.seed || 0) + 1) }, "Try other letter variants")));
}
async function run(label, what, body) {
  await save(); snap(); S.task = label; busy(); panel();
  const sel = S.sel, un = S.undo;
  await guard(async () => { await job(`/api/project/${S.id}/page/${S.page}/${what}`, body); const pg = S.page; await load(S.id, pg); S.undo = un; $("#undo").disabled = !un.length; if (sel && page()[sel.type === "region" ? "regions" : "protected"].some(x => x.id === sel.id)) select(sel.type, sel.id); });
  S.task = ""; busy(""); panel(); refresh();
}
async function findText() {
  if (page().regions.some(r => r.english || r.lines.some(l => l.source)) && !confirm("This replaces the regions and the text on this page. You can undo it. Continue?")) return;
  await run("Looking for text and artwork. This takes about ten seconds", "find", {});
}
async function doExport() {
  await save(); S.task = "Exporting"; busy();
  await guard(async () => { const r = await api(`/api/project/${S.id}/page/${S.page}/export`, { method: "POST" }); const e = r.report.issues.filter(i => i.level === "error").length; const a = el("a", { href: r.url, download: "" }, "Download"); toast([`Saved ${r.file}. ${e ? e + " problem" + (e > 1 ? "s" : "") + " still marked. " : ""}`, a], 15000); });
  S.task = ""; busy("");
}

/* ---------- wiring ---------- */
$("#pickFiles").onclick = () => $("#files").click(); $("#pickFolder").onclick = () => $("#folder").click();
let into = null; $("#files").onchange = e => { openFiles(e.target.files, into); into = null; e.target.value = ""; }; $("#folder").onchange = e => { openFiles(e.target.files); e.target.value = ""; };
$("#addPages").onclick = async () => { await save(); into = S.id; $("#files").click(); };
$("#pathForm").onsubmit = e => { e.preventDefault(); const p = $("#path").value.trim(); if (p) guard(async () => go((await api("/api/open", { json: { path: p } })).id)); };
const drop = $("#drop"); for (const t of ["dragover", "dragleave", "drop"]) drop.addEventListener(t, e => { e.preventDefault(); drop.classList.toggle("over", t === "dragover"); if (t === "drop") openFiles(e.dataTransfer.files); });
$("#home").onclick = async () => { if (S.proj) await save(); location.hash = ""; };
$("#projectName").onchange = e => { snap(); S.proj.name = e.target.value.trim() || S.proj.name; changed(false); };
$("#undo").onclick = undo; $("#export").onclick = doExport; $("#fit").onclick = fit; $("#zoomIn").onclick = () => zoom(1.3); $("#zoomOut").onclick = () => zoom(1 / 1.3); $("#full").onclick = () => zoom(1 / S.v.s);
$("#marks").onchange = drawIssues;
$$("#modes button").forEach(b => b.onclick = () => setMode(b.dataset.mode));
$$("[data-view]").forEach(b => b.onclick = () => { S.view = b.dataset.view; $$("[data-view]").forEach(x => x.setAttribute("aria-pressed", x === b)); $("#rightTag").textContent = b.textContent; refresh(); });
addEventListener("keydown", e => {
  if ($("#app").hidden) return; const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName);
  if ((e.ctrlKey || e.metaKey) && e.key === "z" && !typing) { e.preventDefault(); undo(); } else if ((e.ctrlKey || e.metaKey) && e.key === "s") { e.preventDefault(); save(); }
  else if (typing || e.ctrlKey || e.metaKey) return;
  else if (e.key === "Delete" || e.key === "Backspace") remove(); else if (e.key === "v" || e.key === "Escape") setMode("select"); else if (e.key === "r") setMode("region"); else if (e.key === "p") setMode("protect");
  else if (e.key === "+" || e.key === "=") zoom(1.3); else if (e.key === "-") zoom(1 / 1.3); else if (e.key === "0") fit();
});
addEventListener("beforeunload", e => { if ($("#saved").textContent === "Unsaved changes") e.preventDefault(); });
const route = () => guard(async () => { S.info ||= await api("/api/info"); const id = decodeURIComponent(location.hash.slice(1)); S.page = null; S.sel = null; id ? await load(id) : await start(); });
addEventListener("hashchange", route); route();
