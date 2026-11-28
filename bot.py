"""Telegram bot for the print server. Started by app.py (bot.start()). Token: bot_token.txt."""
import os, re, json, time, uuid, threading, urllib.request, urllib.parse
import core
from core import jobs, settings, NAMES

BASE = core.BASE
TOKEN_FILE = os.path.join(BASE, "bot_token.txt")
ALLOWED_FILE = os.path.join(BASE, "allowed_users.txt")
BOT = {"token": ""}
SOURCE = "Telegram bot"

sessions = {}    # chat -> {"jid", "step", "uid"}   file(s) being set up
pending = {}     # chat -> {"jid", "kind"}           waiting for back sides / flip-test answer
dirty = set()    # chats whose menu must be shown again after this batch
held_msgs = {}   # uid -> [messages] sent before the person told us their name
status = {}      # jid -> {"chat", "mid", "sent", "last", "dirty", "title", "keep"}
status_lock = threading.Lock()
callbacks = {}   # jid -> (started, finished, released)  re-used by Retry

# ---------- buttons (under the chat box) ----------
B_PRINT, B_PREVIEW, B_CANCEL, B_BACKMENU = "🖨   PRINT   🖨", "👁 Preview", "✖ Cancel", "↩ Back"
B_QUEUE, B_HELP = "📋 Queue", "❓ Help"
M_COPIES, M_PAGES, M_LAYOUT, M_PAPER, M_COLOR, M_FILES = "🔢 Copies: ", "📄 Pages: ", "🗞 Layout: ", "📏 Paper: ", "🎨 Colour: ", "🗂 Files: "
CM_BTN = {"🤖 Auto (per page)": "auto", "⚫ All B/W": "bw", "🎨 All colour": "color"}
B_FIXCOLOR = "✏️ Fix colour pages"
# two-choice settings = one button showing the current value; tap = switch
TOGGLES = {"duplex": ("📄 One-sided ⇄", "🔄 Two-sided ⇄"),
           "orient": ("📐 Portrait ⇄", "📐 Landscape ⇄"), "fit": ("🔍 Fit to page: Off ⇄", "🔍 Fit to page: On ⇄"),
           "collate": ("📚 Collate: Off ⇄", "📚 Collate: On ⇄"),
           "sheetfit": ("📊 Excel: normal pages ⇄", "📊 Excel: 1 page per sheet ⇄")}
TOGGLE_OF = {label: key for key, pair in TOGGLES.items() for label in pair}
B_ALL, B_PICK, B_ODD, B_EVEN = "All pages", "🔢 Choose page numbers", "Odd only", "Even only"
LAYOUT_BTN = {"1 per sheet": 1, "2 per sheet": 2, "4 per sheet": 4, "6 per sheet": 6, "9 per sheet": 9,
              "📖 Booklet": "booklet"}
B_BACK, B_SKIPBACK, B_LATER = "🔄   PRINT BACK SIDES   🔄", "✖ Skip back sides", "⏭ Let others print first"
FIX_BTN = {v: k for k, v in core.FLIP_FIX.items()}
IDLE_KB = [[B_QUEUE, B_HELP]]
paystate = {}    # key -> "Who pays?" window state (one inline message)

# ================= Telegram API =================
def read_token():
    try:
        with open(TOKEN_FILE, encoding="utf-8-sig") as fh:
            return fh.read().strip()
    except OSError:
        return ""

def tg(method, http_timeout=30, **params):
    for k, v in list(params.items()):
        if isinstance(v, (dict, list)):
            params[k] = json.dumps(v)
    url = f"https://api.telegram.org/bot{BOT['token']}/{method}"
    with urllib.request.urlopen(url, data=urllib.parse.urlencode(params).encode(), timeout=http_timeout) as r:
        return json.load(r)["result"]

def tg_upload(method, fields, files, ctype="image/jpeg"):
    bnd = uuid.uuid4().hex
    body = b""
    for k, v in fields.items():
        if isinstance(v, (dict, list)):
            v = json.dumps(v)
        body += f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for k, (fname, data) in files.items():
        body += (f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\n'
                 f"Content-Type: {ctype}\r\n\r\n").encode() + data + b"\r\n"
    body += f"--{bnd}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{BOT['token']}/{method}", data=body,
                                 headers={"Content-Type": f"multipart/form-data; boundary={bnd}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)["result"]

def send(chat, text, kb=None, inline=None):
    """kb = rows of buttons under the chat box ([] removes them); inline = buttons inside the message."""
    p = {"chat_id": chat, "text": text}
    if inline is not None:
        p["reply_markup"] = {"inline_keyboard": inline}
    elif kb is not None:
        p["reply_markup"] = ({"keyboard": [[{"text": x} for x in row] for row in kb],
                              "resize_keyboard": True, "is_persistent": True} if kb else {"remove_keyboard": True})
    return tg("sendMessage", **p)

def action(chat, what):
    try:
        tg("sendChatAction", chat_id=chat, action=what)
    except Exception:
        pass

# ================= people (allowed_users.txt, same format as before) =================
UNTIL_RE = re.compile(r"until (\d{4}-\d\d-\d\d \d\d:\d\d)")

def _user_lines():
    try:
        with open(ALLOWED_FILE, encoding="utf-8-sig") as fh:
            out = []
            for x in fh:
                num, _, note = x.partition("#")
                if num.strip().isdigit():
                    out.append((int(num), note.strip()))
            return out
    except OSError:
        return []

def _until(note):
    m = UNTIL_RE.search(note)
    if not m:
        return None
    try:
        return time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M"))
    except ValueError:
        return None

def allowed_users():
    now = time.time()
    return {u for u, note in _user_lines() if (_until(note) or now + 1) > now}

def expire_users():
    now = time.time()
    for uid, note in _user_lines():
        t = _until(note)
        if t and t <= now:
            remove_user(uid)
            try: send(uid, "⏱ Your printing access has ended. Send hi if you need it again.", [])
            except Exception: pass

def owner_id():
    lines = _user_lines()
    return lines[0][0] if lines else None

def admin_users():
    lines = _user_lines()
    admins = {u for u, note in lines if "admin" in note.lower()}
    if lines:
        admins.add(lines[0][0])
    return admins

def set_admin(uid, on):
    try:
        with open(ALLOWED_FILE, encoding="utf-8-sig") as fh:
            rows = fh.readlines()
    except OSError:
        return
    out = []
    for x in rows:
        num, sep, note = x.rstrip("\n").partition("#")
        if num.strip() == str(uid):
            name, bar, rest = note.partition("|")
            name = re.sub(r"\s*\(admin\)", "", name, flags=re.I).strip()
            if on:
                name += " (admin)"
            x = f"{uid}  # {name}" + (f" |{rest}" if bar else "") + "\n"
        out.append(x)
    with open(ALLOWED_FILE, "w", encoding="utf-8") as fh:
        fh.writelines(out)

def add_user(uid, name, seconds=None):
    remove_user(uid)
    clean = re.sub(r"[\r\n#|]", " ", name)[:40]
    if seconds:
        clean += " | until " + time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + seconds))
    try:
        with open(ALLOWED_FILE, encoding="utf-8-sig") as fh:
            ends_nl = fh.read().endswith("\n")
    except OSError:
        ends_nl = True
    with open(ALLOWED_FILE, "a", encoding="utf-8") as fh:
        fh.write(("" if ends_nl else "\n") + f"{uid}  # {clean}\n")

def remove_user(uid):
    try:
        with open(ALLOWED_FILE, encoding="utf-8-sig") as fh:
            keep = [x for x in fh if x.partition("#")[0].strip() != str(uid)]
        while keep and not keep[-1].strip():
            keep.pop()
        with open(ALLOWED_FILE, "w", encoding="utf-8") as fh:
            fh.writelines(keep)
    except OSError:
        pass

requests_ = {}

def request_access(m):
    u = m["from"]
    uid, chat = u["id"], m["chat"]["id"]
    name = " ".join(x for x in [u.get("first_name"), u.get("last_name")] if x) or "Someone"
    if u.get("username"):
        name += f" (@{u['username']})"
    admins = admin_users()
    if not admins:
        send(chat, f"Not allowed yet. Your Telegram ID is {uid}.\nSend this number to the printer owner.")
        return
    old = requests_.get(uid)
    if old and time.time() - old["t"] < 3600:
        send(chat, "⏳ Your request is waiting for the owner. You'll get a message when you're allowed.")
        return
    requests_[uid] = {"name": name, "chat": chat, "t": time.time()}
    send(chat, "👋 Hi! This printer is private. I've asked the owner to let you in.\nYou'll get a message here when you're allowed.")
    for a in admins:
        try:
            send(a, f"🙋 New person wants to print:\n{name}\nTelegram ID: {uid}", inline=[
                [{"text": "✅ Always", "callback_data": f"ok:{uid}"}, {"text": "⏱ 1 hour", "callback_data": f"h1:{uid}"},
                 {"text": "📅 1 day", "callback_data": f"d1:{uid}"}],
                [{"text": "❌ Deny", "callback_data": f"no:{uid}"}]])
        except Exception:
            pass

def _left(note):
    t = _until(note)
    if not t:
        return ""
    sec = t - time.time()
    return " · ⏱ " + (f"{int(sec // 60)} min left" if sec < 3600 else
                      f"{sec / 3600:.1f} h left" if sec < 86400 else f"{sec / 86400:.1f} days left")

def _plain(note):
    return note.split("|")[0].strip()

def users_markup():
    rows, admins, owner = [], admin_users(), owner_id()
    for uid, note in _user_lines():
        if uid == owner or uid not in allowed_users():
            continue
        label = re.sub(r"\s*\(admin\)", "", _plain(note), flags=re.I)[:22] or str(uid)
        if uid in admins:
            rows.append([{"text": f"⬇ Remove admin: {label}", "callback_data": f"da:{uid}"}])
        else:
            row = [{"text": f"👑 Make admin: {label}", "callback_data": f"ma:{uid}"},
                   {"text": "🗑 Remove", "callback_data": f"rm:{uid}"}]
            if _until(note):
                row.insert(1, {"text": "♾ Permanent", "callback_data": f"pm:{uid}"})
            rows.append(row)
    return rows

def users_text():
    admins, owner = admin_users(), owner_id()
    lines = []
    for uid, note in _user_lines():
        if uid in allowed_users():
            nm = core.name_for_telegram(uid)
            lines.append(f"{'⭐' if uid == owner else '👑' if uid in admins else '👤'} {_plain(note) or uid}"
                         f"{' = ' + nm if nm else ''}  ({uid}){_left(note)}")
    return "Allowed people (⭐ owner · 👑 admin · 👤 user):\n" + ("\n".join(lines) or "nobody yet")

# ================= who is this? (asked once) =================
def name_buttons(prefix, chosen=()):
    rows, row = [], []
    for n in NAMES:
        row.append({"text": ("☑ " if n in chosen else "") + n, "callback_data": f"{prefix}:{n}"})
        if len(row) == 3:
            rows.append(row); row = []
    if row:
        rows.append(row)
    return rows

def ask_name(chat, uid, again=False):
    send(chat, "👋 Which name are you? (asked only once)" if not again else "Change your name:",
         inline=name_buttons(f"me:{uid}"))

# ================= status message (one per job, edited live) =================
ICON = {"done": "✅", "active": "⏳", "todo": "▫️", "error": "❌"}

def status_text(st, t):
    lines = [st["title"]]
    for s in t["steps"]:
        lines.append(f"{ICON[s['state']]} {s['label']}")
    if t.get("detail"):
        lines.append("")
        lines.append(t["detail"])
    if not t["done"] and not t["error"]:
        n = len(t["steps"])
        d = sum(1 for s in t["steps"] if s["state"] == "done")
        frac = (d + (t.get("frac") or 0)) / max(1, n)
        filled = int(round(frac * 10))
        lines.append(f"{'▓' * filled}{'░' * (10 - filled)} {int(frac * 100)}%")
        if t.get("slow"):
            lines.append("🐢 Still working… this is taking longer than usual.")
    return "\n".join(lines)

def status_markup(jid, t):
    if t["done"]:
        return []
    if t["error"]:
        return [[{"text": "🔁 Retry", "callback_data": f"rt:{jid}"}]] if t["info"].get("can_retry") else []
    active = next((s["key"] for s in t["steps"] if s["state"] == "active"), None)
    if active in ("queue", "send", "print", "send2", "print2"):
        return [[{"text": "✖ Cancel print", "callback_data": f"cx:{jid}"}]]
    return []

def status_start(jid, chat, title):
    """Create the live status message for this job."""
    v = core.track_view(jid)
    st = {"chat": chat, "mid": None, "last": 0, "dirty": False, "title": title, "text": ""}
    text = status_text(st, v)
    try:
        m = send(chat, text, inline=status_markup(jid, v))
        st.update(mid=m["message_id"], text=text, last=time.time())
    except Exception:
        pass
    with status_lock:
        status[jid] = st

def status_stop(jid, delete=False):
    with status_lock:
        st = status.pop(jid, None)
    if st and delete and st["mid"]:
        try: tg("deleteMessage", chat_id=st["chat"], message_id=st["mid"])
        except Exception: pass

def on_track(jid, snap):
    with status_lock:
        if jid in status:
            status[jid]["dirty"] = True

def status_editor():
    """Edits status messages at most once a second (Telegram limit friendly)."""
    while True:
        time.sleep(0.4)
        with status_lock:
            todo = [(jid, st) for jid, st in status.items()
                    if (st["dirty"] or (time.time() - st["last"] > 20)) and time.time() - st["last"] >= 1.0]
        for jid, st in todo:
            st["dirty"] = False
            v = core.track_view(jid)
            if not v or not st["mid"]:
                continue
            text = status_text(st, v)
            mk = status_markup(jid, v)
            key = text + json.dumps(mk)
            st["last"] = time.time()
            if key == st["text"]:
                continue
            try:
                tg("editMessageText", chat_id=st["chat"], message_id=st["mid"], text=text,
                   reply_markup={"inline_keyboard": mk})
                st["text"] = key
            except Exception as e:
                if "429" in str(e):
                    st["last"] = time.time() + 3
            if v["done"] or (v["error"] and not v["info"].get("can_retry")):
                with status_lock:
                    status.pop(jid, None)

# ================= job menu =================
def queue_line():
    wait, n = core.queue_wait()
    hi = core.hold_info()
    if hi:
        return f"⏸ Paused while {hi['who']} flips a two-sided job · starts in {core.fmt_time(wait)}"
    return "Printer is free." if not n else f"{n} job(s) ahead · starts in {core.fmt_time(wait)}"

def tog(key, on):
    return TOGGLES[key][1 if on else 0]

def single_side(j):
    o = j["opts"]
    return not o["booklet"] and len(core.plan(dict(j, opts=dict(o, duplex=False, parity="all")))) < 2

def menu_buttons(j):
    o, total, multi = j["opts"], core.job_total(j), len(j["files"]) > 1
    cm = {"auto": "Auto", "bw": "All B/W", "color": "All colour"}[o["colormode"]]
    rows = [[B_PRINT], [B_PREVIEW], [f"{M_COPIES}{o['copies']}", f"{M_COLOR}{cm}"]]
    if o["copies"] > 1 and total > 1:
        rows.append([tog("collate", o["collate"])])
    row = []
    if total > 1:
        pg = o["pages"] or {"all": "All", "odd": "Odd", "even": "Even"}[o["parity"]]
        row.append(f"{M_PAGES}{pg}")
    if not o["booklet"] and not single_side(j):
        row.append(tog("duplex", o["duplex"]))
    if row:
        rows.append(row)
    lay = "Booklet" if o["booklet"] else f"{o['nup']} per sheet"
    rows.append([f"{M_LAYOUT}{lay}", f"{M_PAPER}{o['paper']}"])
    rows.append(([tog("orient", o["orient"] == "landscape")] if o["nup"] == 1 and not o["booklet"] else [])
                + [tog("fit", o["fit"])])
    if core.has_sheets(j):
        rows.append([tog("sheetfit", o["sheetfit"])])
    rows.append(([f"{M_FILES}{len(j['files'])}"] if multi else []) + [B_CANCEL])
    return rows

def show_menu(chat, j):
    head = (f"📎 {j['files'][0]['name']} — {core.job_total(j)} page(s)" if len(j["files"]) == 1 else
            f"📎 {len(j['files'])} files — {core.job_total(j)} pages in total (printed as one job)")
    extra = "\n🔄 Front sides first, then you flip the stack." if core.two_sided(j["opts"]) else ""
    send(chat, f"{head}\n\n{core.summary(j)}{extra}\n\n⏱ Takes {core.fmt_time(core.job_estimate(j))} · {queue_line()}\n"
               "Tap 🖨 PRINT, or tap a button to change it (⇄ = tap to switch). Send more files to add them.",
         menu_buttons(j))

def ask(chat, s):
    j = jobs.get(s["jid"])
    if not j:
        sessions.pop(chat, None)
        send(chat, "That file expired. Send it again.", IDLE_KB)
        return
    step, total = s["step"], core.job_total(j)
    if step == "menu":
        show_menu(chat, j)
    elif step == "copies":
        send(chat, "How many copies? (tap or type a number)", [["1", "2", "3"], ["4", "5", "10"], [B_BACKMENU]])
    elif step == "colormode":
        try:
            found = core.color_text(dict(j, opts=dict(j["opts"], colormode="auto")))
        except Exception:
            found = ""
        send(chat, "Colour?\n🤖 Auto = colour pages in colour, the rest with black ink only (the log counts each page as printed)."
                   + (f"\nFound: {found.replace('Auto – ', '')}." if found else ""),
             [list(CM_BTN)[:1], list(CM_BTN)[1:], [B_FIXCOLOR], [B_BACKMENU]])
    elif step == "colorpages":
        sides = core.plan(j)
        now = core.color_counts(dict(j, opts=dict(j["opts"], colormode="auto")))["color_sides_one_copy"]
        send(chat, f"Which printed pages have colour? Send numbers like 1,3 (1 to {len(sides)}), or 0 for none.\n"
                   f"Now: {', '.join(map(str, now)) or 'none'}", [[B_BACKMENU]])
    elif step == "pages":
        opts = [[B_ALL, B_PICK]] if len(j["files"]) == 1 else [[B_ALL]]
        if not core.two_sided(j["opts"]):
            opts.append([B_ODD, B_EVEN])
        send(chat, f"Which pages? ({total} pages)", opts + [[B_BACKMENU]])
    elif step == "range":
        send(chat, f"Type the page numbers, like 1-3,5  (1 to {total})", [[B_ALL], [B_BACKMENU]])
    elif step == "layout":
        send(chat, "Pages per sheet? 📖 Booklet = fold & staple (4 pages per sheet, two-sided).",
             [["1 per sheet", "2 per sheet"], ["4 per sheet", "6 per sheet", "9 per sheet"], ["📖 Booklet"], [B_BACKMENU]])
    elif step == "paper":
        send(chat, "Paper size?", [core.PAPERS[:3], core.PAPERS[3:], [B_BACKMENU]])
    elif step == "files":
        send(chat, "Tap a file to remove it:",
             [[f"❌ {i + 1}. {f['name']}"] for i, f in enumerate(j["files"])] + [[B_BACKMENU]])

def color_buttons(jid):
    j = jobs.get(jid)
    if not j:
        return []
    sides = core.plan(j)
    btns = [{"text": f"{i + 1} {'🎨' if core.side_is_color(j, sd) else '⚫'}", "callback_data": f"cl:{jid}:{i}"}
            for i, sd in enumerate(sides[:60]) if core.has_ink(sd)]
    return [btns[k:k + 5] for k in range(0, len(btns), 5)]

def send_color_buttons(chat, jid):
    send(chat, "🎨 Colour per printed page (one copy). Tap a page to switch 🎨 colour ⇄ ⚫ B/W:",
         inline=color_buttons(jid))

def bot_preview(chat, j):
    action(chat, "upload_photo")
    imgs, labels, n, warn, flags = core.render_preview(j)
    labels = [f"{l} · {'🎨 colour' if c else '⚫ B/W'}" for l, c in zip(labels, flags)]
    p = core.passes(j)
    head = (f"👁 Preview · {n} printed side(s) per copy" + (f" (first {len(imgs)})" if n > len(imgs) else "")
            + f" · {p['sheets']} sheet(s) of {j['opts']['paper']}\nDashed line = printable area.")
    if warn:
        head += f"\n⚠ {warn}"

    if j["opts"]["colormode"] == "auto":
        head += "\nWrong 🎨/⚫? Tap the page buttons below."
    if len(imgs) == 1:
        tg_upload("sendPhoto", {"chat_id": chat, "caption": f"{head}\n{labels[0]}"}, {"photo": ("p.jpg", imgs[0])})
    else:
        media = [{"type": "photo", "media": f"attach://p{i}", "caption": labels[i]} for i in range(len(imgs))]
        media[0]["caption"] = f"{head}\n{labels[0]}"
        tg_upload("sendMediaGroup", {"chat_id": chat, "media": media},
                  {f"p{i}": (f"p{i}.jpg", im) for i, im in enumerate(imgs)})

# ================= printing =================
def make_callbacks(chat, jid):
    def started(t):
        pass                                       # the status message shows it
    def finished(t):
        j = jobs.get(t["jid"])
        if t["status"] == "failed":
            send(chat, f"❌ Print failed: {t['name']}\n{t['error']}\nTap 🔁 Retry on the status message above.", IDLE_KB)
        elif t["final"]:
            done_message(chat, core.DONE_BOOKLET if t.get("booklet") else f"✅ Done: {t['name']}", t.get("log_id"), t.get("pays"))
            dirty.add(chat)
        elif j:
            pending[chat] = {"jid": t["jid"], "kind": "flip"}
            send(chat, f"📎 {t['name']}\n\n{core.flip_text(j)}\n\nNot now? Tap ⏭ to let others print; flip later.",
                 [[B_BACK], [B_LATER], [B_SKIPBACK]])
    def released(h):
        if chat in pending:
            send(chat, f"⏱ You didn't flip within {settings['hold_min']} min, so the printer moved on.\n"
                       "Your back sides are saved. When the printer is free (📋 Queue), put your flipped stack back, "
                       "then tap 🔄 PRINT BACK SIDES.", [[B_BACK], [B_SKIPBACK]])
    callbacks[jid] = (started, finished, released)
    return started, finished, released

def done_message(chat, text, log_id, pays):
    rows = None
    if log_id and core.pay_change_info(log_id):
        rows = [[{"text": f"💰 Change who pays ({settings.get('pay_change_min', 15)} min)", "callback_data": f"rp:{log_id}"}]]
    body = text + (f"\n💰 Pays: {pays}" if pays else "")
    if rows:
        send(chat, body, inline=rows)
    else:
        send(chat, body, IDLE_KB)

def start_print(chat, s, j):
    o = j["opts"]
    jid = s["jid"]
    if sessions.get(chat) is s:
        sessions.pop(chat, None)
    if not j["payers"]:
        j["payers"] = [j["who"]]
    two = core.two_sided(o)
    core.track_new(jid, ["queue", "send", "print"] + (["flip", "send2", "print2"] if two else []) + ["done"])
    started, finished, released = make_callbacks(chat, jid)
    p = core.passes(j)
    pays = core.pay_line(j) if not j.get("test") else ""
    j["pays_text"] = pays
    send(chat, f"✅ Sent. 📄 Load at least {p['sheets']} sheet(s) of {o['paper']}." + (f"\n💰 Pays: {pays}" if pays else ""), IDLE_KB)
    status_start(jid, chat, f"🖨 {core.job_name(j)}")
    t = core.enqueue(jid, "front" if two else None, j["who"], SOURCE, started, finished, final=not two, on_release=released)
    t.update(booklet=o["booklet"], log_id=None if j.get("test") else j["log_id"], pays=pays)

def back_sides(chat, p):
    j = jobs.get(p["jid"])
    jid = p["jid"]
    started, finished, released = callbacks.get(jid) or make_callbacks(chat, jid)
    if core.printer_busy_for(jid):
        def turn(w, chat=chat, name=core.job_name(j)):
            send(chat, f"🔔 Your turn! The printer is free and held for you for {settings['hold_min']} min.\n"
                       f"Put your flipped stack in now, then tap 🔄 PRINT BACK SIDES. ({name})",
                 [[B_BACK], [B_LATER], [B_SKIPBACK]])
        def missed(h, chat=chat):
            send(chat, f"⏱ You didn't start within {settings['hold_min']} min, so the printer moved on.\n"
                       "Tap 🔄 PRINT BACK SIDES again when you're ready.", [[B_BACK], [B_SKIPBACK]])
        core.wait_for_turn(jid, j["who"], turn, missed)
        core.track_step(jid, "flip", detail="⏳ Someone else is printing. Don't load your stack yet.")
        send(chat, "⏳ Someone else is printing right now. DON'T load your stack yet.\n"
                   "I'll message you the moment the printer is free — it will be held for you.", [[B_SKIPBACK]])
        return
    pending.pop(chat, None)
    test = j.get("test")

    def done(t):
        if t["status"] == "failed":
            finished(t)
        elif test:
            pending[chat] = {"jid": None, "kind": "test"}
            send(chat, core.FLIP_CHECK, [[v] for v in core.FLIP_FIX.values()])
        else:
            done_message(chat, core.DONE_BOOKLET if j["opts"]["booklet"] else f"✅ Done (both sides): {t['name']}",
                         j["log_id"], j.get("pays_text"))
            dirty.add(chat)
    callbacks[jid] = (started, done, released)
    with status_lock:
        live = jid in status
    if not live:
        status_start(jid, chat, f"🖨 {core.job_name(j)} – back sides")
    core.enqueue(jid, "back", j["who"], SOURCE, started, done, final=True)
    send(chat, "🔄 Back sides sent.", [])

def handle_pending(chat, text):
    p = pending.get(chat)
    if not p:
        return False
    if p["kind"] == "flip" and text in (B_BACK, B_SKIPBACK, B_LATER):
        j = jobs.get(p["jid"])
        if not j:
            pending.pop(chat, None); send(chat, "That job expired.", IDLE_KB); return True
        if text == B_SKIPBACK:
            pending.pop(chat, None)
            core.track_done(p["jid"], f"Done – back sides skipped ({j['printed_pages']} page(s))")
            core.drop_job(p["jid"])
            send(chat, "Back sides skipped.", IDLE_KB); dirty.add(chat); return True
        if text == B_LATER:
            core.release_hold(p["jid"])
            core.track_step(p["jid"], "flip", detail="⏭ Printer released. Your back sides are saved.")
            send(chat, "⏭ Printer released — others can print now. Your back sides are saved.\n"
                       "When you're ready, tap 🔄 PRINT BACK SIDES (don't load your stack yet).", [[B_BACK], [B_SKIPBACK]])
            return True
        back_sides(chat, p)
        return True
    if p["kind"] == "test" and text in FIX_BTN:
        pending.pop(chat, None)
        core.apply_flip_fix(FIX_BTN[text])
        send(chat, "Great, two-sided printing is set up correctly. ✅" if FIX_BTN[text] == "ok" else
             "Saved ✅ From now on two-sided prints use the fixed setting. Run /fliptest again to check.", IDLE_KB)
        return True
    return False

def handle_answer(chat, s, text):
    j = jobs.get(s["jid"])
    if not j:
        sessions.pop(chat, None); send(chat, "That file expired. Send it again.", IDLE_KB); return
    o, step, total = j["opts"], s["step"], core.job_total(j)
    if text == B_CANCEL:
        sessions.pop(chat, None)
        if not any(t["jid"] == s["jid"] for t in core.queue):
            core.drop_job(s["jid"], log=False)
        send(chat, "✖ Cancelled.", IDLE_KB)
        return
    if text == B_BACKMENU and step != "menu":
        s["step"] = "menu"; return ask(chat, s)
    if step == "menu":
        if text in (B_PRINT, "Print", "print", "/print"):
            return pay_start(chat, "print", jid=s["jid"])
        if text == B_PREVIEW:
            def work():                       # own thread: other people's buttons keep working meanwhile
                try:
                    bot_preview(chat, j)
                    if o["colormode"] == "auto":
                        send_color_buttons(chat, s["jid"])
                    send(chat, "Looks good? Tap 🖨 PRINT, or change a setting.", menu_buttons(j))
                except Exception as e:
                    send(chat, f"Preview failed: {e}")
            threading.Thread(target=work, daemon=True).start()
            return
        if text in TOGGLE_OF:
            key = TOGGLE_OF[text]
            if key == "orient":
                o["orient"] = "portrait" if o["orient"] == "landscape" else "landscape"
                o["orient_set"] = True
            elif key == "sheetfit":
                o["sheetfit"] = not o["sheetfit"]
                action(chat, "typing")
                try:
                    core.reconvert_sheets(j)
                except Exception as e:
                    send(chat, f"Could not convert: {e}")
            elif key == "duplex":
                o["duplex"] = not o["duplex"]
                if o["duplex"]:
                    o["parity"] = "all"
            else:
                o[key] = not o[key]
            return ask(chat, s)
        for prefix, st in [(M_COLOR, "colormode"), (M_COPIES, "copies"), (M_PAGES, "pages"), (M_LAYOUT, "layout"),
                           (M_PAPER, "paper"), (M_FILES, "files")]:
            if text.startswith(prefix):
                s["step"] = st; return ask(chat, s)
        return ask(chat, s)
    if step == "colormode":
        if text == B_FIXCOLOR:
            core.set_colormode(o, "auto")
            send_color_buttons(chat, s["jid"])
            s["step"] = "menu"; return ask(chat, s)
        if text not in CM_BTN: return ask(chat, s)
        core.set_colormode(o, CM_BTN[text])
    elif step == "colorpages":
        sides = core.plan(j)
        t = text.replace(" ", "")
        if t == "0":
            pick = set()
        elif core.range_ok(t, len(sides)):
            pick = set(core.parse_range(t, len(sides)))
        else:
            send(chat, f"Send numbers like 1,3 (1 to {len(sides)}), or 0 for none."); return
        for i, sd in enumerate(sides, 1):
            j["overrides"][core.side_key(sd)] = i in pick
    elif step == "copies":
        if not text.isdigit() or not 1 <= int(text) <= 50:
            send(chat, "Send a number from 1 to 50."); return
        o["copies"] = int(text)
    elif step == "pages":
        if text == B_PICK and len(j["files"]) == 1:
            s["step"] = "range"; return ask(chat, s)
        if text not in (B_ALL, B_ODD, B_EVEN): return ask(chat, s)
        o["pages"] = ""
        o["parity"] = {B_ODD: "odd", B_EVEN: "even"}.get(text, "all")
        if o["parity"] != "all":
            o["duplex"] = False
    elif step == "range":
        t = text.replace(" ", "").lower()
        if text == B_ALL:
            o["pages"] = ""
        elif core.range_ok(t, total):
            o["pages"], o["parity"] = t, "all"
        else:
            send(chat, f"Wrong format. Send like 1-3,5 (pages 1 to {total})."); return
    elif step == "layout":
        if text not in LAYOUT_BTN: return ask(chat, s)
        v = LAYOUT_BTN[text]
        o["booklet"] = v == "booklet"
        o["nup"] = 1 if o["booklet"] else v
        if o["booklet"]:
            o["duplex"], o["parity"] = False, "all"
    elif step == "paper":
        if text not in core.PAPERS: return ask(chat, s)
        o["paper"] = text
    elif step == "files":
        m = re.match(r"❌ (\d+)\. ", text)
        if not m or not 1 <= int(m.group(1)) <= len(j["files"]): return ask(chat, s)
        core.remove_file(j, int(m.group(1)) - 1)
        if not j["files"]:
            sessions.pop(chat, None); core.drop_job(s["jid"], log=False); send(chat, "All files removed.", IDLE_KB); return
    if single_side(j):
        o["duplex"], o["parity"] = False, "all"
    s["step"] = "menu"
    ask(chat, s)

# ================= receiving files (real download %) =================
def download(url, path, jid, name):
    with urllib.request.urlopen(url, timeout=120) as r, open(path, "wb") as fh:
        size = int(r.headers.get("Content-Length") or 0)
        got, last = 0, 0
        while True:
            chunk = r.read(64 * 1024)
            if not chunk:
                break
            fh.write(chunk)
            got += len(chunk)
            if size and time.time() - last > 0.5:
                last = time.time()
                core.track_progress(jid, frac=got / size,
                                    detail=f"{name}: {got / 1048576:.1f} of {size / 1048576:.1f} MB ({int(100 * got / size)}%)")

def bot_file(m, chat, uid, who):
    if m.get("document"):
        file_id, name = m["document"]["file_id"], m["document"].get("file_name", "file")
        size = m["document"].get("file_size") or 0
    else:
        file_id, name, size = m["photo"][-1]["file_id"], "photo.jpg", m["photo"][-1].get("file_size") or 0
    ext = os.path.splitext(name)[1].lower()
    if ext not in core.ALLOWED:
        send(chat, f"{name}: this file type can't be printed. Send PDF, photos, Word, PowerPoint or Excel.")
        return
    if size > 20 * 1024 * 1024:
        send(chat, f"{name} is bigger than 20 MB – Telegram bots can't download that. Use the web page instead.")
        return
    s = sessions.get(chat)
    if not s or s["jid"] not in jobs:
        core.cleanup_jobs()
        s = sessions[chat] = {"jid": core.new_job(who, SOURCE), "step": "menu", "uid": uid}
    jid = s["jid"]
    status_stop(jid, delete=True)                     # old "receiving" message of this job
    office = ext in core.OFFICE_EXT
    core.track_new(jid, ["receive"] + (["convert"] if office else []) + ["ready"])
    core.track_step(jid, "receive", detail=f"{name}: starting download…", frac=0)
    status_start(jid, chat, f"📥 {name}")
    action(chat, "upload_document")
    path = os.path.join(core.UPLOADS, uuid.uuid4().hex + ext)
    try:
        info = tg("getFile", file_id=file_id)
        download(f"https://api.telegram.org/file/bot{BOT['token']}/{info['file_path']}", path, jid, name)
        if office:
            core.track_step(jid, "convert", detail=f"Converting {name} to PDF…")
            action(chat, "typing")
        core.add_file(jid, path, name,
                      on_colors=lambda k, n: core.track_progress(jid, detail=f"{name}: checking colour pages {k}/{n}…"))
        core.track_step(jid, "ready", detail=f"{core.job_total(jobs[jid])} page(s) ready")
    except Exception as e:
        core.track_error(jid, f"{name}: {e}", retry=False)
        send(chat, f"❌ {name}: {e}\nSend the file again.")
        if jid in jobs and not jobs[jid]["files"]:
            core.drop_job(jid, log=False); sessions.pop(chat, None)
        return
    time.sleep(1.2)                                   # let the last edit show, then tidy up
    status_stop(jid, delete=True)
    s["step"] = "menu"
    dirty.add(chat)

# ================= who pays (asked on every print) =================
def pay_start(chat, kind, jid=None, group=None):
    key = uuid.uuid4().hex[:8]
    st = {"key": key, "chat": chat, "kind": kind, "jid": jid, "group": group, "screen": "A",
          "payers": [], "split": "even", "counts": {}, "outsider": False, "mid": None}
    if kind == "repay":
        info = core.pay_change_info(group)
        if not info:
            send(chat, "Too late – the time to change it is over (it was sent to the sheet).")
            return
        st.update(who=info["who"], copies=info["copies"], ink=info["pages"])
    paystate[key] = st
    for k in [k for k, v in paystate.items() if v["chat"] == chat and k != key and v["kind"] == kind]:
        paystate.pop(k, None)                    # only one open window per chat
    text, rows = pay_screen(st)
    m = send(chat, text, inline=rows)
    st["mid"] = m.get("message_id") if isinstance(m, dict) else None

def _pay_numbers(st):
    if st["kind"] == "print":
        j = jobs.get(st["jid"])
        if not j:
            return None
        return j["who"], j["opts"]["copies"], core.passes(j)["pages"]
    return st["who"], st["copies"], st["ink"]

def _pay_fake(st, who, copies):
    return {"payers": st["payers"], "who": who, "opts": {"copies": copies},
            "pay": {"split": st["split"], "counts": st["counts"]}, "outsider": st["outsider"]}

def pay_screen(st):
    nums = _pay_numbers(st)
    if not nums:
        return "That file expired. Send it again.", []
    who, copies, ink = nums
    k = st["key"]
    b = lambda text, act: {"text": text, "callback_data": f"pw:{k}:{act}"}
    back = [b("↩ Back", "A")]
    sc = st["screen"]
    if sc == "A":
        return ("💰 Who pays?" + (" (change)" if st["kind"] == "repay" else ""),
                [[b(f"👤 Just me ({who})", "me")], [b(f"👥 Everyone ({len(NAMES)} share it)", "all")],
                 [b("☑ Choose people", "pick")], [b("🙋 For an outsider (I pay)", "out")], [b("✖ Cancel", "x")]])
    if sc == "P":
        rows, row = [], []
        for n in NAMES:
            row.append(b(("☑ " if n in st["payers"] else "◻ ") + n, "t:" + n))
            if len(row) == 3:
                rows.append(row); row = []
        if row:
            rows.append(row)
        rows.append(back + ([b("Next ▶", "next")] if st["payers"] else []))
        return "☑ Tick who shares it, then Next.", rows
    if sc == "S":
        rows = [[b("➗ Equally – everyone pays the same", "even")]]
        if copies == len(st["payers"]):
            rows.append([b("📄 One copy each", "each")])
        rows.append([b("✏️ Different amounts", "custom")])
        return f"How do you split {copies} copies?", rows + [back]
    if sc == "C":
        total = sum(st["counts"].get(p, 0) for p in st["payers"])
        rows = [[b("−", "c-:" + p), b(f"{p}: {st['counts'].get(p, 0)}", "noop"), b("+", "c+:" + p)] for p in st["payers"]]
        rows.append(back + ([b("Next ▶", "confirm")] if total == copies else []))
        return f"✏️ Copies per person: {total} of {copies}", rows
    # F = check line
    line = core.pay_line(_pay_fake(st, who, copies), ink)
    return (f"Check:\n{line}", [[b("🖨 Print" if st["kind"] == "print" else "💾 Save", "go")], [b("↩ Change", "A")]])

def pay_action(st, act):
    """Returns 'go' when the choice is final."""
    nums = _pay_numbers(st)
    if not nums:
        return None
    who, copies, _ = nums
    if act == "A":
        st["screen"] = "A"
    elif act in ("me", "out"):
        st.update(payers=[who], outsider=act == "out", split="even")
        return "go"
    elif act == "all":
        st.update(payers=list(NAMES), outsider=False)
        act = "next"
    elif act == "pick":
        st.update(screen="P", outsider=False, payers=[p for p in st["payers"] if p in NAMES])
    elif act.startswith("t:"):
        n = act[2:]
        if n in NAMES:
            st["payers"] = [p for p in NAMES if (p in st["payers"]) != (p == n)]
    elif act in ("even", "each"):
        st["split"] = act; st["screen"] = "F"
    elif act == "custom":
        st["split"] = "custom"; st["screen"] = "C"
    elif act.startswith("c+:") or act.startswith("c-:"):
        p = act[3:]
        total = sum(st["counts"].get(x, 0) for x in st["payers"])
        if act[1] == "+" and total < copies:
            st["counts"][p] = st["counts"].get(p, 0) + 1
        elif act[1] == "-":
            st["counts"][p] = max(0, st["counts"].get(p, 0) - 1)
    elif act == "confirm":
        st["screen"] = "F"
    elif act == "go":
        return "go"
    if act == "next":
        if len(st["payers"]) > 1 and copies > 1:
            st["screen"] = "S"
        else:
            st.update(split="even", screen="F")
    return None

def pay_callback(q, val, ans, edit):
    key, _, act = val.partition(":")
    st = paystate.get(key)
    if not st:
        ans("This window has expired.")
        return edit("Expired – tap 🖨 PRINT again.")
    chat = st["chat"]
    if act == "noop":
        return ans()
    if act == "x":
        paystate.pop(key, None)
        ans()
        return edit("✖ Not printed. Change settings or tap 🖨 PRINT again.")
    if pay_action(st, act) != "go":
        ans()
        text, rows = pay_screen(st)
        return edit(text, rows)
    paystate.pop(key, None)
    pay = (st["payers"], st["split"], st["counts"], st["outsider"])
    if st["kind"] == "repay":
        ok, text = core.change_pay(st["group"], *pay)
        ans("Saved" if ok else "Not saved")
        return edit(f"✅ Saved. 💰 Pays: {text}" if ok else f"❌ {text}")
    j = jobs.get(st["jid"])
    s = sessions.get(chat)
    if not j or not s or s["jid"] != st["jid"]:
        ans()
        return edit("That file expired or was already printed.")
    err = core.set_pay(j, *pay)
    if err:
        ans(err)
        st["screen"] = "A"; paystate[key] = st
        text, rows = pay_screen(st)
        return edit(f"❌ {err}\n\n{text}", rows)
    ans("Printing")
    edit(f"💰 Pays: {core.pay_line(j)}")
    start_print(chat, s, j)

# ================= inline buttons =================
def bot_callback(q):
    uid = q["from"]["id"]
    msg = q.get("message") or {}
    chat = (msg.get("chat") or {}).get("id", uid)
    data = q.get("data") or ""

    def ans(text=""):
        try: tg("answerCallbackQuery", callback_query_id=q["id"], text=text)
        except Exception: pass

    def edit(text, rows=None):
        p = {"chat_id": chat, "message_id": msg["message_id"], "text": text}
        if rows is not None:
            p["reply_markup"] = {"inline_keyboard": rows}
        try: tg("editMessageText", **p)
        except Exception: pass

    kind, _, val = data.partition(":")
    # ----- everyone (allowed people) -----
    if kind in ("me", "pw", "rp", "rt", "cx", "cl"):
        if uid not in allowed_users():
            return ans("Not allowed.")
        if kind == "me":
            target, _, name = val.partition(":")
            if str(uid) != target or name not in NAMES:
                return ans()
            core.set_telegram_name(uid, name)
            ans(f"Hi {name}!")
            edit(f"✅ You are {name}. (/me to change)")
            for m in held_msgs.pop(uid, []):
                try: bot_message(m)
                except Exception: pass
            return
        if kind == "pw":
            return pay_callback(q, val, ans, edit)
        if kind == "cl":
            jid, _, i = val.partition(":")
            j = jobs.get(jid)
            if not j or not i.isdigit():
                return ans("That file expired.")
            sides = core.plan(j)
            if int(i) >= len(sides):
                return ans()
            sd = sides[int(i)]
            j["overrides"][core.side_key(sd)] = not core.side_is_color(j, sd)
            ans("Colour" if j["overrides"][core.side_key(sd)] else "B/W")
            edit("🎨 Colour per printed page (one copy). Tap a page to switch 🎨 colour ⇄ ⚫ B/W:", color_buttons(jid))
            return
        if kind == "rp":
            ans()
            return pay_start(chat, "repay", group=val)
        if kind == "rt":
            j = jobs.get(val)
            if not j:
                return ans("Nothing to retry – send the file again.")
            started, finished, released = callbacks.get(val) or make_callbacks(chat, val)
            t = core.retry_job(val, SOURCE, started, finished, released)
            if not t:
                return ans("Nothing to retry.")
            with status_lock:
                if val not in status:
                    status[val] = {"chat": chat, "mid": msg.get("message_id"), "last": 0, "dirty": True,
                                   "title": f"🖨 {core.job_name(j)}", "text": ""}
            return ans("Trying again…")
        if kind == "cx":
            core.cancel_job(val)
            return ans("Cancelled")
        return ans()
    # ----- admins only -----
    if uid not in admin_users():
        return ans("Only the admin can do this.")
    if not val.isdigit():
        return ans()
    target = int(val)
    if kind in ("ok", "h1", "d1", "no") and target not in requests_:
        ans("Already handled by an admin.")
        return edit(f"Already handled: ID {target} is {'✅ allowed' if target in allowed_users() else '❌ not allowed'}.")
    req = requests_.pop(target, None)
    name = req["name"] if req else str(target)
    if kind in ("ok", "h1", "d1"):
        secs = {"ok": None, "h1": 3600, "d1": 86400}[kind]
        span = {"ok": "always", "h1": "for 1 hour", "d1": "for 1 day"}[kind]
        add_user(target, name, secs)
        ans(f"Allowed {span} ✅")
        edit(f"✅ Allowed {span}: {name}  ({target})")
        until = "" if not secs else f"\n⏱ Your access lasts until {time.strftime('%H:%M %d %b', time.localtime(time.time() + secs))}."
        try:
            c = req["chat"] if req else target
            send(c, f"✅ You're in! You can print now.{until}\nSend me a PDF or photo "
                    f"(from WhatsApp: Share → Telegram → this bot).", IDLE_KB)
            if not core.name_for_telegram(target):
                ask_name(c, target)
        except Exception:
            pass
    elif kind == "no":
        ans("Denied")
        edit(f"❌ Denied: {name}  ({target})")
        try: send(req["chat"] if req else target, "Sorry, the owner didn't allow access to this printer.")
        except Exception: pass
    elif kind == "pm":
        note = next((n for u, n in _user_lines() if u == target), "")
        add_user(target, _plain(note) or str(target))
        ans("Now permanent ♾")
        edit(users_text(), users_markup())
        try: send(target, "♾ Your printing access no longer has a time limit.")
        except Exception: pass
    elif kind in ("ma", "da"):
        if target == owner_id():
            return ans("The owner always stays admin.")
        set_admin(target, kind == "ma")
        ans("Done ✅")
        edit(users_text(), users_markup())
        try:
            if kind == "ma":
                send(target, "👑 You are now an admin of this printer. You'll get requests from new people "
                             "with Allow / Deny buttons. /users shows everyone.")
                bot_setup()
            else:
                send(target, "You are no longer an admin of this printer (you can still print).")
        except Exception:
            pass
    elif kind == "rm":
        if target in admin_users():
            return ans("Remove their admin role first.")
        remove_user(target)
        ans("Removed")
        edit(users_text(), users_markup())
        try: send(target, "Your access to this printer was removed by the owner.", [])
        except Exception: pass

# ================= messages =================
def help_text(uid):
    return (f"👋 {settings['server_name']}\nSend me PDFs, photos, Word, PowerPoint or Excel files (one or many) and I'll print them.\n"
            "Buttons with ⇄ switch with one tap. 👁 Preview shows the pages, 🖨 PRINT prints.\n"
            "A message above shows live progress (page X of Y).\n"
            "After 🖨 PRINT you choose who pays (just me / everyone / choose people).\n"
            "/status – printer queue\n/me – change your name"
            + ("\n/fliptest – set up two-sided printing" if settings["flip_test"] else "")
            + ("\n👑 /users – allowed people. New people ask you automatically." if uid in admin_users() else ""))

def bot_message(m):
    chat, uid = m["chat"]["id"], m["from"]["id"]
    if uid not in allowed_users():
        return request_access(m)
    who = core.name_for_telegram(uid)
    text = (m.get("text") or "").strip()
    if not who:
        if text != "/me":
            held_msgs.setdefault(uid, []).append(m)
            del held_msgs[uid][:-10]
            if len(held_msgs[uid]) > 1:
                return
        return ask_name(chat, uid)
    if m.get("document") or m.get("photo"):
        return bot_file(m, chat, uid, who)
    if handle_pending(chat, text):
        return
    if text in ("/status", "/queue", B_QUEUE):
        lines = []
        for t in list(core.queue):
            w = core.ticket_wait(t["id"])
            if w:
                head = "🖨 now" if t["status"] == "printing" else f"#{w[0]}"
                lines.append(f"{head} {t['who']} — {t['name']} · done in {core.fmt_time(w[2])}")
        hi = core.hold_info()
        if hi:
            lines.insert(0, f"⏸ Paused: {hi['who']} is flipping a two-sided job (max {hi['left']}).")
        send(chat, "\n".join(lines) or "Printer is free. ✅")
        return
    if text == "/me":
        return ask_name(chat, uid, again=True)
    if text == "/fliptest" and settings["flip_test"]:
        jid = core.new_job(who, SOURCE)
        jobs[jid]["opts"].update(duplex=True)
        core.add_file(jid, core.make_flip_test(), "Flip test")
        jobs[jid].update(test=True, payers=list(NAMES))
        start_print(chat, {"jid": jid, "uid": uid}, jobs[jid])
        return
    if text == "/users" and uid in admin_users():
        send(chat, users_text())
        mk = users_markup()
        if mk:
            send(chat, "Manage people:", inline=mk)
        return
    if text in ("/help", "/start", B_HELP):
        send(chat, help_text(uid), IDLE_KB if chat not in sessions else None)
        return
    if chat in sessions:
        handle_answer(chat, sessions[chat], text)
        return
    send(chat, "Send me a PDF, photo, Word, PowerPoint or Excel file to print. /help for more.", IDLE_KB)

def bot_setup():
    try:
        cmds = [{"command": "status", "description": "Printer queue"},
                {"command": "me", "description": "Change your name"},
                {"command": "help", "description": "How to use"}]
        if settings["flip_test"]:
            cmds.insert(2, {"command": "fliptest", "description": "Set up two-sided printing"})
        tg("setMyCommands", commands=cmds)
        for a in admin_users():
            try:
                tg("setMyCommands", commands=cmds + [{"command": "users", "description": "Allowed people (admin)"}],
                   scope={"type": "chat", "chat_id": a})
            except Exception:
                pass
        tg("setMyShortDescription", short_description=f"{settings['server_name']}: send a PDF, photo, Word, PowerPoint or Excel file — it prints.")
    except Exception:
        pass

def handle(fn, *a):
    try:
        fn(*a)
    except Exception as e:
        try:
            m = a[0]
            chat = (m.get("chat") or (m.get("message") or {}).get("chat") or {}).get("id")
            if chat:
                send(chat, f"Error: {e}")
        except Exception:
            pass

def bot_loop():
    offset = 0
    bot_setup()
    for a in admin_users():
        try:
            send(a, f"🔌 {settings['server_name']} server started ({time.strftime('%H:%M, %d %b')}).\n"
                    "If there was a power cut or restart, jobs from before it were lost — ask people to send them again.")
        except Exception:
            pass
    while True:
        try:
            expire_users()
        except Exception:
            pass
        try:
            updates = tg("getUpdates", http_timeout=40, timeout=25, offset=offset,
                         allowed_updates=["message", "callback_query"])
        except Exception:
            time.sleep(5); continue
        for u in updates:
            offset = u["update_id"] + 1
            if u.get("callback_query"):
                # own thread: a long action (preview, download) never blocks the buttons
                threading.Thread(target=handle, args=(bot_callback, u["callback_query"]), daemon=True).start()
            elif u.get("message"):
                m = u["message"]
                handle(bot_message, m)              # in order (files of one batch join one job)
        for chat in list(dirty):
            dirty.discard(chat)
            s = sessions.get(chat)
            if s and s["step"] == "menu" and chat not in pending:
                try: ask(chat, s)
                except Exception: pass

def start():
    BOT["token"] = read_token()
    if not BOT["token"]:
        print("  Telegram bot: OFF (no bot_token.txt)\n")
        return
    core.track_listeners.append(on_track)
    threading.Thread(target=status_editor, daemon=True).start()
    threading.Thread(target=bot_loop, daemon=True).start()
    print("  Telegram bot: ON\n")
