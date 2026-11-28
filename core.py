"""Core of the print server: settings, files, layout engine, progress tracking,
print queue, Windows spooler, and Google Sheet logging. Used by app.py (web) and bot.py."""
import os, re, io, subprocess, uuid, socket, time, threading, json, glob, csv, sqlite3, math
import urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta
try:
    from pypdf import PdfReader, PdfWriter, PageObject, Transformation
    from pypdf.generic import NameObject, DictionaryObject
except ImportError:
    PdfReader = None
try:
    import pypdfium2 as pdfium
except ImportError:
    pdfium = None
try:
    from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageChops
except ImportError:
    Image = None
try:
    import win32print                      # Windows only: live page counts from the print spooler
except ImportError:
    win32print = None

BASE = os.path.dirname(os.path.abspath(__file__))
UPLOADS = os.path.join(BASE, "uploads")
os.makedirs(UPLOADS, exist_ok=True)

# ================= SETTINGS (settings.json, editable) =================
SETTINGS_FILE = os.path.join(BASE, "settings.json")
DEFAULT_SETTINGS = {
    "server_name": "Room Print",
    "printer_name": "",                 # empty = Windows default printer
    "port": 5000,
    "paper": "A4",
    "names": ["Person1", "Person2", "Person3"],
    "telegram_names": {},               # "telegram user id": "name"
    "sheet_url": "",                    # Google Apps Script web app URL (token goes in sheet_token.txt)
    "pad_blank_backs": True,            # two-sided odd page count: add blank backs (False = remove sheets by hand)
    "margin_mm": 3,                     # printer's unprintable border
    "hold_min": 10,                     # minutes the printer waits while someone flips
    "flip_test": True,                  # show the two-sided flip test
    "max_mb": 50,
    "start_sec": 10,
    "pay_change_min": 5,               # minutes "Change who pays" works (log row waits that long)
}
settings = dict(DEFAULT_SETTINGS)
_settings_lock = threading.Lock()

def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8-sig") as fh:
            settings.update(json.load(fh))
    except (OSError, ValueError):
        pass
    save_settings()          # writes any new default keys

def save_settings():
    with _settings_lock:
        tmp = SETTINGS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(settings, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, SETTINGS_FILE)

load_settings()
NAMES = settings["names"]

def sheet_token():
    """Token for the Google Sheet logger: env var SHEET_TOKEN or sheet_token.txt (never shown anywhere)."""
    t = os.environ.get("SHEET_TOKEN", "").strip()
    if t:
        return t
    try:
        with open(os.path.join(BASE, "sheet_token.txt"), encoding="utf-8-sig") as fh:
            return fh.read().strip()
    except OSError:
        return ""

def name_for_telegram(uid):
    return settings["telegram_names"].get(str(uid))

def set_telegram_name(uid, name):
    settings["telegram_names"][str(uid)] = name
    save_settings()

# ================= CONSTANTS =================
_found = sorted(glob.glob(os.path.join(BASE, "[Ss]umatra*.exe*")))
SUMATRA = _found[0] if _found else os.path.join(BASE, "SumatraPDF.exe")
STATS_FILE = os.path.join(BASE, "speed.json")
CONFIG_FILE = os.path.join(BASE, "config.json")       # learned flip settings
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp"}
DOC_EXT = {".doc", ".docx", ".odt", ".rtf", ".txt", ".ppt", ".pptx", ".pps", ".ppsx", ".odp"}
SHEET_EXT = {".xls", ".xlsx", ".ods", ".csv"}
OFFICE_EXT = DOC_EXT | SHEET_EXT
ALLOWED = {".pdf"} | IMAGE_EXT | OFFICE_EXT
OFFICE_PATHS = [r"C:\Program Files\LibreOffice\program\soffice.exe",
                r"C:\Program Files (x86)\LibreOffice\program\soffice.exe", "/usr/bin/soffice"]
RANGE_RE = r"\d+(-\d+)?(,\d+(-\d+)?)*"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
PAPERS = ["A4", "Letter", "Legal", "A5", "A3"]
PAPER_PT = {"A4": (595.3, 841.9), "Letter": (612, 792), "Legal": (612, 1008),
            "A5": (419.5, 595.3), "A3": (841.9, 1190.6)}
NUPS = [1, 2, 4, 6, 9]
GRID = {1: (1, 1, None), 2: (2, 1, True), 4: (2, 2, False), 6: (3, 2, True), 9: (3, 3, False)}
DHAKA = timezone(timedelta(hours=6))

cfg = {"back_rotate": False, "back_reverse": False}     # learned by the flip test
try:
    with open(CONFIG_FILE, encoding="utf-8") as fh:
        cfg.update(json.load(fh))
except (OSError, ValueError):
    pass

def save_cfg():
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=1)
    except OSError:
        pass

def margin_pt():
    return float(settings.get("margin_mm", 3)) * 72 / 25.4

# ================= OPTIONS =================
def new_opts():
    return {"copies": 1, "colormode": "auto", "color": True, "parity": "all", "pages": "", "paper": settings["paper"],
            "fit": True, "orient": "portrait", "orient_set": False, "duplex": False, "collate": True,
            "nup": 1, "booklet": False, "sheetfit": True}

COLORMODES = {"auto": "Auto (per page)", "bw": "All B/W", "color": "All colour"}

def set_colormode(o, mode):
    if mode in COLORMODES:
        o["colormode"] = mode
        o["color"] = mode != "bw"

def two_sided(o):
    return bool(o["duplex"] or o["booklet"])

def range_ok(text, total):
    if not re.fullmatch(RANGE_RE, text or ""):
        return False
    for part in text.split(","):
        a, _, b = part.partition("-")
        a, b = int(a), int(b or a)
        if a < 1 or b < a or (total and b > total):
            return False
    return True

def parse_range(text, total):
    pages = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        for n in range(int(a), min(int(b or a), total) + 1):
            if n not in pages:
                pages.append(n)
    return pages

def fmt_time(sec):
    sec = max(0, int(sec))
    if sec < 60:
        return f"~{max(10, round(sec / 10) * 10)} sec"
    return f"~{round(sec / 60)} min"

def today():
    return datetime.now(DHAKA).strftime("%Y-%m-%d")

# ================= PROGRESS TRACKING =================
# One "track" per job: an ordered list of steps; the UIs (web SSE + Telegram) show it.
STEP_LABELS = {"receive": "Receiving file", "upload": "Uploading", "convert": "Converting",
               "ready": "Ready", "preview": "Making preview", "queue": "Waiting in queue",
               "send": "Sending to printer", "print": "Printing", "flip": "Flip the stack",
               "send2": "Sending back sides", "print2": "Printing back sides", "done": "Done"}
EXPECTED = {"receive": 30, "convert": 25, "preview": 15, "send": 30, "send2": 30}
tracks = {}
track_cond = threading.Condition()
track_listeners = []          # functions(jid, track) called after each change (Telegram editor)

def track_new(jid, steps):
    with track_cond:
        tracks[jid] = {"steps": [{"key": k, "label": STEP_LABELS.get(k, k), "state": "todo"} for k in steps],
                       "detail": "", "frac": None, "page": None, "total": None, "error": None,
                       "done": False, "ver": 0, "t": time.time(), "step_t": time.time(), "info": {}}
        track_cond.notify_all()

def _bump(jid):
    t = tracks[jid]
    t["ver"] += 1
    track_cond.notify_all()
    return dict(t)

def track_set_steps(jid, steps):
    """Replace the steps that are not done yet (keeps finished ones)."""
    with track_cond:
        t = tracks.get(jid)
        if not t:
            return
        keep = [s for s in t["steps"] if s["state"] == "done"]
        have = {s["key"] for s in keep}
        t["steps"] = keep + [{"key": k, "label": STEP_LABELS.get(k, k), "state": "todo"} for k in steps if k not in have]
        snap = _bump(jid)
    _notify(jid, snap)

def track_step(jid, key, detail="", frac=None, **info):
    """Move to step `key`: earlier steps become done."""
    with track_cond:
        t = tracks.get(jid)
        if not t:
            return
        keys = [s["key"] for s in t["steps"]]
        if key not in keys:
            t["steps"].append({"key": key, "label": STEP_LABELS.get(key, key), "state": "todo"})
            keys.append(key)
        i = keys.index(key)
        for n, s in enumerate(t["steps"]):
            s["state"] = "done" if n < i else ("active" if n == i else ("todo" if s["state"] != "done" else "done"))
        t.update(detail=detail, frac=frac, page=None, total=None, error=None, step_t=time.time())
        t["info"].update(info)
        snap = _bump(jid)
    _notify(jid, snap)

def track_progress(jid, frac=None, detail=None, page=None, total=None, **info):
    with track_cond:
        t = tracks.get(jid)
        if not t:
            return
        if frac is not None:
            t["frac"] = frac
        if detail is not None:
            t["detail"] = detail
        if page is not None:
            t["page"] = page
        if total is not None:
            t["total"] = total
        t["info"].update(info)
        snap = _bump(jid)
    _notify(jid, snap)

def track_done(jid, detail=""):
    with track_cond:
        t = tracks.get(jid)
        if not t:
            return
        for s in t["steps"]:
            s["state"] = "done"
        t.update(done=True, detail=detail, frac=1.0, error=None)
        snap = _bump(jid)
    _notify(jid, snap)

def track_error(jid, msg, retry=True):
    with track_cond:
        t = tracks.get(jid)
        if not t:
            return
        for s in t["steps"]:
            if s["state"] == "active":
                s["state"] = "error"
        t.update(error=msg, detail=msg, frac=None)
        t["info"]["can_retry"] = retry
        snap = _bump(jid)
    _notify(jid, snap)

def _notify(jid, snap):
    for fn in list(track_listeners):
        try:
            fn(jid, snap)
        except Exception:
            pass

def track_view(jid):
    """JSON-friendly copy for the web page (adds 'slow' when a step takes much longer than usual)."""
    with track_cond:
        t = tracks.get(jid)
        if not t:
            return None
        v = json.loads(json.dumps({k: t[k] for k in ("steps", "detail", "frac", "page", "total", "error", "done", "ver", "info")}))
        active = next((s["key"] for s in t["steps"] if s["state"] == "active"), None)
        exp = EXPECTED.get(active)
        if active in ("print", "print2"):
            exp = t["info"].get("est")
        v["slow"] = bool(exp and not t["error"] and time.time() - t["step_t"] > exp * 2 + 15)
        v["active"] = active
        return v

# ================= FILES & JOBS =================
jobs = {}
jobs_lock = threading.Lock()
office_lock = threading.Lock()

def find_office():
    return next((p for p in OFFICE_PATHS if os.path.exists(p)), None)

def convert_office(src, sheet_fit=True):
    exe = find_office()
    if not exe:
        raise RuntimeError("Word/PowerPoint/Excel need LibreOffice on the printer laptop. Save the file as PDF instead.")
    ext = os.path.splitext(src)[1].lower()
    target = "pdf"
    if ext in SHEET_EXT and sheet_fit:
        target = 'pdf:calc_pdf_Export:{"SinglePageSheets":{"type":"boolean","value":"true"}}'
    outdir = os.path.join(UPLOADS, "conv_" + uuid.uuid4().hex)
    os.makedirs(outdir, exist_ok=True)
    profile = "file:///" + os.path.join(BASE, "lo_profile").replace("\\", "/").lstrip("/")
    with office_lock:
        subprocess.run([exe, f"-env:UserInstallation={profile}", "--headless", "--norestore", "--nologo",
                        "--convert-to", target, "--outdir", outdir, src],
                       capture_output=True, timeout=180, creationflags=NO_WINDOW)
    made = [f for f in os.listdir(outdir) if f.lower().endswith(".pdf")]
    if not made:
        raise RuntimeError("Could not convert this file. Try saving it as PDF first.")
    out = os.path.join(UPLOADS, uuid.uuid4().hex + ".pdf")
    os.replace(os.path.join(outdir, made[0]), out)
    try: os.rmdir(outdir)
    except OSError: pass
    return out

def image_to_pdf(path):
    if not Image:
        raise RuntimeError("Photos need Pillow - run start.bat once with internet.")
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    dpi = max(max(im.size) / 11.2, min(im.size) / 7.9, 1)
    out = path + ".pdf"
    im.save(out, "PDF", resolution=dpi)
    try: os.remove(path)
    except OSError: pass
    return out

def count_pages(path):
    if PdfReader:
        try:
            return max(1, len(PdfReader(path, strict=False).pages))
        except Exception:
            pass
    try:
        with open(path, "rb") as fh:
            return max(1, len(re.findall(rb"/Type\s*/Page(?!s)", fh.read())))
    except OSError:
        return 1

def first_page_landscape(path):
    try:
        p = PdfReader(path, strict=False).pages[0]
        w, h = float(p.mediabox.width), float(p.mediabox.height)
        if int(p.get("/Rotate", 0) or 0) % 180:
            w, h = h, w
        return w > h
    except Exception:
        return False

def new_job(who="", source="Website"):
    jid = uuid.uuid4().hex[:10]
    with jobs_lock:
        jobs[jid] = dict(files=[], opts=new_opts(), t=time.time(), front_done=False, test=False,
                         who=who, source=source, payers=[who] if who in NAMES else [], outsider=False,
                         pay={"split": "even", "counts": {}}, log_id=str(uuid.uuid4()), overrides={},
                         printed_pages=0, printed_sheets=0, printed_color=0, printed_bw=0, back_done=False,
                         logged=False, kind="print")
    return jid

def add_file(jid, path, name, on_convert=None, on_colors=None):
    """Add an uploaded file to a job (converts photos / Office files to PDF)."""
    j = jobs[jid]
    ext = os.path.splitext(path)[1].lower()
    entry = {"name": name, "orig": None, "kind": None}
    if ext in OFFICE_EXT:
        if on_convert:
            on_convert(name)
        fit = j["opts"]["sheetfit"]
        entry["path"] = convert_office(path, fit)
        if ext in SHEET_EXT:
            entry.update(orig=path, kind="sheet", fit=fit)
        else:
            try: os.remove(path)
            except OSError: pass
    elif ext in IMAGE_EXT:
        entry["path"] = image_to_pdf(path)
    else:
        entry["path"] = path
    entry["pages"] = count_pages(entry["path"])
    try:
        entry["colors"] = page_colors(entry["path"], on_colors)
    except Exception:
        entry["colors"] = None
    j["files"].append(entry)
    j["t"] = time.time()
    if len(j["files"]) > 1:
        j["opts"]["pages"] = ""
    if not j["opts"]["orient_set"]:          # default orientation from the document
        j["opts"]["orient"] = "landscape" if first_page_landscape(j["files"][0]["path"]) else "portrait"
    return j

def has_sheets(j):
    return any(f.get("kind") == "sheet" for f in j["files"])

def reconvert_sheets(j):
    for f in j["files"]:
        if f.get("kind") == "sheet" and f.get("fit") != j["opts"]["sheetfit"] and f.get("orig"):
            new = convert_office(f["orig"], j["opts"]["sheetfit"])
            try: os.remove(f["path"])
            except OSError: pass
            f.update(path=new, pages=count_pages(new), fit=j["opts"]["sheetfit"], colors=None)
    if len(j["files"]) == 1 and j["opts"]["pages"] and not range_ok(j["opts"]["pages"], j["files"][0]["pages"]):
        j["opts"]["pages"] = ""

def job_name(j):
    f = j["files"]
    if not f:
        return "(no file)"
    return f[0]["name"] if len(f) == 1 else f"{len(f)} files ({f[0]['name']}, ...)"

def job_total(j):
    return sum(f["pages"] for f in j["files"])

def _rm_file(f):
    for p in (f.get("path"), f.get("orig")):
        if p:
            try: os.remove(p)
            except OSError: pass

def remove_file(j, idx):
    _rm_file(j["files"].pop(idx))

def drop_job(jid, log=True):
    """Forget a job. Logs whatever was really printed (once)."""
    if hold.get("jid") == jid:
        release_hold(jid)
    with qcond:
        flip_waiters[:] = [w for w in flip_waiters if w["jid"] != jid]
    with jobs_lock:
        j = jobs.pop(jid, None)
    if j:
        if log:
            log_job(j)
        for f in j["files"]:
            _rm_file(f)
    return j

def cleanup_jobs():
    busy = {t["jid"] for t in queue}
    for k, j in list(jobs.items()):
        if k not in busy and time.time() - j["t"] > 3 * 3600:
            drop_job(k)
    for k in list(tracks):
        if k not in jobs and time.time() - tracks[k]["t"] > 3 * 3600:
            tracks.pop(k, None)

# ================= LAYOUT ENGINE =================
def page_refs(j):
    o, files = j["opts"], j["files"]
    if len(files) == 1 and o["pages"]:
        return [[(0, n - 1) for n in parse_range(o["pages"], files[0]["pages"])]]
    groups = [[(fi, p) for p in range(f["pages"])] for fi, f in enumerate(files)]
    if not two_sided(o) and o["parity"] in ("odd", "even"):
        flat = [r for g in groups for r in g]
        flat = flat[0::2] if o["parity"] == "odd" else flat[1::2]
        return [flat]
    return groups

def plan(j):
    """Printed sides for ONE copy, in order. Each side = list of page refs (None = empty cell)."""
    o = j["opts"]
    groups = page_refs(j)
    if o["booklet"]:
        seq = [r for g in groups for r in g]
        n = max(4, -(-len(seq) // 4) * 4)
        seq += [None] * (n - len(seq))
        sides = []
        for s in range(n // 4):
            sides.append([seq[n - 1 - 2 * s], seq[2 * s]])
            sides.append([seq[2 * s + 1], seq[n - 2 - 2 * s]])
        return sides
    k, sides = o["nup"], []
    for g in groups:
        fs = [g[i:i + k] for i in range(0, len(g), k)]
        if o["duplex"] and len(groups) > 1 and len(fs) % 2:
            fs.append([])                    # every file starts on a new sheet
        sides += fs
    return sides

def has_ink(side):
    return any(c is not None for c in side)

def sheet_order(j, n_sheets):
    """(copy, sheet index) in the order sheets come out of the printer."""
    o = j["opts"]
    c = o["copies"]
    if o["collate"] or c == 1:
        return [(k, i) for k in range(c) for i in range(n_sheets)]
    return [(k, i) for i in range(n_sheets) for k in range(c)]

def passes(j):
    """Everything that will be printed, copies included.
    Returns dict: one = [sides] (one-sided) or front/back = [sides], plus 'remove' = sheet numbers
    to take out before the back pass (manual mode), and paper counts."""
    o = j["opts"]
    sides = plan(j)
    if not two_sided(o):
        c = o["copies"]
        seq = [s for k in range(c) for s in sides] if (o["collate"] or c == 1) else [s for s in sides for k in range(c)]
        ink = sum(1 for s in seq if has_ink(s))
        return {"one": seq, "front": None, "back": None, "remove": [], "sheets": len(seq), "pages": ink,
                "per_copy_sheets": len(sides)}
    fr, bk = sides[0::2], sides[1::2]
    order = sheet_order(j, len(fr))
    pad = settings.get("pad_blank_backs", True) or o["booklet"]
    front = [fr[i] for (_, i) in order]
    back, remove = [], []
    for pos, (_, i) in enumerate(order):
        if i < len(bk):
            back.append(bk[i])
        elif pad:
            back.append([])                  # blank back: the sheet passes through, stays aligned
        else:
            remove.append(pos)               # this sheet has no back: take it out
    if cfg["back_reverse"]:
        back = back[::-1]
    n = len(front)
    # numbers counted from the TOP of the flipped stack
    remove_top = sorted((p + 1) if not cfg["back_reverse"] else (n - p) for p in remove)
    ink = sum(1 for s in front if has_ink(s)) + sum(1 for s in back if has_ink(s))
    return {"one": None, "front": front, "back": back, "remove": remove_top, "sheets": n, "pages": ink,
            "per_copy_sheets": len(fr)}

def pass_list(j, part):
    p = passes(j)
    if part == "front":
        return [(s, False) for s in p["front"]]
    if part == "back":
        return [(s, True) for s in p["back"]]
    return [(s, False) for s in p["one"]]

def _src(readers, ref):
    p = readers[ref[0]].pages[ref[1]]
    try:
        p.transfer_rotation_to_content()
    except Exception:
        pass
    return p

def make_side(cells, readers, o, physical, rot180):
    pw, ph = PAPER_PT.get(o["paper"], PAPER_PT["A4"])
    m = margin_pt()
    cols, rows, land = (2, 1, True) if o["booklet"] else GRID[o["nup"]]
    if land is None:
        land = o["orient"] == "landscape"
    LW, LH = (ph, pw) if land else (pw, ph)
    page = PageObject.create_blank_page(width=pw if physical else LW, height=ph if physical else LH)
    multi = cols * rows > 1 or o["booklet"]
    inset = m if (o["fit"] or multi) else 0.0           # keep content inside the printable area
    AW, AH = LW - 2 * inset, LH - 2 * inset
    cw, chh = AW / cols, AH / rows
    gap = 0 if not multi else 8
    for i, ref in enumerate(cells):
        if ref is None:
            continue
        p = _src(readers, ref)
        b = p.mediabox
        x0, y0, w, h = float(b.left), float(b.bottom), float(b.width), float(b.height)
        c, r = i % cols, i // cols
        bx = inset + c * cw + gap / 2
        by = inset + AH - (r + 1) * chh + gap / 2
        bw, bh = cw - gap, chh - gap
        fit = min(bw / w, bh / h)
        if multi:
            k = fit
        elif o["fit"]:
            k = min(1.0, fit)                            # shrink into the printable area, never enlarge
        else:
            k = 1.0
        T = Transformation().scale(k, k).translate(bx + (bw - w * k) / 2 - x0 * k, by + (bh - h * k) / 2 - y0 * k)
        if physical and land:
            T = T.rotate(90).translate(pw, 0)
        if rot180:
            T = T.rotate(180).translate(pw, ph)
        page.merge_transformed_page(p, T)
    return page

def build_pdf(j, part=None, physical=True, limit=None, one_copy=False, sel=None):
    """The exact PDF that goes to the printer (or a preview). Returns (path, labels, sides)."""
    if not PdfReader:
        raise RuntimeError("Needs pypdf - run start.bat once with internet.")
    o = j["opts"]
    if sel is not None:
        pass
    elif one_copy:                             # preview: one copy, fronts and backs in reading order
        sides = plan(j)
        two = two_sided(o)
        sel = [(s, two and i % 2 == 1) for i, s in enumerate(sides)]
    else:
        sel = pass_list(j, part)
    if limit:
        sel = sel[:limit]
    readers = [PdfReader(f["path"], strict=False) for f in j["files"]]
    w = PdfWriter()
    labels = []
    two = two_sided(o)
    for i, (cells, is_back) in enumerate(sel):
        rot = physical and is_back and (o["booklet"] != cfg["back_rotate"])
        page = make_side(cells, readers, o, physical, rot)
        if any(c is not None and "/Group" in readers[c[0]].pages[c[1]] for c in cells):
            # keep the "transparency group" of the original page (logos with see-through parts)
            page[NameObject("/Group")] = DictionaryObject({NameObject("/S"): NameObject("/Transparency"),
                                                          NameObject("/CS"): NameObject("/DeviceRGB")})
        w.add_page(page)
        if one_copy and two:
            labels.append(f"Sheet {i // 2 + 1} · {'back' if i % 2 else 'front'}")
        else:
            labels.append(f"Sheet {i + 1}" if o["nup"] > 1 or o["booklet"] else f"Page {i + 1}")
    out = os.path.join(UPLOADS, "out_" + uuid.uuid4().hex + ".pdf")
    with open(out, "wb") as fh:
        w.write(fh)
    return out, labels, sel

# ================= COLOUR PER PAGE =================
COLOR_MIN_CHROMA = 40        # how far from grey a pixel must be to count as colour
COLOR_MIN_SHARE = 0.003      # share of the page that must be coloured (ignores tints and tiny links)
MIN_BW_RUN = 5               # B/W stretches shorter than this (between colour pages) don't get their own run

def side_key(side):
    return repr(side)

def _detect_key(j):
    o = j["opts"]
    return repr(([f["path"] for f in j["files"]], o["pages"], o["parity"], o["nup"], o["booklet"],
                 o["orient"], o["fit"], o["paper"], o["duplex"]))

def image_has_color(im):
    im = im.convert("RGB")
    r, g, b = im.split()
    hi = ImageChops.lighter(ImageChops.lighter(r, g), b)
    lo = ImageChops.darker(ImageChops.darker(r, g), b)
    n = ImageChops.subtract(hi, lo).point(lambda v: 255 if v > COLOR_MIN_CHROMA else 0).histogram()[255]
    return n > COLOR_MIN_SHARE * im.size[0] * im.size[1]

def page_colors(path, on_progress=None):
    """[True/False per page of a PDF]: does the page have real colour? (done once per file, fast)"""
    if not (pdfium and Image):
        return []
    out = []
    doc = pdfium.PdfDocument(path)
    try:
        n = len(doc)
        for i in range(n):
            pg = doc[i]
            w = pg.get_width() or 595
            out.append(image_has_color(pg.render(scale=min(0.3, 180 / w)).to_pil()))
            if on_progress and (i % 5 == 4 or i == n - 1):
                on_progress(i + 1, n)
    finally:
        doc.close()
    return out

def detect_colors(j):
    """Make sure every file has its page colours (kept for older callers)."""
    for f in j["files"]:
        if f.get("colors") is None or len(f["colors"]) != f["pages"]:
            f["colors"] = page_colors(f["path"])
    return {}

def _ref_color(j, ref):
    f = j["files"][ref[0]]
    if f.get("colors") is None or len(f["colors"]) != f["pages"]:
        f["colors"] = page_colors(f["path"])
    cols = f["colors"]
    return cols[ref[1]] if ref[1] < len(cols) else True

def side_is_color(j, side):
    o = j["opts"]
    if not has_ink(side) or o["colormode"] == "bw":
        return False
    if o["colormode"] == "color":
        return True
    ov = j.get("overrides", {}).get(side_key(side))
    if ov is not None:
        return ov
    return any(_ref_color(j, r) for r in side if r is not None)

def color_counts(j):
    """Colour / B/W printed sides and sheets for the whole job (all copies)."""
    o = j["opts"]
    sides = plan(j)
    c = o["copies"]
    cp = sum(1 for s in sides if side_is_color(j, s))
    bp = sum(1 for s in sides if has_ink(s)) - cp
    if two_sided(o):
        pairs = [sides[i:i + 2] for i in range(0, len(sides), 2)]
        cs = sum(1 for pr in pairs if any(side_is_color(j, s) for s in pr))
        bs = sum(1 for pr in pairs if any(has_ink(s) for s in pr)) - cs
    else:
        cs, bs = cp, bp
    return {"color_pages": cp * c, "bw_pages": bp * c, "color_sheets": cs * c, "bw_sheets": bs * c,
            "color_sides_one_copy": [i + 1 for i, s in enumerate(sides) if side_is_color(j, s)],
            "sides_one_copy": len(sides)}

def color_text(j):
    o = j["opts"]
    if o["colormode"] == "bw":
        return "All B/W"
    if o["colormode"] == "color":
        return "All colour"
    cc = color_counts(j)
    c = o["copies"]
    return f"Auto – {cc['color_pages'] // c} colour, {cc['bw_pages'] // c} B/W page(s) per copy"

# ================= WHO PAYS =================
def pay_shares(j):
    """{name: share 0..1} from j['payers'] and j['pay'] (split = even / each / custom)."""
    payers = [p for p in j["payers"] if p in NAMES] or ([j["who"]] if j["who"] in NAMES else NAMES[:1])
    pay = j.get("pay") or {}
    copies = j["opts"]["copies"]
    split = pay.get("split", "even")
    if len(payers) > 1 and copies > 1 and split == "each" and copies == len(payers):
        return {p: 1 / copies for p in payers}
    if len(payers) > 1 and copies > 1 and split == "custom":
        counts = {p: int(pay.get("counts", {}).get(p, 0)) for p in payers}
        if sum(counts.values()) == copies:
            return {p: n / copies for p, n in counts.items() if n > 0}
    return {p: 1 / len(payers) for p in payers}

def set_pay(j, payers, split="even", counts=None, outsider=False):
    """Validate and store who pays. Returns an error text or None."""
    payers = [p for p in NAMES if p in (payers or [])]
    if not payers:
        return "Choose who pays."
    copies = j["opts"]["copies"]
    if len(payers) > 1 and copies > 1:
        if split == "each" and copies != len(payers):
            return f"'One copy each' needs {len(payers)} copies (now {copies})."
        if split == "custom":
            counts = {p: max(0, int((counts or {}).get(p, 0))) for p in payers}
            if sum(counts.values()) != copies:
                return f"The copies must add up to {copies}."
    else:
        split = "even"
    j["payers"], j["outsider"] = payers, bool(outsider)
    j["pay"] = {"split": split if split in ("even", "each", "custom") else "even", "counts": counts or {}}
    return None

def pay_line(j, pages=None):
    """e.g. 'Person1 8 pages · Person2 4 · Person3 4'"""
    if pages is None:
        pages = passes(j)["pages"]
    parts = []
    for i, (p, f) in enumerate(pay_shares(j).items()):
        v = round(pages * f, 1)
        v = int(v) if v == int(v) else v
        parts.append(f"{p} {v}" + (" pages" if i == 0 else ""))
    return " · ".join(parts) + (" (outsider)" if j.get("outsider") else "")

def render_preview(j, maxn=8):
    """Preview images (one copy). Dashed line = printable area. Returns (jpegs, labels, total, warning)."""
    if not pdfium or not Image:
        raise RuntimeError("Preview needs pypdfium2 - run start.bat once with internet.")
    o = j["opts"]
    total = len(plan(j))
    path, labels, sel = build_pdf(j, physical=False, limit=maxn, one_copy=True)
    flags = [side_is_color(j, side) for side, _ in sel]
    out, warn = [], ""
    scale = 1.1
    mpx = int(margin_pt() * scale)
    doc = pdfium.PdfDocument(path)
    try:
        for i in range(len(doc)):
            im = doc[i].render(scale=scale).to_pil().convert("RGB")
            if not flags[i]:
                im = im.convert("L").convert("RGB")
            if not o["fit"] and not warn and mpx > 0:
                g = im.convert("L")
                W, H = g.size
                for box in [(0, 0, W, mpx), (0, H - mpx, W, H), (0, 0, mpx, H), (W - mpx, 0, W, H)]:
                    if g.crop(box).getextrema()[0] < 200:
                        warn = "Top may be cut – turn on Fit to page" if box[1] == 0 and box[3] == mpx \
                            else "Edges may be cut – turn on Fit to page"
                        break
            d = ImageDraw.Draw(im)
            W, H = im.size
            for x in range(0, W, 10):           # dashed printable-area border
                d.line([(x, mpx), (min(x + 5, W), mpx)], fill=(120, 160, 230))
                d.line([(x, H - mpx), (min(x + 5, W), H - mpx)], fill=(120, 160, 230))
            for y in range(0, H, 10):
                d.line([(mpx, y), (mpx, min(y + 5, H))], fill=(120, 160, 230))
                d.line([(W - mpx, y), (W - mpx, min(y + 5, H))], fill=(120, 160, 230))
            im = ImageOps.expand(im, border=2, fill=(160, 160, 160))
            b = io.BytesIO()
            im.save(b, "JPEG", quality=78)
            out.append(b.getvalue())
    finally:
        doc.close()
        try: os.remove(path)
        except OSError: pass
    return out, labels, total, warn, flags

# ================= TEXTS =================
def side_text(o):
    if o["booklet"]:
        return "Booklet (fold & staple)"
    if o["duplex"]:
        return "Two-sided (you flip)"
    return {"all": "One-sided", "odd": "Odd pages only", "even": "Even pages only"}[o["parity"]]

def payers_text(j):
    p = j["payers"] or ([j["who"]] if j["who"] else [])
    if len(p) == len(NAMES):
        return "Everyone"
    return ", ".join(p) or "—"

def summary(j):
    o = j["opts"]
    total = job_total(j)
    p = passes(j)
    lines = []
    if len(j["files"]) > 1:
        lines.append("Files: " + ", ".join(f"{f['name']} ({f['pages']}p)" for f in j["files"]))
    cop = f"{o['copies']}"
    if o["copies"] > 1 and total > 1:
        cop += " (collated)" if o["collate"] else " (not collated)"
    lines.append(f"Copies: {cop}")
    lines.append(f"Colour: {color_text(j)}")
    lines.append(f"Pages: {o['pages'] or 'all'} · {side_text(o)}")
    if o["nup"] > 1 and not o["booklet"]:
        lines.append(f"Layout: {o['nup']} pages per sheet")
    else:
        lines.append(f"{'Landscape' if o['orient'] == 'landscape' else 'Portrait'} · Fit to page: {'on' if o['fit'] else 'off'}")
    if has_sheets(j):
        lines.append("Excel: " + ("each sheet on one page" if o["sheetfit"] else "normal page breaks"))
    lines.append(f"📄 Paper needed: {p['sheets']} sheet(s) of {o['paper']} · ink on {p['pages']} side(s)")
    return "\n".join(lines)

def flip_text(j):
    o = j["opts"]
    p = passes(j)
    n = p["sheets"]
    first = "the LAST sheet that came out" if cfg["back_reverse"] else "the FIRST sheet that came out"
    t = (f"Front sides done ({n} sheet(s)). The printer is held for you for {settings['hold_min']} min.\n"
         f"1️⃣ Wait until all {n} sheet(s) are out.\n"
         "2️⃣ Pick up the whole stack WITHOUT changing the order.\n"
         "3️⃣ Turn the stack over like turning a book page (left ↔ right). Don't turn it upside down.\n")
    if p["remove"]:
        t += ("4️⃣ Take OUT these sheets (they have no back side), counting from the top of the flipped stack: "
              f"sheet {', '.join(map(str, p['remove']))}.\n"
              "5️⃣ Put the rest back in the paper slot like blank paper: top edge goes in first.\n"
              f"6️⃣ Tap 'Print back sides'. The printer takes {first} first.")
    else:
        t += ("4️⃣ Put it back in the paper slot like blank paper: top edge goes in first.\n"
              f"5️⃣ Tap 'Print back sides'. The printer takes {first} first.")
        if any(not has_ink(s) for s in p["back"]):
            t += "\nℹ️ Some sheets get a blank back (odd page count) – they just pass through. Leave them in."
    if o["booklet"]:
        t += "\n📖 After the back sides: fold the stack in half (page 1 outside) and staple on the fold."
    return t

DONE_BOOKLET = ("📖 Booklet done! Keep the stack in order, fold it in half so page 1 is on the outside, "
                "then staple 2 times on the fold.")

# ================= SPEED LEARNING =================
speed = {"bw": 8.0, "color": 20.0}
try:
    with open(STATS_FILE, encoding="utf-8") as fh:
        speed.update(json.load(fh))
except (OSError, ValueError):
    pass

def learn_speed(color, pages, seconds):
    if pages <= 0:
        return
    per = max(2.0, min(120.0, (seconds - settings["start_sec"]) / pages))
    key = "color" if color else "bw"
    speed[key] = round(0.7 * speed[key] + 0.3 * per, 1)
    try:
        with open(STATS_FILE, "w", encoding="utf-8") as fh:
            json.dump(speed, fh)
    except OSError:
        pass

def estimate(color, sides):
    return settings["start_sec"] + sides * speed["color" if color else "bw"]

def job_estimate(j, part=None):
    n = len(pass_list(j, part)) if (part or not two_sided(j["opts"])) else len(pass_list(j, "front"))
    return estimate(j["opts"]["colormode"] != "bw", n)

# ================= PRINTER / SPOOLER =================
_printer = {"name": None}

def printer_name():
    if settings.get("printer_name"):
        return settings["printer_name"]
    if _printer["name"] is None:
        name = ""
        if win32print:
            try:
                name = win32print.GetDefaultPrinter()
            except Exception:
                name = ""
        if not name and os.name == "nt":
            try:
                out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                      "(Get-CimInstance Win32_Printer -Filter 'Default=true').Name"],
                                     capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW)
                name = out.stdout.strip()
            except Exception:
                pass
        _printer["name"] = name
    return _printer["name"]

def driver_paper():
    """Paper size set in the Windows printer driver (should be A4)."""
    if os.name != "nt":
        return ""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              f"(Get-PrintConfiguration -PrinterName '{printer_name()}').PaperSize"],
                             capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
        return out.stdout.strip()
    except Exception:
        return ""

JOB_PROBLEMS = {0x2: "printer error", 0x20: "printer is offline", 0x40: "out of paper",
                0x200: "printer is blocked", 0x400: "printer needs attention", 0x8: "job is being deleted"}

def spooler_jobs():
    """Jobs in the Windows queue: list of dicts (JobId, pDocument, Status, TotalPages, PagesPrinted). None = unknown."""
    if win32print:
        try:
            h = win32print.OpenPrinter(printer_name())
            try:
                return list(win32print.EnumJobs(h, 0, 999, 1))
            finally:
                win32print.ClosePrinter(h)
        except Exception:
            return None
    if os.name == "nt":
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  f"Get-PrintJob -PrinterName '{printer_name()}' | Select-Object Id,DocumentName,"
                                  "TotalPages,PagesPrinted | ConvertTo-Json -Compress"],
                                 capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW)
            data = json.loads(out.stdout or "[]")
            data = data if isinstance(data, list) else [data]
            return [{"JobId": d.get("Id"), "pDocument": d.get("DocumentName") or "", "Status": 0,
                     "TotalPages": d.get("TotalPages") or 0, "PagesPrinted": d.get("PagesPrinted") or 0} for d in data]
        except Exception:
            return None
    return None

def cancel_spool_job(match, job_id=None):
    if not win32print:
        return False
    try:
        h = win32print.OpenPrinter(printer_name())
        try:
            for jb in win32print.EnumJobs(h, 0, 999, 1):
                if match in (jb.get("pDocument") or "") or (job_id is not None and jb["JobId"] == job_id):
                    win32print.SetJob(h, jb["JobId"], 0, None, 5)     # JOB_CONTROL_DELETE
                    return True
        finally:
            win32print.ClosePrinter(h)
    except Exception:
        pass
    return False

def run_sumatra(path, settings_str):
    if not os.path.exists(SUMATRA):
        raise RuntimeError("SumatraPDF.exe is missing from the folder.")
    c = [SUMATRA]
    c += ["-print-to", settings["printer_name"]] if settings.get("printer_name") else ["-print-to-default"]
    c += ["-print-settings", settings_str, "-silent", path]
    r = subprocess.run(c, timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"SumatraPDF could not print (exit code {r.returncode}).")

_spool_seen = {}     # jid -> Windows job id we are watching (for Cancel)

def spool_ids():
    js = spooler_jobs()
    return None if js is None else {x.get("JobId") for x in js}

def watch_spooler(jid, match, est, total_pages, step, offset=0, grand=None, before=None):
    """Follow our job in the Windows queue until it is printed. Reports real page counts only."""
    start = time.time()
    limit = max(est * 3, 240)
    seen = False
    last = None
    time.sleep(1)
    while time.time() - start < limit:
        js = spooler_jobs()
        if js is None:                          # can't read the queue: wait the estimate, no fake numbers
            rest = est - (time.time() - start)
            track_progress(jid, detail="Printing… (page count not available)")
            if rest > 0:
                time.sleep(min(rest, 5)); continue
            return
        mine = [x for x in js if match in (x.get("pDocument") or "")
                or (before is not None and x.get("JobId") not in before)]
        if not mine:
            if seen or time.time() - start > 20:
                return                          # gone from the queue = finished
            time.sleep(1); continue
        seen = True
        x = mine[0]
        _spool_seen[jid] = x.get("JobId")
        printed, tot = int(x.get("PagesPrinted") or 0), int(x.get("TotalPages") or 0) or total_pages
        prob = [txt for bit, txt in JOB_PROBLEMS.items() if int(x.get("Status") or 0) & bit]
        cur = (printed, tot, tuple(prob))
        if cur != last:
            last = cur
            if prob:
                track_progress(jid, detail="⚠ " + ", ".join(prob).capitalize() + " – check the printer.")
            elif printed:
                g = grand or tot
                track_progress(jid, frac=min(1.0, (offset + printed) / max(1, g)), page=offset + printed, total=g,
                               detail=f"Printing page {offset + printed} of {g}")
            else:
                track_progress(jid, detail=f"Printing… ({grand or tot} page(s) sent)" if tot else "Printing…",
                               total=(grand or tot) or None)
        time.sleep(1)

# ================= PRINT QUEUE =================
queue, recent = [], []
qcond = threading.Condition()
hold = {}
flip_waiters = []

def hold_active():
    return bool(hold) and time.time() < hold["until"] and hold["jid"] in jobs

def release_hold(jid=None):
    with qcond:
        if hold and (jid is None or hold.get("jid") == jid):
            hold.clear()
            qcond.notify_all()

def printer_busy_for(jid):
    if hold_active():
        return hold["jid"] != jid
    return any(t["jid"] != jid for t in queue)

def wait_for_turn(jid, who, notify=None, on_release=None):
    with qcond:
        if not any(w["jid"] == jid for w in flip_waiters):
            flip_waiters.append({"jid": jid, "who": who, "notify": notify, "on_release": on_release})
        qcond.notify_all()

def waiting_turn(jid):
    return any(w["jid"] == jid for w in flip_waiters)

def hold_delay():
    if not hold_active() or any(t["jid"] == hold["jid"] for t in queue):
        return 0.0
    j = jobs.get(hold["jid"])
    return min(hold["until"] - time.time(), 90) + (job_estimate(j, "back") if j else 0)

def hold_info():
    if not hold_active():
        return None
    return {"who": hold["who"], "left": fmt_time(hold["until"] - time.time())}

def enqueue(jid, part, who, via, on_start=None, on_done=None, final=True, on_release=None, kind="print"):
    j = jobs[jid]
    if kind == "print":
        n = len(pass_list(j, part))
        est = estimate(j["opts"]["colormode"] != "bw", n)
    else:
        n, est = 1, 60
    t = {"id": uuid.uuid4().hex[:8], "jid": jid, "who": (who or "Someone")[:20], "via": via, "kind": kind,
         "name": (job_name(j) + (" – back sides" if part == "back" else "")) if kind == "print" else j.get("title", "Test page"),
         "part": part, "pages": n,
         "color": j["opts"]["colormode"] != "bw", "est": est, "status": "waiting", "created": time.time(), "started": None,
         "final": final, "on_start": on_start, "on_done": on_done, "on_release": on_release, "error": None}
    with qcond:
        if part == "back":
            i = next((k for k, x in enumerate(queue) if x["status"] == "waiting"), len(queue))
            queue.insert(i, t)
        else:
            queue.append(t)
        qcond.notify_all()
    if jid in tracks:
        pos, starts, _ = ticket_wait(t["id"]) or (1, 0, 0)
        hi = hold_info()
        if pos > 1 or (hi and hold.get("jid") != jid):
            track_step(jid, "queue", detail=(f"⏸ Paused while {hi['who']} flips a two-sided job · " if hi and hold.get("jid") != jid else "")
                       + f"#{pos} in line · starts in {fmt_time(starts)}")
    return t

def ticket_wait(tid):
    with qcond:
        wait, pos = hold_delay(), 0
        for t in queue:
            pos += 1
            left = max(5, t["est"] - (time.time() - t["started"])) if t["status"] == "printing" else t["est"]
            if t["id"] == tid:
                return pos, wait, wait + left
            wait += left
    return None

def queue_wait():
    with qcond:
        total = hold_delay()
        for t in queue:
            total += max(5, t["est"] - (time.time() - t["started"])) if t["status"] == "printing" else t["est"]
        return total, len(queue)

def call(fn, *a):
    if fn:
        try:
            fn(*a)
        except Exception:
            pass

def _print_ticket(t):
    j = jobs.get(t["jid"])
    if not j:
        raise RuntimeError("file was cancelled")
    jid = t["jid"]
    o = j["opts"]
    back = t["part"] == "back"
    track_step(jid, "send2" if back else "send", detail="Checking colours…" if o["colormode"] == "auto" else "Preparing pages…")
    full = pass_list(j, t["part"])
    if t.get("done_sides"):                       # retry after a failure: skip what already printed
        full = full[t["done_sides"]:]
    # group the pages into runs: colour pages in colour, B/W pages with black ink only
    runs = []
    for side, rot in full:
        c = side_is_color(j, side)
        if runs and (runs[-1][0] == c or not has_ink(side)):
            runs[-1][1].append((side, rot))
        else:
            runs.append([c, [(side, rot)]])
    if runs and not any(has_ink(s) for s, _ in runs[0][1]) and len(runs) > 1:
        runs[1][1][:0] = runs.pop(0)[1]
    # every switch costs printer warm-up time: short B/W stretches between colour pages print in
    # colour mode too (black text still uses black ink). The log still counts them as B/W pages.
    merged = []
    for c, sel in runs:
        if not c and len(sel) < MIN_BW_RUN and len(runs) > 1:
            c = True
        if merged and merged[-1][0] == c:
            merged[-1][1].extend(sel)
        else:
            merged.append([c, list(sel)])
    runs = merged
    grand, offset = len(full), 0
    for n, (is_color, sel) in enumerate(runs):
        path, _, _ = build_pdf(j, sel=sel)
        match = os.path.basename(path)[:-4]
        t["match"] = match
        try:
            what = ("colour" if is_color else "B/W") + (f", part {n + 1} of {len(runs)}" if len(runs) > 1 else "")
            track_progress(jid, detail=f"Sending {len(sel)} page(s) to the printer ({what})…")
            # copies are already inside the PDF, pages are already the right size: print 1:1
            s = ",".join(["color" if is_color else "monochrome", "paper=" + o["paper"], "noscale", "portrait", "simplex"])
            before = spool_ids()          # jobs already in the Windows queue (ours is the new one)
            run_sumatra(path, s)          # exit code 0 = handed to Windows
            if n == 0:
                track_step(jid, "print2" if back else "print",
                           detail=f"Printing… ({grand} page(s) sent)", total=grand, est=t["est"])
            watch_spooler(jid, match, t["est"] * len(sel) / max(1, grand), len(sel), "print", offset, grand, before)
        finally:
            try: os.remove(path)
            except OSError: pass
        ink = [s for s, _ in sel if has_ink(s)]
        nc = sum(1 for s in ink if side_is_color(j, s))      # counted by what is on the page
        j["printed_pages"] += len(ink)
        j["printed_color"] += nc
        j["printed_bw"] += len(ink) - nc
        if not back:
            j["printed_sheets"] += len(sel)
        offset += len(sel)
        t["done_sides"] = t.get("done_sides", 0) + len(sel)
    if back:
        j["back_done"] = True

def worker():
    while True:
        expired, granted = None, []
        with qcond:
            while True:
                if hold and not hold_active():
                    expired = dict(hold)
                    hold.clear()
                if not hold and flip_waiters:
                    w = flip_waiters.pop(0)
                    if w["jid"] in jobs:
                        hold.update(jid=w["jid"], who=w["who"], until=time.time() + settings["hold_min"] * 60,
                                    on_release=w.get("on_release"))
                        granted.append(w)
                ready = [x for x in queue if x["status"] == "waiting" and (not hold or x["jid"] == hold["jid"])]
                if ready:
                    t = ready[0]
                    break
                if granted or expired:
                    t = None
                    break
                qcond.wait(timeout=5)
            if t:
                t["status"], t["started"] = "printing", time.time()
        for w in granted:
            threading.Thread(target=call, args=(w.get("notify"), w), daemon=True).start()
        if expired:
            call(expired.get("on_release"), expired)
        if t is None:
            continue
        call(t["on_start"], t)
        try:
            _print_ticket(t)
            learn_speed(t["color"], t["pages"], time.time() - t["started"])
            t["status"] = "done"
        except Exception as e:
            t["status"], t["error"] = "failed", str(e)
        t["finished"] = time.time()
        with qcond:
            if t in queue:
                queue.remove(t)
            recent.append(t)
            del recent[:-8]
        jid = t["jid"]
        j = jobs.get(jid)
        if t["status"] == "failed":
            if j:
                j["t"] = time.time()
                if jid in tracks:
                    track_error(jid, f"Print failed: {t['error']}")
                j["failed_part"] = t["part"]
                j["failed_done"] = t.get("done_sides", 0)
                try: log_job(j, final=False)      # pages that did print before the failure
                except Exception: pass
        elif t["final"]:
            if j:
                try: log_job(j, final=False)
                except Exception: pass
            if jid in tracks:
                p = j["printed_pages"] if j else t["pages"]
                extra = ""
                if j and not j.get("test"):
                    try: extra = " · pays: " + pay_line(j, p)
                    except Exception: pass
                track_done(jid, f"Done – {p} page(s){extra}")
            drop_job(jid)
        else:
            if j:
                try: log_job(j, final=False)      # front sides are safe even if the server stops now
                except Exception: pass
                j["front_done"], j["t"] = True, time.time()
                with qcond:
                    hold.update(jid=jid, who=t["who"], until=time.time() + settings["hold_min"] * 60,
                                on_release=t.get("on_release"))
                if jid in tracks:
                    track_step(jid, "flip", detail="Front sides done – flip the stack, then print the back sides.")
        call(t["on_done"], t)

def retry_job(jid, via="Website", on_start=None, on_done=None, on_release=None):
    """Retry the pass that failed (same job, same log id)."""
    j = jobs.get(jid)
    if not j or "failed_part" not in j:
        return None
    part = j.pop("failed_part")
    t = enqueue(jid, part, j["who"], via, on_start, on_done, final=(part != "front"),
                on_release=on_release, kind=j.get("kind", "print"))
    t["done_sides"] = j.pop("failed_done", 0)
    return t

def cancel_job(jid):
    """Cancel: remove waiting tickets, stop the spooler job if printing. Nothing gets logged for unprinted parts."""
    stopped = False
    with qcond:
        for t in list(queue):
            if t["jid"] == jid and t["status"] == "waiting":
                queue.remove(t)
        cur = next((t for t in queue if t["jid"] == jid and t["status"] == "printing"), None)
    printing = cur is not None
    if printing and cur.get("match"):
        stopped = cancel_spool_job(cur["match"], _spool_seen.get(jid))   # stop our job in the Windows queue
    if jid in tracks:
        track_error(jid, "Cancelled.", retry=False)
    if not printing:
        drop_job(jid)
    return stopped

threading.Thread(target=worker, daemon=True).start()

# ================= GOOGLE SHEET LOGGING =================
LOG_DB = os.path.join(BASE, "print_log.db")
LOG_CSV = os.path.join(BASE, "print_log.csv")
log_lock = threading.Lock()
log_wake = threading.Event()
log_state = {"last_error": "", "last_ok": None}

def _db():
    c = sqlite3.connect(LOG_DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS logs (job_id TEXT PRIMARY KEY, payload TEXT, created REAL, "
              "status TEXT, attempts INTEGER DEFAULT 0, next_try REAL, last_error TEXT, sent REAL)")
    for col in ("hold_until REAL DEFAULT 0", "meta TEXT DEFAULT ''", "group_id TEXT DEFAULT ''"):
        try:
            c.execute("ALTER TABLE logs ADD COLUMN " + col)
        except sqlite3.OperationalError:
            pass                                # column already there
    return c

def split_rows(shares, pages, sheets):
    return [{"who": n, "pages": round(pages * f, 2), "sheets": round(sheets * f, 2)} for n, f in shares.items()]

def _type_totals(j):
    """What really printed, split by type: {"Color": (pages, sheets), "B/W": (pages, sheets)}."""
    pages_c, pages_b = j.get("printed_color", 0), j.get("printed_bw", 0)
    sheets = j.get("printed_sheets", 0)
    if pages_c + pages_b == 0:
        return {}
    if pages_c == 0:
        return {"B/W": (pages_b, sheets)}
    if pages_b == 0:
        return {"Color": (pages_c, sheets)}
    # paper: a sheet counts as colour if any side on it is colour (scaled to what really printed)
    try:
        cc = color_counts(j)
        exp = cc["color_sheets"] + cc["bw_sheets"]
        cs = round(sheets * cc["color_sheets"] / exp) if exp else 0
    except Exception:
        cs = round(sheets * pages_c / (pages_c + pages_b))
    cs = min(max(cs, 1), sheets)
    return {"Color": (pages_c, cs), "B/W": (pages_b, max(sheets - cs, 0))}

def log_job(j, final=True):
    """Save the sheet row(s) for what was really printed.
    final=False (after each printed pass): saved on disk as 'open' – if the server stops before
    the job ends (power cut, restart), the printed part is still sent at the next start.
    final=True (job finished/dropped): rows wait pay_change_min minutes so 'Change who pays'
    can still fix them, then go to the sheet. Colour and B/W pages become separate rows."""
    if j.get("logged") or j.get("printed_pages", 0) <= 0:
        return
    if final:
        j["logged"] = True
    who = j["who"] if j["who"] in NAMES else (j["payers"][0] if j["payers"] else (NAMES[0] if NAMES else ""))
    test = bool(j.get("test"))                 # flip test: split between everyone, no waiting
    shares = {n: 1 / len(NAMES) for n in NAMES} if test else pay_shares(j)
    note = "TEST PAGE" if test else ("outsider" if j.get("outsider") else "")
    hold = 0 if test else settings.get("pay_change_min", 5) * 60
    base = j.setdefault("log_id", str(uuid.uuid4()))
    for typ, (pages, sheets) in _type_totals(j).items():
        entry = {"date": today(), "type": typ, "printed_by": who, "source": j.get("source", "Website"),
                 "note": note, "job_id": f"{base}-{'C' if typ == 'Color' else 'BW'}",
                 "split": split_rows(shares, pages, sheets)}
        log_enqueue(entry, hold=hold, group=base, final=final,
                    meta={"pages": pages, "sheets": sheets, "copies": j["opts"]["copies"], "who": who,
                          "payers": list(shares), "pay": j.get("pay"), "outsider": j.get("outsider", False)})

def log_enqueue(entry, hold=0, group="", meta=None, final=True):
    """Insert or update a row (a row already sent is never changed)."""
    with log_lock:
        c = _db()
        try:
            old = c.execute("SELECT status FROM logs WHERE job_id=?", (entry["job_id"],)).fetchone()
            vals = (json.dumps(entry), "pending" if final else "open", time.time() + hold,
                    json.dumps(meta or {}), group or entry["job_id"])
            if old is None:
                c.execute("INSERT INTO logs (job_id, payload, status, hold_until, meta, group_id, created, next_try) "
                          "VALUES (?,?,?,?,?,?,?,0)", (entry["job_id"],) + vals + (time.time(),))
            elif old[0] != "sent":
                c.execute("UPDATE logs SET payload=?, status=?, hold_until=?, meta=?, group_id=? WHERE job_id=?",
                          vals + (entry["job_id"],))
            c.commit()
        finally:
            c.close()
    if final:
        _csv_row(entry)
    log_wake.set()

def _csv_row(entry):
    with log_lock:
        new = not os.path.exists(LOG_CSV)
        with open(LOG_CSV, "a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["date", "type", "printed_by", "source", "note", "job_id", "total_pages", "total_sheets", "split"])
            w.writerow([entry["date"], entry["type"], entry["printed_by"], entry["source"], entry["note"],
                        entry["job_id"], round(sum(s["pages"] for s in entry["split"]), 2),
                        round(sum(s["sheets"] for s in entry["split"]), 2),
                        "; ".join(f"{s['who']} {s['pages']}p/{s['sheets']}s" for s in entry["split"])])
    log_wake.set()

def _post_log(entry):
    url, token = settings.get("sheet_url", ""), sheet_token()
    if not url or not token:
        raise RuntimeError("sheet not set up (sheet_url in settings.json / sheet_token.txt)")
    body = json.dumps(dict(entry, token=token)).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:      # follows Google's 302
        data = json.loads(r.read().decode("utf-8", "replace") or "{}")
    if not data.get("ok"):
        raise RuntimeError(str(data.get("error") or data)[:200])
    return data

def log_send_pending(force=False):
    with log_lock:
        c = _db()
        try:
            rows = c.execute("SELECT job_id, payload, attempts, next_try FROM logs WHERE status='pending' "
                             "AND COALESCE(hold_until, 0) <= ? ORDER BY created", (time.time(),)).fetchall()
        finally:
            c.close()
    for job_id, payload, attempts, next_try in rows:
        if not force and next_try and next_try > time.time():
            continue
        try:
            _post_log(json.loads(payload))
            ok, err = True, ""
        except Exception as e:
            ok, err = False, str(e).replace(sheet_token() or "\0", "***")
        with log_lock:
            c = _db()
            try:
                if ok:
                    c.execute("UPDATE logs SET status='sent', sent=?, last_error='' WHERE job_id=?", (time.time(), job_id))
                    log_state.update(last_ok=time.time(), last_error="")
                else:
                    a = attempts + 1
                    c.execute("UPDATE logs SET attempts=?, next_try=?, last_error=? WHERE job_id=?",
                              (a, time.time() + min(60 * 2 ** min(a, 6), 3600), err[:300], job_id))
                    log_state["last_error"] = err[:300]
                c.commit()
            finally:
                c.close()

def finish_open_logs():
    """At start: rows of jobs that were cut off by a stop/restart are sent with what really printed."""
    with log_lock:
        c = _db()
        try:
            rows = c.execute("SELECT job_id, payload FROM logs WHERE status='open'").fetchall()
            c.execute("UPDATE logs SET status='pending', hold_until=? WHERE status='open'", (time.time(),))
            c.commit()
        finally:
            c.close()
    for _, payload in rows:
        try: _csv_row(json.loads(payload))
        except Exception: pass
    return len(rows)

def log_sender():
    try:
        n = finish_open_logs()
        if n:
            print(f"  Print log: {n} row(s) from a job cut off by the last stop will be sent.")
    except Exception:
        pass
    while True:
        try:
            log_send_pending()
        except Exception as e:
            log_state["last_error"] = str(e)[:300]
        log_wake.wait(timeout=30)       # checks often: held rows go out soon after their change time ends
        log_wake.clear()

def pay_change_info(group):
    """Rows of one job that can still be changed: {"left": seconds, "pages": total, "copies", "who", "payers", ...} or None."""
    with log_lock:
        c = _db()
        try:
            rows = c.execute("SELECT meta, hold_until, status FROM logs WHERE group_id=?", (group,)).fetchall()
        finally:
            c.close()
    if not rows or any(s != "pending" or (h or 0) <= time.time() for _, h, s in rows):
        return None
    metas = [json.loads(m or "{}") for m, _, _ in rows]
    m = metas[0]
    return {"left": min(h for _, h, _ in rows) - time.time(), "pages": sum(x.get("pages", 0) for x in metas),
            "copies": m.get("copies", 1), "who": m.get("who"), "payers": m.get("payers", []),
            "pay": m.get("pay") or {}, "outsider": m.get("outsider", False)}

def change_pay(group, payers, split="even", counts=None, outsider=False):
    """'Change who pays' on rows still waiting. Returns (ok, text)."""
    info = pay_change_info(group)
    if not info:
        return False, "Too late – the time to change it is over (it was sent to the sheet)."
    fake = {"payers": [], "who": info["who"], "opts": {"copies": info["copies"]}, "pay": {}, "outsider": False}
    err = set_pay(fake, payers, split, counts, outsider)
    if err:
        return False, err
    shares = pay_shares(fake)
    with log_lock:
        c = _db()
        try:
            for job_id, payload, meta in c.execute("SELECT job_id, payload, meta FROM logs WHERE group_id=?", (group,)).fetchall():
                e, m = json.loads(payload), json.loads(meta or "{}")
                e["split"] = split_rows(shares, m.get("pages", 0), m.get("sheets", 0))
                if e.get("note") in ("", "outsider"):
                    e["note"] = "outsider" if fake["outsider"] else ""
                m.update(payers=list(shares), pay=fake["pay"], outsider=fake["outsider"])
                c.execute("UPDATE logs SET payload=?, meta=? WHERE job_id=?", (json.dumps(e), json.dumps(m), job_id))
            c.commit()
        finally:
            c.close()
    return True, pay_line(fake, info["pages"])

def log_retry_now():
    threading.Thread(target=log_send_pending, kwargs={"force": True}, daemon=True).start()

def log_overview(n=20):
    with log_lock:
        c = _db()
        try:
            pending = c.execute("SELECT COUNT(*) FROM logs WHERE status='pending'").fetchone()[0]
            rows = c.execute("SELECT payload, status, last_error, created, hold_until FROM logs ORDER BY created DESC LIMIT ?", (n,)).fetchall()
        finally:
            c.close()
    out = []
    for payload, status, err, created, hold_until in rows:
        e = json.loads(payload)
        out.append({"date": e["date"], "type": e["type"], "printed_by": e["printed_by"], "source": e["source"],
                    "note": e["note"], "pages": round(sum(s["pages"] for s in e["split"]), 2),
                    "sheets": round(sum(s["sheets"] for s in e["split"]), 2),
                    "payers": ", ".join(f"{s['who']} {s['pages']}" for s in e["split"]),
                    "status": status, "error": err or "",
                    "hold": status == "pending" and (hold_until or 0) > time.time()})
    return {"pending": pending, "rows": out, "configured": bool(settings.get("sheet_url") and sheet_token()),
            "last_error": log_state["last_error"]}

threading.Thread(target=log_sender, daemon=True).start()

# ================= FLIP TEST =================
def make_flip_test():
    pages = []
    try:
        font = ImageFont.load_default(size=400); small = ImageFont.load_default(size=60)
    except Exception:
        font = small = ImageFont.load_default()
    for n in range(1, 5):
        im = Image.new("RGB", (1240, 1754), "white")
        d = ImageDraw.Draw(im)
        d.polygon([(620, 80), (470, 300), (770, 300)], fill="black")
        d.text((620, 340), "TOP", font=small, fill="black", anchor="mt")
        d.text((620, 900), str(n), font=font, fill="black", anchor="mm")
        d.text((620, 1450), f"{'FRONT' if n % 2 else 'BACK'} of sheet {(n + 1) // 2}", font=small, fill="black", anchor="mm")
        pages.append(im)
    path = os.path.join(UPLOADS, "fliptest_" + uuid.uuid4().hex + ".pdf")
    pages[0].save(path, "PDF", resolution=150, save_all=True, append_images=pages[1:])
    return path

FLIP_FIX = {"ok": "✅ All correct", "rot": "🙃 Backs upside-down", "order": "🔀 Backs on wrong sheets",
            "both": "🙃🔀 Both wrong"}
FLIP_CHECK = ("🧪 When the back sides are out, check: page 2 must be on the back of page 1, "
              "page 4 on the back of page 3, both the same way up (TOP arrows match). What happened?")

def apply_flip_fix(answer):
    if answer in ("rot", "both"):
        cfg["back_rotate"] = not cfg["back_rotate"]
    if answer in ("order", "both"):
        cfg["back_reverse"] = not cfg["back_reverse"]
    save_cfg()

# ================= MISC =================
def clean_uploads():
    import shutil
    n = 0
    for name in os.listdir(UPLOADS):
        p = os.path.join(UPLOADS, name)
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
            n += 1
        except OSError:
            pass
    return n

def my_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80)); return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()
