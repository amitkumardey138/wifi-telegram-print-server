"""HTML for the web page and the admin page (no external libraries – loads fast on phones)."""

STYLE = r"""
:root{--bg:#eef2f8;--card:#fff;--ink:#1d2433;--dim:#667085;--line:#d6dce8;--blue:#1a56db;--blue2:#e8efff;--green:#0e9f6e;--amber:#f59e0b;--red:#c81e1e}
@media (prefers-color-scheme:dark){:root{--bg:#0f1420;--card:#1a2130;--ink:#e6e9f0;--dim:#98a2b3;--line:#2d3748;--blue:#5b8cff;--blue2:#1e2a47}}
*{box-sizing:border-box}[hidden]{display:none!important}
body{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;max-width:480px;margin:0 auto;padding:0 14px 30px;background:var(--bg);color:var(--ink)}
header{display:flex;align-items:center;gap:12px;padding:18px 4px 12px}
.logo{width:46px;height:46px;border-radius:14px;background:linear-gradient(135deg,#1a56db,#7c3aed);display:grid;place-items:center;font-size:26px}
header h1{font-size:21px;margin:0}header p{margin:2px 0 0;color:var(--dim);font-size:14px}
.pill{margin-left:auto;padding:6px 12px;border-radius:99px;font-size:13px;font-weight:600;background:#e6f6ef;color:var(--green)}
.pill.busy{background:#fff4e0;color:#b45309}
.card{background:var(--card);border-radius:16px;padding:16px;margin-bottom:14px;box-shadow:0 1px 3px #0000000f}
.card h2{font-size:15px;margin:0 0 8px}
label.f{display:block;font-weight:600;margin:14px 0 6px;font-size:15px}
input,select,button{font-size:16px;font-family:inherit}
input[type=text],input[type=number],select{width:100%;padding:11px;border:1.5px solid var(--line);border-radius:12px;background:var(--card);color:var(--ink)}
input[type=file]{width:100%;padding:10px;border:1.5px dashed var(--line);border-radius:12px;background:var(--blue2)}
button{width:100%;padding:12px;border-radius:12px;border:0;background:var(--blue);color:#fff;font-weight:700;margin-top:12px;cursor:pointer}
button:disabled{opacity:.5}
.ghost{background:transparent;color:var(--blue);border:1.5px solid var(--blue)}
.danger{background:transparent;color:var(--red);border:1.5px solid var(--red)}
.big{font-size:19px;padding:16px}
.row{display:flex;gap:10px}.row>*{flex:1}
.dim{color:var(--dim);font-size:14px}
.link{background:none;border:0;color:var(--blue);padding:0;margin:0;width:auto;font-weight:600;font-size:14px}
/* toggle slider */
.tg{display:flex;align-items:center;gap:12px;padding:10px 0;border-bottom:1px solid var(--line);cursor:pointer}
.tg input{display:none}.tg .sl{width:46px;height:26px;border-radius:99px;background:var(--line);position:relative;flex:none;transition:.2s}
.tg .sl:after{content:"";position:absolute;left:3px;top:3px;width:20px;height:20px;border-radius:50%;background:#fff;transition:.2s;box-shadow:0 1px 2px #0004}
.tg input:checked+.sl{background:var(--blue)}.tg input:checked+.sl:after{left:23px}
.tg .tl{flex:1;font-weight:600}.tg .tv{color:var(--dim);font-size:14px}
.stepper{display:flex;align-items:center;gap:8px}.stepper button{width:44px;margin:0;padding:8px}.stepper input{text-align:center}
details.dd{border:1.5px solid var(--line);border-radius:12px;padding:10px 12px}
details.dd summary{cursor:pointer;font-weight:600}
details.dd label{display:flex;gap:10px;align-items:center;padding:6px 0}
details.dd input{width:20px;height:20px;accent-color:var(--blue)}
details.more{margin-top:12px}details.more summary{font-weight:600;color:var(--blue);cursor:pointer;padding:6px 0}
.q{list-style:none;padding:0;margin:0}.q li{padding:10px 12px;border-radius:12px;margin:6px 0;background:var(--bg);font-size:15px}
.q li.now{border-left:4px solid var(--blue)}
.msg{padding:12px 14px;border-radius:12px;margin:10px 0;white-space:pre-line;font-size:15px}
.ok{background:#e6f6ef;color:#03543f}.err{background:#fde8e8;color:#9b1c1c}.warn{background:#fff4e0;color:#92400e}
/* progress */
.bar{height:8px;background:var(--line);border-radius:9px;overflow:hidden;margin:10px 0}
.bar i{display:block;height:100%;width:0;background:var(--blue);border-radius:9px;transition:width .4s}
.steps{list-style:none;padding:0;margin:8px 0}.steps li{display:flex;gap:10px;align-items:center;padding:4px 0;color:var(--dim)}
.steps li.active{color:var(--ink);font-weight:600}.steps li.done{color:var(--ink)}.steps li.error{color:var(--red);font-weight:600}
.ic{width:20px;height:20px;flex:none;display:grid;place-items:center;border-radius:50%;font-size:12px}
.done .ic{background:var(--green);color:#fff}.todo .ic{border:2px solid var(--line)}.error .ic{background:var(--red);color:#fff}
.active .ic{border:3px solid var(--blue2);border-top-color:var(--blue);animation:spin .8s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.printer{display:flex;justify-content:center;margin:6px 0}
.printer svg{width:150px;height:110px}
.sheet{transform:translateY(0);opacity:0}
.sheet.go{animation:out 1.2s ease-out}
@keyframes out{0%{transform:translateY(-34px);opacity:1}80%{opacity:1}100%{transform:translateY(22px);opacity:0}}
#pvimgs{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px}
#pvimgs figure{margin:0}#pvimgs img{width:100%;border-radius:6px;box-shadow:0 2px 8px #0003}
#pvimgs figcaption{font-size:12px;color:var(--dim);text-align:center;margin-top:4px}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:6px 4px;border-bottom:1px solid var(--line);text-align:left}
.seg{display:flex;gap:6px}.seg button{flex:1;margin:0;padding:10px 4px;background:var(--bg);color:var(--ink);border:1.5px solid var(--line);font-weight:600}
.seg button.on{background:var(--blue);color:#fff;border-color:var(--blue)}
.badge{width:auto;margin:4px 0 0;padding:3px 10px;font-size:12px;border-radius:99px;background:var(--bg);color:var(--ink);border:1.5px solid var(--line)}
.badge.c{background:#fde7f3;color:#9d174d;border-color:#f9a8d4}
.modal{position:fixed;inset:0;background:#0007;display:flex;align-items:flex-end;justify-content:center;z-index:9}
.modal .box{background:var(--card);width:100%;max-width:480px;border-radius:18px 18px 0 0;padding:18px 16px 22px;max-height:90vh;overflow:auto}
.modal h2{margin:0 0 6px;font-size:18px}.opt{text-align:left;background:var(--bg);color:var(--ink);border:1.5px solid var(--line)}
.opt small{display:block;font-weight:400;color:var(--dim);font-size:13px;margin-top:2px}
.prow{display:flex;align-items:center;gap:10px;padding:6px 0}.prow b{flex:1}.prow button{width:44px;margin:0;padding:8px}
.prow span{width:28px;text-align:center;font-weight:700}
.line{background:var(--blue2);border-radius:12px;padding:12px;margin-top:10px;font-weight:600}
footer{text-align:center;color:var(--dim);font-size:13px;margin-top:8px}footer a{color:var(--blue)}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}.printer{display:none}}
"""

PAGE = r"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{{name}}</title>
<meta name="theme-color" content="#1a56db">
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>🖨</text></svg>">
<style>""" + STYLE + r"""</style></head><body>
<header><div class="logo">🖨</div><div><h1>{{name}}</h1><p>Send a file, it prints.</p></div><span class="pill" id="pill">Free</span></header>

<div class="card" id="whoCard" hidden><h2>👋 Who are you?</h2>
<select id="whoSel"><option value="">Choose your name…</option>{% for n in names %}<option>{{n}}</option>{% endfor %}</select>
<button id="whoSave">Save</button><div class="dim">Asked only once on this phone.</div></div>
<div class="dim" id="whoBar" hidden style="margin:-4px 4px 10px">Printing as <b id="whoName"></b> · <button class="link" id="whoChange">change</button></div>

<div class="card"><h2>📋 Printer queue <span class="dim" id="qsum"></span></h2><ul class="q" id="queue"><li class="dim">Loading…</li></ul></div>

<!-- progress panel for the current job -->
<div class="card" id="prog" hidden>
  <h2 id="progTitle">Your print</h2>
  <div class="printer" id="anim" hidden><svg viewBox="0 0 150 110" aria-hidden="true">
    <rect x="35" y="8" width="80" height="22" rx="3" fill="#cfd8ea"/>
    <rect x="15" y="28" width="120" height="44" rx="10" fill="#5b6b8c"/>
    <rect x="30" y="62" width="90" height="8" rx="4" fill="#2d3748"/>
    <circle cx="118" cy="42" r="4" fill="#0e9f6e"/>
    <g class="sheet" id="sheet"><rect x="45" y="64" width="60" height="40" rx="2" fill="#fff" stroke="#b8c2d6"/>
    <rect x="52" y="72" width="40" height="3" fill="#b8c2d6"/><rect x="52" y="80" width="30" height="3" fill="#b8c2d6"/></g>
  </svg></div>
  <ul class="steps" id="steps"></ul>
  <div class="bar"><i id="bar"></i></div>
  <div id="detail" class="dim"></div>
  <div id="slow" class="msg warn" hidden>Still working… this is taking longer than usual.<button class="danger" id="cancelBtn">Cancel</button></div>
  <div id="perr" class="msg err" hidden><span id="perrText"></span><button id="retryBtn">Retry</button></div>
  <div id="flipBox" hidden>
    <div class="msg warn" id="flipText"></div>
    <button class="big" id="backBtn">🔄 Print back sides</button>
    <button class="ghost" id="laterBtn">⏭ Let others print first (I'll flip later)</button>
    <button class="ghost" id="skipBtn">Skip back sides</button>
  </div>
  <button class="ghost" id="repayBtn" hidden>💰 Change who pays</button>
  <div id="repayMsg" class="msg ok" hidden></div>
  <button class="ghost" id="newBtn" hidden>➕ New print</button>
</div>

<div class="card" id="form">
<h2>🖨 New print</h2>
<label class="f">Files <span class="dim">(PDF, photos, Word, PowerPoint, Excel – several OK)</span></label>
<input type="file" id="file" accept=".pdf,image/*,.doc,.docx,.odt,.rtf,.txt,.ppt,.pptx,.pps,.ppsx,.odp,.xls,.xlsx,.ods,.csv" multiple>
<div id="up" hidden>
  <div class="bar"><i id="upbar"></i></div>
  <div class="dim" id="uptext"></div>
  <ul class="steps" id="upsteps"></ul>
</div>
<div id="opts">
  <label class="f">Copies</label>
  <div class="stepper"><button type="button" id="cminus">−</button><input type="number" id="copies" value="1" min="1" max="50"><button type="button" id="cplus">+</button></div>
  <label class="f">Colour</label>
  <div class="seg" id="cm"><button type="button" data-v="auto" class="on">🤖 Auto</button><button type="button" data-v="bw">⚫ All B/W</button><button type="button" data-v="color">🎨 All colour</button></div>
  <div class="dim" id="cmText" style="margin-top:6px"></div>
  <label class="tg" id="collRow"><input type="checkbox" id="collate" checked><span class="sl"></span><span class="tl">📚 Collate copies</span><span class="tv" data-on="1,2,3 · 1,2,3" data-off="1,1 · 2,2"></span></label>
  <label class="tg" id="twoRow"><input type="checkbox" id="twosided"><span class="sl"></span><span class="tl">🔄 Two-sided</span><span class="tv" data-on="Two-sided (I flip)" data-off="One-sided"></span></label>
  <label class="tg" id="orRow"><input type="checkbox" id="landscape"><span class="sl"></span><span class="tl">📐 Landscape</span><span class="tv" data-on="Landscape" data-off="Portrait"></span></label>
  <label class="tg"><input type="checkbox" id="fit" checked><span class="sl"></span><span class="tl">🔍 Fit to page</span><span class="tv" data-on="On" data-off="Off (actual size)"></span></label>
  <div class="row" id="pagesRow"><div><label class="f">Pages</label>
    <select id="pagemode"><option value="all">All pages</option><option value="pick">Choose pages…</option>
    <option value="odd">Odd pages only</option><option value="even">Even pages only</option></select></div>
    <div id="pickWrap" hidden><label class="f">Page numbers</label><input type="text" id="pages" placeholder="e.g. 1-3,5"></div></div>
  <label class="f">Layout</label>
  <select id="layout"><option value="1">1 page per sheet</option><option value="2">2 pages per sheet</option>
  <option value="4">4 pages per sheet</option><option value="6">6 pages per sheet</option><option value="9">9 pages per sheet</option>
  <option value="booklet">📖 Booklet (fold &amp; staple)</option></select>
  <details class="more"><summary>More options</summary>
    <label class="f">Paper size</label>
    <select id="paper">{% for p in papers %}<option{% if p==paper %} selected{% endif %}>{{p}}</option>{% endfor %}</select>
    <label class="tg" id="sheetRow" hidden><input type="checkbox" id="sheetfit" checked><span class="sl"></span><span class="tl">📊 Excel: each sheet on one page</span><span class="tv" data-on="On" data-off="Normal pages"></span></label>
  </details>
  <div id="fileinfo" class="dim" style="margin-top:10px"></div>
  <div id="pvwarn" class="msg warn" hidden></div>
  <button type="button" class="ghost" id="pvBtn" disabled>👁 Preview</button>
  <div id="pv" hidden><div class="dim" id="pvhead"></div><div id="pvimgs"></div></div>
  <button type="button" class="big" id="printBtn" disabled>🖨 Print</button>
  <div id="ferr" class="msg err" hidden></div>
</div>
</div>
<div class="modal" id="pm" hidden><div class="box">
  <h2 id="pmTitle">💰 Who pays?</h2>
  <div id="pmBody"></div>
  <div id="pmErr" class="msg err" hidden></div>
  <button class="ghost" id="pmClose">Cancel</button>
</div></div>
<footer><a href="/admin">Admin · print log</a></footer>

<script>
const $ = id => document.getElementById(id);
const NAMES = {{ names|tojson }};
const store = {get(k){try{return localStorage.getItem(k)}catch(e){return null}}, set(k,v){try{localStorage.setItem(k,v)}catch(e){}}};
let who = store.get("who2") || "";
let jid = null, es = null, pollT = null, lastPage = 0, info = {}, phase = "idle";

// ---------- who am I ----------
function showWho(){
  const ok = NAMES.includes(who);
  $("whoCard").hidden = ok; $("whoBar").hidden = !ok; $("whoName").textContent = who;
}
$("whoSave").onclick = () => { if (!$("whoSel").value) return; who = $("whoSel").value; store.set("who2", who); showWho(); };
$("whoChange").onclick = () => { $("whoSel").value = who; who = ""; showWho(); };

// ---------- toggles show their value ----------
function tv(){ document.querySelectorAll(".tg").forEach(l => { const i = l.querySelector("input"), v = l.querySelector(".tv");
  if (v) v.textContent = i.checked ? v.dataset.on : v.dataset.off; }); }
document.querySelectorAll(".tg input").forEach(i => i.addEventListener("change", () => { tv(); rules(); }));

// ---------- colour mode ----------
let cmode = "auto";
const CMTEXT = {auto: "Colour pages print in colour, the rest with black ink only. The log counts each page as it really printed.",
  bw: "Everything in black ink only (cheapest).", color: "Everything in colour."};
function setCm(v){ cmode = v; document.querySelectorAll("#cm button").forEach(b => b.classList.toggle("on", b.dataset.v == v));
  $("cmText").textContent = CMTEXT[v] + (v == "auto" && info.colortext ? " Found: " + info.colortext.replace(/^Auto – /, "") + "." : ""); }
document.querySelectorAll("#cm button").forEach(b => b.onclick = () => { setCm(b.dataset.v); $("pvwarn").hidden = true; });

// ---------- show only what matters ----------
function rules(){
  const copies = parseInt($("copies").value) || 1, lay = $("layout").value, total = info.total || 0;
  const nfiles = (info.files || []).length;
  $("collRow").hidden = !(copies > 1 && total > 1);
  $("twoRow").hidden = lay == "booklet" || (total == 1 && lay == "1");
  $("orRow").hidden = lay != "1";
  $("pagesRow").hidden = total < 2;
  const two = $("twosided").checked && !$("twoRow").hidden;
  [...$("pagemode").options].forEach(o => { if (o.value == "odd" || o.value == "even") o.hidden = two; });
  if (two && ["odd","even"].includes($("pagemode").value)) $("pagemode").value = "all";
  if (nfiles > 1) [...$("pagemode").options].forEach(o => { if (o.value == "pick") o.hidden = true; });
  $("pickWrap").hidden = $("pagemode").value != "pick";
  $("sheetRow").hidden = !info.has_sheets;
}
["copies","layout","pagemode"].forEach(id => $(id).addEventListener("input", rules));
$("cminus").onclick = () => { $("copies").value = Math.max(1, (parseInt($("copies").value)||1) - 1); rules(); };
$("cplus").onclick = () => { $("copies").value = Math.min(50, (parseInt($("copies").value)||1) + 1); rules(); };

function opts(){
  return {who, copies: parseInt($("copies").value)||1, colormode: cmode, collate: $("collate").checked,
    twosided: $("twosided").checked && !$("twoRow").hidden, landscape: $("landscape").checked, fit: $("fit").checked,
    pagemode: $("pagemode").value, pages: $("pages").value, layout: $("layout").value, paper: $("paper").value,
    sheetfit: $("sheetfit").checked};
}

// ---------- upload with real byte progress ----------
function fmtB(b){ return b > 1048576 ? (b/1048576).toFixed(1) + " MB" : Math.round(b/1024) + " KB"; }
$("file").onchange = () => {
  const fs = [...$("file").files]; if (!fs.length) return;
  $("ferr").hidden = true; $("pv").hidden = true; $("pvwarn").hidden = true;
  $("pvBtn").disabled = $("printBtn").disabled = true; info = {}; $("fileinfo").textContent = "";
  const fd = new FormData(); fs.forEach(f => fd.append("file", f)); fd.append("who", who);
  const x = new XMLHttpRequest(); const t0 = Date.now();
  $("up").hidden = false; $("upbar").style.width = "0%";
  renderSteps($("upsteps"), [{label:"Uploading", state:"active"}]);
  x.upload.onprogress = e => { if (!e.lengthComputable) { $("uptext").textContent = "Uploading " + fmtB(e.loaded) + "…"; return; }
    const s = (Date.now() - t0) / 1000, sp = e.loaded / Math.max(s, .1), left = (e.total - e.loaded) / Math.max(sp, 1);
    $("upbar").style.width = (100 * e.loaded / e.total).toFixed(0) + "%";
    $("uptext").textContent = `Uploading ${fmtB(e.loaded)} of ${fmtB(e.total)} · ${fmtB(sp)}/s · ${left < 1 ? "almost done" : Math.ceil(left) + " s left"}`; };
  x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch(e) {}
    if (x.status != 200 || !d.jid) { upErr(d.error || "Upload failed."); return; }
    jid = d.jid; phase = "prep"; $("uptext").textContent = "Uploaded ✓"; follow(jid); };
  x.onerror = () => upErr("Upload failed – check the Wi-Fi and try again.");
  x.open("POST", "/api/upload"); x.send(fd);
};
function upErr(m){ $("uptext").textContent = ""; renderSteps($("upsteps"), [{label:"Uploading", state:"error"}]);
  $("ferr").textContent = m; $("ferr").hidden = false; }

// ---------- live job status (SSE, falls back to polling every 1 s) ----------
function follow(id){
  if (es) es.close(); clearTimeout(pollT);
  if (window.EventSource) {
    es = new EventSource("/api/events/" + id);
    es.onmessage = e => onTrack(JSON.parse(e.data));
    es.onerror = () => { es.close(); es = null; poll(id); };
  } else poll(id);
}
async function poll(id){ try { const d = await (await fetch("/api/track/" + id)).json(); if (!d.missing) onTrack(d); } catch(e) {}
  if (id == jid) pollT = setTimeout(() => poll(id), 1000); }

const ICON = {done:"✓", error:"!", todo:"", active:""};
function renderSteps(ul, steps){ ul.innerHTML = steps.map(s => `<li class="${s.state}"><span class="ic">${ICON[s.state]}</span>${s.label}</li>`).join(""); }

function onTrack(t){
  if (phase == "prep") {                        // upload / convert / preview stage (inside the form)
    renderSteps($("upsteps"), [{label:"Uploading", state:"done"}].concat(t.steps.filter(s => s.key != "upload" && s.key != "ready" && !(s.key == "preview" && s.state == "todo"))));
    if (t.error) { $("ferr").textContent = t.error; $("ferr").hidden = false;
      $("pvBtn").disabled = $("printBtn").disabled = !info.total; $("pvBtn").textContent = "👁 Preview"; return; }
    if (t.info && t.info.total) { info = t.info; showInfo(); }
    if (t.active == "ready" || (t.steps.find(s => s.key == "ready") || {}).state == "active") {
      $("pvBtn").disabled = $("printBtn").disabled = !info.total; $("pvBtn").textContent = "👁 Preview";
      if (t.info && t.info.preview && t.info.preview != shownPv) loadPreview(t.info.preview);
    }
    if (t.active == "preview") { $("pvBtn").disabled = true; $("pvBtn").textContent = "Making preview…"; }
    return;
  }
  // printing stage (progress panel)
  $("prog").hidden = false;
  renderSteps($("steps"), t.steps);
  const n = t.steps.length, d = t.steps.filter(s => s.state == "done").length;
  $("bar").style.width = (100 * (t.done ? 1 : (d + (t.frac || 0)) / n)).toFixed(0) + "%";
  $("detail").textContent = t.detail || "";
  const printing = t.active == "print" || t.active == "print2";
  $("anim").hidden = !printing;
  if (printing && t.page && t.page > lastPage) { lastPage = t.page; const s = $("sheet"); s.classList.remove("go"); void s.offsetWidth; s.classList.add("go"); }
  $("slow").hidden = !t.slow || t.done;
  $("perr").hidden = !t.error; $("perrText").textContent = t.error || "";
  $("retryBtn").hidden = !(t.info && t.info.can_retry);
  const flip = t.active == "flip";
  $("flipBox").hidden = !flip;
  if (flip) { $("flipText").textContent = t.detail; $("backBtn").disabled = t.info.waiting && !t.info.can_back;
    $("laterBtn").hidden = t.info.held === false || t.info.waiting; }
  $("newBtn").hidden = !(t.done || t.error);
  if (t.info && t.info.log_id) logId = t.info.log_id;
  if (t.done && logId && !$("repayMsg").textContent) $("repayBtn").hidden = false;
  if (t.done) { $("progTitle").textContent = "✅ " + (t.detail || "Done"); $("detail").textContent = ""; if (es) es.close(); clearTimeout(pollT); }
}
function showInfo(){
  const fs = info.files || [];
  $("fileinfo").textContent = `${fs.length} file(s) · ${info.total} page(s) · ${info.landscape ? "landscape" : "portrait"}`;
  $("landscape").checked = !!info.landscape; tv(); rules(); setCm(cmode);
}

// ---------- preview ----------
let shownPv = 0;
$("pvBtn").onclick = async () => {
  if (!jid) return; $("ferr").hidden = true; shownPv = 0;
  const r = await fetch("/api/preview/" + jid, {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(opts())});
  const d = await r.json(); if (d.error) { $("ferr").textContent = d.error; $("ferr").hidden = false; }
};
async function loadPreview(v){
  shownPv = v; const d = await (await fetch("/api/preview/" + jid)).json(); if (d.error) return;
  $("pv").hidden = false; $("pvhead").textContent = d.info + " · dashed line = printable area";
  $("pvimgs").innerHTML = d.pages.map((s, i) => `<figure><img src="${s}"><figcaption>${d.labels[i]}<br>` +
    (d.auto ? `<button type="button" class="badge${d.colors[i] ? " c" : ""}" data-i="${i}" data-c="${d.colors[i] ? 1 : 0}" title="Tap to change">${d.colors[i] ? "🎨 colour" : "⚫ B/W"} ⇄</button>`
            : `<span class="dim">${d.colors[i] ? "🎨 colour" : "⚫ B/W"}</span>`) + `</figcaption></figure>`).join("");
  if (d.auto) $("pvhead").textContent += " · tap 🎨/⚫ to fix a page";
  document.querySelectorAll("#pvimgs .badge").forEach(b => b.onclick = async () => {
    b.disabled = true; shownPv = 0;
    const r = await post("/api/color/" + jid, Object.assign(opts(), {i: +b.dataset.i, color: b.dataset.c != "1"}));
    if (r.error) { $("ferr").textContent = r.error; $("ferr").hidden = false; } });
  $("pvwarn").hidden = !d.warn; $("pvwarn").textContent = "⚠ " + (d.warn || "");
}
["fit","landscape","layout","twosided","copies","paper"].forEach(id => $(id).addEventListener("change", () => { $("pvwarn").hidden = true; }));

// ---------- print ----------
$("printBtn").onclick = async () => {
  if (!NAMES.includes(who)) { showWho(); $("whoCard").scrollIntoView({behavior:"smooth"}); return; }
  $("ferr").hidden = true;
  const d = await post("/api/plan/" + jid, opts());
  if (d.error) { $("ferr").textContent = d.error; $("ferr").hidden = false; return; }
  payOpen({mode: "print", ink: d.ink, copies: d.copies});
};
async function doPrint(pay){
  $("printBtn").disabled = true;
  const d = await post("/api/print/" + jid, Object.assign(opts(), {pay}));
  if (d.error) { $("ferr").textContent = d.error; $("ferr").hidden = false; $("printBtn").disabled = false; return; }
  phase = "print"; lastPage = 0; $("form").hidden = true; $("prog").hidden = false;
  $("progTitle").textContent = `Your print · load at least ${d.sheets} sheet(s) of ${d.paper}`;
  $("detail").textContent = "Pays: " + d.pays;
  window.scrollTo({top: 0, behavior: "smooth"}); follow(jid);
}

// ---------- who pays (asked on every print) ----------
let ps = {};
function shares(){
  const n = ps.payers.length, c = ps.copies;
  if (n > 1 && c > 1 && ps.split == "each" && c == n) return ps.payers.map(p => [p, 1 / c]);
  if (n > 1 && c > 1 && ps.split == "custom") return ps.payers.map(p => [p, (ps.counts[p] || 0) / c]).filter(x => x[1] > 0);
  return ps.payers.map(p => [p, 1 / n]);
}
function payLine(){
  return shares().map(([p, f], i) => { let v = Math.round(ps.ink * f * 10) / 10; return `${p} ${v}${i ? "" : " pages"}`; }).join(" · ")
    + (ps.outsider ? " (outsider)" : "");
}
function pmShow(title, html){ $("pmTitle").textContent = title; $("pmBody").innerHTML = html; $("pmErr").hidden = true; $("pm").hidden = false; }
function opt(id, title, sub){ return `<button type="button" class="opt" id="${id}">${title}${sub ? `<small>${sub}</small>` : ""}</button>`; }
function payOpen(o){ ps = Object.assign({payers: [], split: "even", counts: {}, outsider: false}, o); payStart(); }
function payStart(){
  const who2 = ps.mode == "repay" ? ps.who : who;
  pmShow("💰 Who pays?" + (ps.mode == "repay" ? " (change)" : ""),
    opt("pMe", `👤 Just me (${who2})`, "") + opt("pAll", "👥 Everyone", "All " + NAMES.length + " share it") +
    opt("pPick", "☑ Choose people", "Tick the names who share it") + opt("pOut", "🙋 For an outsider", "You pay; marked 'outsider' in the log"));
  $("pMe").onclick = () => { Object.assign(ps, {payers: [who2], outsider: false, split: "even"}); payFinish(true); };
  $("pOut").onclick = () => { Object.assign(ps, {payers: [who2], outsider: true, split: "even"}); payFinish(true); };
  $("pAll").onclick = () => { Object.assign(ps, {payers: NAMES.slice(), outsider: false}); payAfterPeople(); };
  $("pPick").onclick = payPick;
}
function payPick(){
  pmShow("☑ Who shares it?", NAMES.map(n => `<label class="prow"><input type="checkbox" class="pk" value="${n}" style="width:22px;height:22px"${ps.payers.includes(n) ? " checked" : ""}> <b>${n}</b></label>`).join("")
    + `<button type="button" id="pNext">Next</button>`);
  const upd = () => { $("pNext").disabled = !document.querySelector(".pk:checked"); };
  document.querySelectorAll(".pk").forEach(x => x.onchange = upd); upd();
  $("pNext").onclick = () => { ps.payers = [...document.querySelectorAll(".pk:checked")].map(x => x.value); ps.outsider = false; payAfterPeople(); };
}
function payAfterPeople(){
  if (ps.payers.length > 1 && ps.copies > 1) return paySplit();
  ps.split = "even"; payConfirm();
}
function paySplit(){
  const n = ps.payers.length, c = ps.copies;
  pmShow(`How do you split ${c} copies?`,
    opt("sEven", "➗ Equally", "Everyone pays the same") +
    (c == n ? opt("sEach", "📄 One copy each", "Each person pays for their own copy") : "") +
    opt("sCustom", "✏️ Different amounts", "Set how many copies each person takes"));
  $("sEven").onclick = () => { ps.split = "even"; payConfirm(); };
  if ($("sEach")) $("sEach").onclick = () => { ps.split = "each"; payConfirm(); };
  $("sCustom").onclick = payCustom;
}
function payCustom(){
  ps.split = "custom";
  ps.payers.forEach(p => { if (ps.counts[p] == null) ps.counts[p] = 0; });
  const draw = () => {
    const sum = ps.payers.reduce((a, p) => a + (ps.counts[p] || 0), 0);
    pmShow(`✏️ Copies per person (${ps.copies} in total)`, ps.payers.map(p =>
      `<div class="prow"><b>${p}</b><button type="button" class="ghost cm" data-p="${p}">−</button><span>${ps.counts[p]}</span><button type="button" class="cp" data-p="${p}">+</button></div>`).join("")
      + `<div class="dim">${sum} of ${ps.copies} copies</div><button type="button" id="cNext"${sum == ps.copies ? "" : " disabled"}>Next</button>`);
    document.querySelectorAll(".cm").forEach(b => b.onclick = () => { ps.counts[b.dataset.p] = Math.max(0, ps.counts[b.dataset.p] - 1); draw(); });
    document.querySelectorAll(".cp").forEach(b => b.onclick = () => { if (sum < ps.copies) { ps.counts[b.dataset.p]++; draw(); } });
    $("cNext").onclick = payConfirm;
  };
  draw();
}
function payConfirm(){
  pmShow("Check", `<div class="line">${payLine()}</div>` +
    `<button type="button" class="big" id="pGo">${ps.mode == "repay" ? "💾 Save" : "🖨 Print"}</button>` +
    `<button type="button" class="ghost" id="pBack">↩ Change</button>`);
  $("pGo").onclick = () => payFinish(false);
  $("pBack").onclick = payStart;
}
async function payFinish(){
  const pay = {payers: ps.payers, split: ps.split, counts: ps.counts, outsider: ps.outsider};
  if (ps.mode == "print") { $("pm").hidden = true; return doPrint(pay); }
  const d = await post("/api/repay/" + ps.group, pay);
  if (d.error) { $("pmErr").textContent = d.error; $("pmErr").hidden = false; return; }
  $("pm").hidden = true; $("repayBtn").hidden = true;
  $("repayMsg").textContent = "Saved ✅ Pays: " + d.pays; $("repayMsg").hidden = false;
}
$("pmClose").onclick = () => { $("pm").hidden = true; };
$("repayBtn").onclick = async () => {
  const d = await (await fetch("/api/repay/" + logId)).json();
  if (d.error) { $("repayBtn").hidden = true; $("repayMsg").textContent = d.error; $("repayMsg").hidden = false; return; }
  payOpen({mode: "repay", group: logId, ink: d.pages, copies: d.copies, who: d.who});
};
let logId = null;
const post = (u, b) => fetch(u, {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(b || {})}).then(r => r.json());
$("backBtn").onclick = () => post("/api/back/" + jid);
$("laterBtn").onclick = () => post("/api/release/" + jid);
$("skipBtn").onclick = () => post("/api/skip/" + jid);
$("cancelBtn").onclick = () => { if (confirm("Cancel this print?")) post("/api/cancel/" + jid); };
$("retryBtn").onclick = async () => { const d = await post("/api/retry/" + jid); if (d.error) alert(d.error); };
$("newBtn").onclick = () => location.reload();

// ---------- queue ----------
function esc(s){ const d = document.createElement("div"); d.textContent = s; return d.innerHTML; }
async function queue(){
  try { const d = await (await fetch("/status")).json();
    const busy = d.queue.length || d.hold;
    $("pill").textContent = d.hold && !d.queue.length ? "Paused" : busy ? "Busy · " + d.total : "Free";
    $("pill").className = "pill" + (busy ? " busy" : "");
    $("qsum").textContent = d.queue.length ? "· all done in " + d.total : "";
    let h = d.hold ? `<li class="now" style="border-left-color:#f59e0b">⏸ <b>Paused</b> — ${esc(d.hold.who)} is flipping a two-sided job (max ${d.hold.left}).</li>` : "";
    d.queue.forEach(t => h += `<li class="${t.status == "printing" ? "now" : ""}"><b>${esc(t.who)}</b>${t.jid == jid ? " (you)" : ""} — ${esc(t.name)}<br>
      <span class="dim">${t.status == "printing" ? "🖨 Printing now" : "⏳ #" + t.pos + " · starts in " + t.starts} · ${t.pages} page(s) · done in ${t.done}</span></li>`);
    (d.flip_waiting || []).forEach(t => { if (!d.hold || d.hold.who != t.who) h += `<li class="dim">🔄 ${esc(t.who)} — ${esc(t.name)}: back sides not printed yet</li>`; });
    d.recent.forEach(t => h += `<li class="dim">${t.status == "done" ? "✅" : "❌"} ${esc(t.who)} — ${esc(t.name)} · ${t.ago}</li>`);
    $("queue").innerHTML = h || '<li class="dim">Nothing printing. The printer is free.</li>';
  } catch(e) {}
  setTimeout(queue, 3000);
}
showWho(); tv(); rules(); queue();
</script></body></html>"""

ADMIN = r"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Admin · {{name}}</title>
<style>""" + STYLE + r"""body{max-width:720px}</style></head><body>
<header><div class="logo">🛠</div><div><h1>Admin</h1><p><a href="/">← back to printing</a></p></div></header>

<div class="card"><h2>📒 Print log (Google Sheet)</h2>
<div>{% if ov.configured %}✅ Sheet logging is set up.{% else %}⚠ Not set up: put the Web App URL in <b>settings.json</b> (sheet_url) and the token in <b>sheet_token.txt</b>.{% endif %}</div>
<div style="margin-top:6px"><b>{{ov.pending}}</b> entr{{ 'y' if ov.pending == 1 else 'ies' }} waiting to be sent.
{% if ov.last_error %}<span class="dim">Last error: {{ov.last_error}}</span>{% endif %}</div>
<button id="retry">🔁 Retry now</button>
<div class="dim" style="margin-top:6px">Test row (manual only): on the printer laptop run <code>venv\Scripts\python.exe app.py --test-log</code> in the printserver folder.</div>
<h2 style="margin-top:16px">Last 20 jobs</h2>
<table><tr><th>Date</th><th>Type</th><th>Pages</th><th>Sheets</th><th>Payers</th><th>By</th><th>Note</th><th></th></tr>
{% for r in ov.rows %}<tr><td>{{r.date}}</td><td>{{r.type}}</td><td>{{r.pages}}</td><td>{{r.sheets}}</td><td>{{r.payers}}</td><td>{{r.printed_by}}</td><td>{{r.note}}</td>
<td title="{{r.error}}">{{ '✅' if r.status == 'sent' else ('🖨 job not finished' if r.status == 'open' else ('⏳ can change' if r.hold else '⏳')) }}</td></tr>{% else %}<tr><td colspan="8" class="dim">No jobs logged yet.</td></tr>{% endfor %}</table>
</div>

{% if flip_test %}<div class="card"><h2>👤 Flip test</h2>
<label class="f">Who is doing it?</label>
<select id="who"><option value="">Choose…</option>{% for n in names %}<option>{{n}}</option>{% endfor %}</select>
<div class="dim">Only needed once, to learn how the printer flips (shown when flip_test is on).</div></div>{% endif %}

<div class="card"><h2>🖨 Printer</h2>
<div>Printer: <b>{{printer}}</b></div>
<div>Driver paper size: <b>{{paper or 'unknown'}}</b> {% if paper and paper|upper != 'A4' %}<span class="err">⚠ should be A4 – change it in Printing preferences</span>{% endif %}</div>
<div>Word/PowerPoint/Excel: <b>{{ 'ON' if office else 'OFF (install LibreOffice)' }}</b></div>
{% if flip_test %}<button class="ghost" id="flip">🧪 Two-sided flip test (uses 2 sheets)</button>
<div id="fliptest" class="dim"></div>
<div id="ftBack" hidden><button id="ftBackBtn">🔄 Print back sides</button></div>
<div id="ftAns" hidden><div class="msg warn">{{flip_check}}</div>
{% for k, v in flip_fix.items() %}<button class="ghost ftA" data-a="{{k}}">{{v}}</button>{% endfor %}</div>{% endif %}
</div>
<script>
const $ = id => document.getElementById(id);
try { $("who").value = localStorage.getItem("who2") || ""; } catch(e) {}
const post = (u, b) => fetch(u, {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify(b||{})}).then(r => r.json());
$("retry").onclick = async () => { await post("/admin/retry"); $("retry").textContent = "Sending… (reload in a few seconds)"; };
if ($("flip")) $("flip").onclick = async () => { if (!confirm("Print the 2-sheet flip test?")) return;
  const d = await post("/api/fliptest", {who: $("who").value || ""});
  if (d.error) { $("fliptest").textContent = d.error; return; }
  const jid = d.jid;
  const tick = async () => { let t = {}; try { t = await (await fetch("/api/track/" + jid)).json(); } catch(e) {}
    if (t.missing) return;
    $("fliptest").textContent = t.detail || "";
    $("ftBack").hidden = t.active != "flip";
    if (t.done) { $("ftAns").hidden = false; $("ftBack").hidden = true; return; }
    setTimeout(tick, 1000); };
  $("ftBackBtn").onclick = () => post("/api/back/" + jid);
  tick(); };
document.querySelectorAll(".ftA").forEach(b => b.onclick = async () => { await post("/api/flipcfg", {a: b.dataset.a});
  $("ftAns").innerHTML = '<div class="msg ok">Saved ✅' + (b.dataset.a == "ok" ? " Two-sided printing is set up correctly." : " Run the flip test again to check.") + '</div>'; });
</script></body></html>"""
