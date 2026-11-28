"""Room Print Server - web page + Telegram bot for a USB printer on Windows.
Start with start.bat. Settings: settings.json. Secrets: bot_token.txt, sheet_token.txt."""
import os, sys, io, json, time, uuid, threading, base64, socket
from flask import Flask, request, jsonify, Response, render_template_string, send_file
import core
from core import jobs, settings, NAMES

app = Flask(__name__)

@app.after_request
def no_cache(resp):
    # phones must always load the newest page (an old page in the browser cache shows old buttons)
    resp.headers["Cache-Control"] = "no-store"
    return resp
app.config["MAX_CONTENT_LENGTH"] = settings["max_mb"] * 1024 * 1024

# ================= helpers =================
def apply_opts(j, d):
    """Apply settings sent by the web page (only known keys, validated)."""
    o = j["opts"]
    try:
        o["copies"] = max(1, min(50, int(d.get("copies", o["copies"]))))
    except (TypeError, ValueError):
        pass
    if d.get("colormode") in core.COLORMODES:
        core.set_colormode(o, d["colormode"])
    o["collate"] = bool(d.get("collate", o["collate"]))
    o["fit"] = bool(d.get("fit", o["fit"]))
    if "landscape" in d:
        new = "landscape" if d["landscape"] else "portrait"
        if new != o["orient"]:
            o["orient"], o["orient_set"] = new, True
    lay = str(d.get("layout", "1"))
    o["booklet"] = lay == "booklet"
    o["nup"] = int(lay) if lay.isdigit() and int(lay) in core.NUPS else 1
    o["duplex"] = bool(d.get("twosided")) and not o["booklet"]
    pm = d.get("pagemode", "all")
    o["parity"] = pm if pm in ("odd", "even") and not core.two_sided(o) else "all"
    if d.get("paper") in core.PAPERS:
        o["paper"] = d["paper"]
    if "sheetfit" in d and bool(d["sheetfit"]) != o["sheetfit"]:
        o["sheetfit"] = bool(d["sheetfit"])
        core.reconvert_sheets(j)
    o["pages"] = ""
    if pm == "pick" and len(j["files"]) == 1:
        pages = str(d.get("pages", "")).replace(" ", "")
        if pages:
            if not core.range_ok(pages, j["files"][0]["pages"]):
                return f"Page numbers are wrong. This file has {j['files'][0]['pages']} page(s). Use like 1-3,5"
            o["pages"] = pages
    if d.get("who") in NAMES:
        j["who"] = d["who"]
    if len(core.plan(dict(j, opts=dict(o, duplex=False, parity="all")))) < 2 and not o["booklet"]:
        o["duplex"], o["parity"] = False, "all"
    return None

def job_info(j, colors=False):
    p = core.passes(j)
    d = {"files": [{"name": f["name"], "pages": f["pages"]} for f in j["files"]],
         "total": core.job_total(j), "landscape": j["opts"]["orient"] == "landscape",
         "has_sheets": core.has_sheets(j), "sheets": p["sheets"], "ink": p["pages"], "copies": j["opts"]["copies"],
         "est": core.fmt_time(core.job_estimate(j)), "log_id": j["log_id"]}
    if colors:
        try:
            d["colortext"] = core.color_text(j)
        except Exception:
            pass
    return d

# ================= upload / convert =================
@app.route("/api/upload", methods=["POST"])
def api_upload():
    core.cleanup_jobs()
    files = [f for f in request.files.getlist("file") if f and f.filename]
    if not files:
        return jsonify(error="No file chosen."), 400
    bad = [f.filename for f in files if os.path.splitext(f.filename)[1].lower() not in core.ALLOWED]
    if bad:
        return jsonify(error=f"{bad[0]}: this file type can't be printed. Use PDF, photos, Word, PowerPoint or Excel."), 400
    who = request.form.get("who", "")
    jid = core.new_job(who if who in NAMES else "", "Website")
    saved = []
    for f in files:
        path = os.path.join(core.UPLOADS, uuid.uuid4().hex + os.path.splitext(f.filename)[1].lower())
        f.save(path)
        saved.append((path, f.filename))
    office = any(os.path.splitext(n)[1].lower() in core.OFFICE_EXT for _, n in saved)
    core.track_new(jid, ["upload"] + (["convert"] if office else []) + ["ready"])
    core.track_step(jid, "convert" if office else "ready", detail="Converting to PDF…" if office else "")

    def work():
        try:
            for i, (path, name) in enumerate(saved, 1):
                core.add_file(jid, path, name,
                              on_convert=lambda n: core.track_progress(jid, detail=f"Converting {n} to PDF…",
                                                                       frac=(i - 1) / len(saved)),
                              on_colors=lambda k, n, name=name: core.track_progress(
                                  jid, detail=f"{name}: checking colour pages {k}/{n}…"))
            j = jobs[jid]
            core.track_step(jid, "ready", detail=f"{core.job_total(j)} page(s) ready", **job_info(j, colors=True))
        except Exception as e:
            core.track_error(jid, str(e), retry=False)
    threading.Thread(target=work, daemon=True).start()
    return jsonify(jid=jid)

# ================= live progress =================
@app.route("/api/track/<jid>")
def api_track(jid):
    v = core.track_view(jid)
    return jsonify(v or {"missing": True})

@app.route("/api/events/<jid>")
def api_events(jid):
    def stream():
        last, t0 = -1, time.time()
        while time.time() - t0 < 300:            # browser reconnects after 5 min
            with core.track_cond:
                t = core.tracks.get(jid)
                if t is None:
                    yield "event: missing\ndata: {}\n\n"
                    return
                if t["ver"] == last:
                    core.track_cond.wait(timeout=2)
            v = core.track_view(jid)
            if v and (v["ver"] != last or v["slow"]):
                last = v["ver"]
                yield "data: " + json.dumps(v) + "\n\n"
            else:
                yield ": keepalive\n\n"
    return Response(stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

# ================= preview / print =================
@app.route("/api/preview/<jid>", methods=["POST"])
def api_preview(jid):
    j = jobs.get(jid)
    if not j or not j["files"]:
        return jsonify(error="The file is not ready yet."), 400
    err = apply_opts(j, request.get_json(silent=True) or {})
    if err:
        return jsonify(error=err), 400
    core.track_step(jid, "preview", detail="Making preview…")

    def work():
        try:
            imgs, labels, n, warn, flags = core.render_preview(j)
            p = core.passes(j)
            info = f"{n} printed side(s) per copy · uses {p['sheets']} sheet(s) of {j['opts']['paper']}"
            if n > len(imgs):
                info += f" (showing first {len(imgs)})"
            j["preview"] = {"info": info, "labels": labels, "warn": warn, "colors": flags,
                            "auto": j["opts"]["colormode"] == "auto",
                            "pages": ["data:image/jpeg;base64," + base64.b64encode(i).decode() for i in imgs]}
            core.track_step(jid, "ready", detail="Preview ready", preview=time.time(), **job_info(j, colors=True))
        except Exception as e:
            core.track_error(jid, f"Preview failed: {e}")
    threading.Thread(target=work, daemon=True).start()
    return jsonify(ok=True)

@app.route("/api/plan/<jid>", methods=["POST"])
def api_plan(jid):
    """Numbers for the 'Who pays?' window (applies the current settings, no rendering)."""
    j = jobs.get(jid)
    if not j or not j["files"]:
        return jsonify(error="The file is not ready yet."), 400
    err = apply_opts(j, request.get_json(silent=True) or {})
    if err:
        return jsonify(error=err), 400
    p = core.passes(j)
    return jsonify(ink=p["pages"], sheets=p["sheets"], copies=j["opts"]["copies"])

@app.route("/api/color/<jid>", methods=["POST"])
def api_color(jid):
    """Tap on a preview badge: this printed side is colour / B/W."""
    j = jobs.get(jid)
    d = request.get_json(silent=True) or {}
    if not j:
        return jsonify(error="The file has expired."), 400
    sides = core.plan(j)
    try:
        side = sides[int(d.get("i"))]
    except (TypeError, ValueError, IndexError):
        return jsonify(error="Unknown page."), 400
    j["overrides"][core.side_key(side)] = bool(d.get("color"))
    return api_preview(jid)

@app.route("/api/preview/<jid>")
def api_preview_get(jid):
    j = jobs.get(jid)
    return jsonify((j or {}).get("preview") or {"error": "No preview"})

def web_flip_turn(w):
    jid = w["jid"]
    if jid in core.tracks:
        core.track_step(jid, "flip", detail=f"🔔 Your turn! The printer is free and held for you for "
                                            f"{settings['hold_min']} min. Put your flipped stack in, then press Print back sides.",
                        can_back=True, waiting=False, held=True)

def web_released(h):
    jid = h.get("jid")
    if jid in core.tracks:
        core.track_step(jid, "flip", detail=f"⏱ Nobody flipped within {settings['hold_min']} min, so the printer moved on. "
                                            "Your back sides are saved – press Print back sides when the printer is free.",
                        held=False, can_back=not core.printer_busy_for(jid))

@app.route("/api/print/<jid>", methods=["POST"])
def api_print(jid):
    j = jobs.get(jid)
    if not j or not j["files"]:
        return jsonify(error="The file is not ready yet."), 400
    d = request.get_json(silent=True) or {}
    err = apply_opts(j, d)
    if err:
        return jsonify(error=err), 400
    if j["who"] not in NAMES:
        return jsonify(error="Choose who you are first."), 400
    pay = d.get("pay") or {}
    err = core.set_pay(j, pay.get("payers") or [j["who"]], pay.get("split", "even"), pay.get("counts"),
                       pay.get("outsider"))
    if err:
        return jsonify(error=err), 400
    o = j["opts"]
    two = core.two_sided(o)
    core.track_set_steps(jid, ["queue", "send", "print"] + (["flip", "send2", "print2"] if two else []) + ["done"])
    core.track_progress(jid, log_id=j["log_id"])
    t = core.enqueue(jid, "front" if two else None, j["who"], "Website", final=not two, on_release=web_released)
    p = core.passes(j)
    return jsonify(ok=True, sheets=p["sheets"], paper=o["paper"], ticket=t["id"], pays=core.pay_line(j))

@app.route("/api/repay/<group>", methods=["GET", "POST"])
def api_repay(group):
    """'Change who pays' for up to pay_change_min minutes after printing."""
    if request.method == "GET":
        info = core.pay_change_info(group)
        return jsonify(info or {"error": "Too late – the time to change it is over (it was sent to the sheet)."})
    d = request.get_json(silent=True) or {}
    ok, text = core.change_pay(group, d.get("payers"), d.get("split", "even"), d.get("counts"), d.get("outsider"))
    return (jsonify(ok=True, pays=text) if ok else (jsonify(error=text), 400))

@app.route("/api/back/<jid>", methods=["POST"])
def api_back(jid):
    j = jobs.get(jid)
    if not j:
        return jsonify(error="That job has expired. Please send the file again."), 400
    if core.printer_busy_for(jid):
        core.wait_for_turn(jid, j["who"], web_flip_turn)
        core.track_step(jid, "flip", detail="⏳ Someone else is printing. Don't load your stack yet – when the printer is free "
                                            "it will be held for you.", waiting=True, can_back=False, held=False)
        return jsonify(ok=True, waiting=True)
    core.enqueue(jid, "back", j["who"], "Website", final=True)
    return jsonify(ok=True)

@app.route("/api/release/<jid>", methods=["POST"])
def api_release(jid):
    core.release_hold(jid)
    if jid in core.tracks:
        core.track_step(jid, "flip", detail="⏭ Printer released – others can print. Your back sides are saved: press "
                                            "Print back sides when you're ready.", held=False, can_back=True)
    return jsonify(ok=True)

@app.route("/api/skip/<jid>", methods=["POST"])
def api_skip(jid):
    j = jobs.get(jid)
    if j:
        if jid in core.tracks:
            core.track_done(jid, f"Done – back sides skipped ({j['printed_pages']} page(s))")
        core.drop_job(jid)
    return jsonify(ok=True)

@app.route("/api/cancel/<jid>", methods=["POST"])
def api_cancel(jid):
    core.cancel_job(jid)
    return jsonify(ok=True)

@app.route("/api/retry/<jid>", methods=["POST"])
def api_retry(jid):
    t = core.retry_job(jid, "Website", on_release=web_released)
    if not t:
        return jsonify(error="Nothing to retry – please send the file again."), 400
    return jsonify(ok=True)

@app.route("/status")
def status():
    out = []
    with core.qcond:
        ids = [t["id"] for t in core.queue]
    for tid in ids:
        w = core.ticket_wait(tid)
        t = next((x for x in core.queue if x["id"] == tid), None)
        if not w or not t:
            continue
        out.append({"id": tid, "jid": t["jid"], "who": t["who"], "name": t["name"], "pages": t["pages"],
                    "status": t["status"], "pos": w[0], "starts": core.fmt_time(w[1]), "done": core.fmt_time(w[2])})
    rec = [{"jid": t["jid"], "who": t["who"], "name": t["name"], "status": t["status"],
            "error": t["error"], "ago": core.fmt_time(time.time() - t["finished"]) + " ago"}
           for t in reversed(core.recent[-5:])]
    total, _ = core.queue_wait()
    flip = [{"who": j["who"], "name": core.job_name(j)} for j in list(jobs.values())
            if j.get("front_done") and not j.get("back_done") and not j.get("logged")]
    return jsonify(queue=out, recent=rec, total=core.fmt_time(total), hold=core.hold_info(), flip_waiting=flip)

# ================= admin =================
@app.route("/admin")
def admin():
    ov = core.log_overview(20)
    return render_template_string(ADMIN, name=settings["server_name"], ov=ov, names=NAMES, paper=driver_paper_cached(),
                                  printer=core.printer_name() or "(default printer)", flip_test=settings["flip_test"],
                                  flip_fix=core.FLIP_FIX, flip_check=core.FLIP_CHECK, office=bool(core.find_office()))

@app.route("/admin/retry", methods=["POST"])
def admin_retry():
    core.log_retry_now()
    return jsonify(ok=True)

_paper_cache = {"v": None, "t": 0}
def driver_paper_cached():
    if time.time() - _paper_cache["t"] > 300:
        _paper_cache.update(v=core.driver_paper(), t=time.time())
    return _paper_cache["v"]

@app.route("/api/fliptest", methods=["POST"])
def api_fliptest():
    if not settings["flip_test"]:
        return jsonify(error="The flip test is turned off."), 400
    who = (request.get_json(silent=True) or {}).get("who", NAMES[0] if NAMES else "")
    jid = core.new_job(who if who in NAMES else (NAMES[0] if NAMES else ""), "Website")
    core.jobs[jid]["opts"].update(duplex=True)
    core.add_file(jid, core.make_flip_test(), "Flip test")
    core.jobs[jid].update(test=True, payers=list(NAMES))
    core.track_new(jid, ["queue", "send", "print", "flip", "send2", "print2", "done"])
    core.enqueue(jid, "front", core.jobs[jid]["who"], "Website", final=False, on_release=web_released)
    return jsonify(ok=True, jid=jid)

@app.route("/api/flipcfg", methods=["POST"])
def api_flipcfg():
    a = (request.get_json(silent=True) or {}).get("a")
    if a in core.FLIP_FIX:
        core.apply_flip_fix(a)
    return jsonify(ok=True)

# ================= page =================
@app.route("/")
def index():
    return render_template_string(PAGE, name=settings["server_name"], names=NAMES, papers=core.PAPERS,
                                  paper=settings["paper"], flip_test=settings["flip_test"])

from pages import PAGE, ADMIN      # HTML templates (pages.py)

# ================= start =================
def send_test_log():
    """Manual test: python app.py --test-log  (sends one row with note TEST)."""
    entry = {"date": core.today(), "type": "B/W", "printed_by": NAMES[0], "source": "Website", "note": "TEST",
             "job_id": "test-" + uuid.uuid4().hex, "split": [{"who": NAMES[0], "pages": 1, "sheets": 1}]}
    core.log_enqueue(entry)
    try:
        core._post_log(entry)
        print("TEST row sent ✅ – check the Log tab of your sheet (note = TEST). You can delete that row.")
        core.log_send_pending(force=True)
    except Exception as e:
        print("TEST row NOT sent ❌ –", str(e).replace(core.sheet_token() or "\0", "***"))
        print("It stays in the local queue and is retried automatically while the server runs.")

if __name__ == "__main__":
    if "--test-log" in sys.argv:
        send_test_log()
        sys.exit(0)
    PORT = int(settings["port"])
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(("0.0.0.0", PORT))
    except OSError:
        print(f"\n  Another copy of the server is already running (port {PORT} is busy).\n")
        sys.exit(3)
    finally:
        probe.close()
    left = core.clean_uploads()
    if left:
        print(f"\n  Cleaned {left} leftover file(s) from before the restart.")
    ips = {core.my_ip()}
    try:
        ips |= set(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    ips.discard("127.0.0.1")
    print(f"\n  {settings['server_name']} - open one of these links on a phone/laptop on the same network:")
    for ip in sorted(ips):
        print(f"  http://{ip}:{PORT}" + ("   <-- laptop hotspot" if ip.startswith("192.168.137.") else ""))
    print(f"  (on this PC: http://localhost:{PORT})\n")
    print("  Word/PowerPoint/Excel: " + ("ON (LibreOffice found)" if core.find_office() else "OFF - install LibreOffice") + "\n")
    ov = core.log_overview(1)
    print("  Sheet logging: " + ("ON" if ov["configured"] else "OFF - set sheet_url in settings.json and sheet_token.txt")
          + f" ({ov['pending']} waiting to send)\n")
    print("  Live page counts: " + ("ON (pywin32)" if core.win32print else "basic (pywin32 missing)") + "\n")
    p = core.driver_paper()
    if p and p.upper() != settings["paper"].upper():
        print(f"  WARNING: the printer driver paper size is {p}, not {settings['paper']}. Set it in Printing preferences.\n")
    import bot
    bot.start()
    from waitress import serve
    serve(app, host="0.0.0.0", port=PORT, threads=24)
