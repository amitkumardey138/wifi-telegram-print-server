from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor, white, black
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.graphics import renderPDF
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
import os
# ---------- EDIT FOR YOUR SETUP ----------
HOTSPOT_NAME = ""      # laptop hotspot Wi-Fi name, e.g. "DESKTOP-XXXX 1234" (empty = blank line to fill by hand)
HOTSPOT_PASS = ""      # its password
OUT_NAME = "Print_Guide.pdf"
BOT_USERNAME = "YourPrintBot"   # your bot's username, without @
ADMIN = "the admin"             # who approves new people
FLIP_TEST_LINE = True  # False once the flip test is done (FLIP_TEST = False in app.py)
# ------------------------------------------
import sys
if len(sys.argv) >= 3:          # or: python make_user_guide.py "<wifi name>" "<password>" [output.pdf]
    HOTSPOT_NAME, HOTSPOT_PASS = sys.argv[1], sys.argv[2]
    if len(sys.argv) >= 4: OUT_NAME = sys.argv[3]
if "--no-fliptest" in sys.argv:
    FLIP_TEST_LINE = False
HERE = os.path.dirname(os.path.abspath(__file__))
# fonts: DejaVu (Linux) or Segoe UI (Windows)
for reg, bold in [("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                  (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf")]:
    if os.path.exists(reg):
        pdfmetrics.registerFont(TTFont("D", reg)); pdfmetrics.registerFont(TTFont("DB", bold)); break
BLUE, PURPLE, INK, DIM, LIGHT, GREEN, AMBER = (HexColor(x) for x in
    ["#1a56db", "#7c3aed", "#1d2433", "#5b6475", "#eef2fb", "#0e9f6e", "#f59e0b"])
W, H = A4
M = 42
c = canvas.Canvas(os.path.join(HERE, OUT_NAME), pagesize=A4)
c.setTitle("Room Print - How to print from your phone"); c.setAuthor("Room Print")

def header(title, sub):
    c.setFillColor(BLUE); c.rect(0, H - 110, W, 110, fill=1, stroke=0)
    c.setFillColor(PURPLE); c.rect(W * 0.6, H - 110, W * 0.4, 110, fill=1, stroke=0)
    pic = os.path.join(HERE, "bot_profile_picture.png")
    if os.path.exists(pic):
        c.drawImage(ImageReader(pic), M, H - 95, 80, 80, mask="auto")
    c.setFillColor(white); c.setFont("DB", 26); c.drawString(M + 98, H - 52, title)
    c.setFont("D", 12.5); c.drawString(M + 98, H - 74, sub)

def section(y, num, title):
    c.setFillColor(BLUE); c.circle(M + 11, y + 5, 11, fill=1, stroke=0)
    c.setFillColor(white); c.setFont("DB", 12); c.drawCentredString(M + 11, y + 1, str(num))
    c.setFillColor(INK); c.setFont("DB", 15); c.drawString(M + 30, y, title)
    return y - 22

def lines(y, items, x=M + 30, size=11, gap=16.5, width=W - M * 2 - 30, font="D"):
    for it in items:
        bold = it.startswith("**")
        txt = it.strip("*")
        words, line = txt.split(), ""
        c.setFont("DB" if bold else font, size); c.setFillColor(INK)
        for wd in words:
            t = (line + " " + wd).strip()
            if pdfmetrics.stringWidth(t, "DB" if bold else font, size) > width:
                c.drawString(x, y, line); y -= gap; line = wd
            else:
                line = t
        c.drawString(x, y, line); y -= gap
    return y

def box(x, y, w, h, fill=LIGHT):
    c.setFillColor(fill); c.roundRect(x, y, w, h, 10, fill=1, stroke=0)

def qrcode(data, x, y, size):
    w = qr.QrCodeWidget(data); b = w.getBounds()
    d = Drawing(size, size, transform=[size / (b[2] - b[0]), 0, 0, size / (b[3] - b[1]), 0, 0]); d.add(w)
    renderPDF.draw(d, c, x, y)

# ---------------- PAGE 1 ----------------
header("Room Print", "Print from your phone to the room printer (Epson L130)")
y = H - 140
y = lines(y, ["Two ways to print: the Telegram bot works from anywhere; the web page works on the laptop's hotspot."], x=M, width=W-2*M) - 10
# two cards with QR codes
cw = (W - 2 * M - 14) / 2
for i, (t, sub, link, qrdata, col) in enumerate([
        ("A. Telegram bot (easiest)", "Works anywhere with internet", f"t.me/{BOT_USERNAME}", f"https://t.me/{BOT_USERNAME}", BLUE),
        ("B. Web page", "Join the laptop hotspot first", "http://192.168.137.1:5000", "http://192.168.137.1:5000", PURPLE)]):
    x = M + i * (cw + 14)
    box(x, y - 150, cw, 150)
    c.setFillColor(col); c.roundRect(x, y - 6, cw, 6, 3, fill=1, stroke=0)
    c.setFillColor(INK); c.setFont("DB", 13); c.drawString(x + 14, y - 28, t)
    c.setFillColor(DIM); c.setFont("D", 10); c.drawString(x + 14, y - 44, sub)
    qrcode(qrdata, x + 14, y - 140, 88)
    c.setFillColor(INK); c.setFont("DB", 10.5); c.drawString(x + 110, y - 80, "Scan or open:")
    c.setFont("D", 10); c.setFillColor(col); c.drawString(x + 110, y - 96, link)
y -= 170

y = section(y, 1, "Join the bot (one time only)")
y = lines(y, [f"Open t.me/{BOT_USERNAME} (or scan the QR code) and tap Start, then send  hi.",
              f"{ADMIN.capitalize()} gets your request automatically and taps Allow.",
              "The bot messages you \"You're in!\" and asks your name once — tap your name. Done."])
y -= 8
y = section(y, 2, "Print from WhatsApp (or any app) with the bot")
y = lines(y, [f"Long-press the file in WhatsApp  →  Share  →  Telegram  →  {BOT_USERNAME}. PDF, photos, Word, PowerPoint, Excel all work; several files = one job.",
              "Settings are buttons under the chat. Buttons with ⇄ switch with one tap (B/W ⇄ Colour, One-sided ⇄ Two-sided).",
              "Tap Preview, then PRINT. Then tap who pays: Just me / Everyone / Choose people.",
              "A live status message shows each step and the real page count (page 3 of 5). You get a message when it's done."])
y -= 8
y = section(y, 3, "Print from the web page")
if HOTSPOT_NAME:
    def wesc(v): return "".join("\\" + ch if ch in '\\;,:"' else ch for ch in v)
    qrcode(f"WIFI:S:{wesc(HOTSPOT_NAME)};T:WPA;P:{wesc(HOTSPOT_PASS)};;", W - M - 78, y - 66, 78)
    c.setFillColor(DIM); c.setFont("D", 7.5); c.drawCentredString(W - M - 39, y - 74, "scan to join Wi-Fi")
    wifi = [f"Join the laptop's Wi-Fi hotspot (or scan the QR):", f"**Wi-Fi: {HOTSPOT_NAME}    Password: {HOTSPOT_PASS}**"]
else:
    wifi = ["Connect to the laptop's Wi-Fi hotspot:  name ______________  password: ask " + ADMIN + "."]
y = lines(y, wifi + ["Open  http://192.168.137.1:5000  (bookmark it). Choose your name once, then files and settings.",
              "Press Preview, then Print, then choose who pays. You see each step live."],
          width=W - M * 2 - 30 - (95 if HOTSPOT_NAME else 0))
y -= 8
y = section(y, 4, "What the settings mean")
rows = [("Copies / Collate", "Collate = full sets (1,2,3 · 1,2,3). Only shown for 2+ copies."),
        ("Colour", "Auto: only pages with colour use colour ink. All B/W is cheapest."),
        ("Pages", "All, or type pages like 1-3,5. Odd / even only is also possible."),
        ("Who pays", "Asked after Print. Several copies: equally, one each, or set amounts."),
        ("Sides", "One side, or Two-sided: you flip the stack once (see page 2)."),
        ("Layout", "1, 2, 4, 6 or 9 pages per sheet, or Booklet (fold & staple)."),
        ("Fit to page", "Keep it ON so nothing is cut at the edges (dashed line in Preview).")]
for k, v in rows:
    c.setFont("DB", 10.5); c.setFillColor(INK); c.drawString(M + 30, y, k)
    c.setFont("D", 10.5); c.setFillColor(DIM); c.drawString(M + 140, y, v); y -= 13.5
c.setFillColor(DIM); c.setFont("D", 9); c.drawCentredString(W / 2, 16, "Room Print · page 1 of 2")
c.showPage()

# ---------------- PAGE 2 ----------------
header("Two-sided & booklets", "Our printer prints one side — you flip the stack once")
y = H - 140
y = section(y, 5, "Two-sided printing: how to flip")
y = lines(y, ["The printer first prints all the FRONT sides. The bot / page tells you how many sheets."])
# drawing of 4 steps
sx = M + 10; sy = y - 120; bw = (W - 2 * M - 30) / 4
steps = [("1", "Wait until all front sides are out."),
         ("2", "Pick up the whole stack. Don't change the order."),
         ("3", "Turn it over like a book page (left ↔ right). Not upside down!"),
         ("4", "Put it back like blank paper, top edge in first. Tap 'Print back sides'.")]
for i, (n, t) in enumerate(steps):
    x = sx + i * bw
    box(x, sy, bw - 8, 125)
    px, py = x + (bw - 8) / 2 - 22, sy + 52
    if i == 0:
        c.setFillColor(white); c.setStrokeColor(DIM); c.rect(px, py, 44, 58, fill=1)
        c.setFillColor(INK); c.setFont("DB", 20); c.drawCentredString(px + 22, py + 20, "1")
        c.setFont("D", 7); c.drawCentredString(px + 22, py + 48, "TOP")
    elif i == 1:
        for k in range(3):
            c.setFillColor(white); c.setStrokeColor(DIM); c.rect(px + 6 - k * 3, py - 4 + k * 3, 44, 58, fill=1)
        c.setFillColor(INK); c.setFont("DB", 11); c.drawCentredString(px + 22, py + 25, "1·3·5")
    elif i == 2:
        c.setFillColor(white); c.setStrokeColor(DIM); c.rect(px, py, 44, 58, fill=1)
        c.setStrokeColor(AMBER); c.setLineWidth(2.5)
        c.arc(px - 4, py + 34, px + 48, py + 70, 20, 140)
        c.line(px + 42, py + 64, px + 48, py + 57); c.line(px + 42, py + 64, px + 37, py + 57)
        c.setLineWidth(1); c.setFillColor(DIM); c.setFont("D", 8); c.drawCentredString(px + 22, py + 25, "blank side")
    else:
        c.setFillColor(HexColor("#d6dce8")); c.rect(px - 6, py + 30, 56, 30, fill=1, stroke=0)
        c.setFillColor(white); c.setStrokeColor(DIM); c.rect(px + 4, py + 14, 36, 46, fill=1)
        c.setStrokeColor(GREEN); c.setLineWidth(2.5); c.line(px + 22, py + 11, px + 22, py - 1)
        c.line(px + 22, py - 1, px + 17, py + 5); c.line(px + 22, py - 1, px + 27, py + 5); c.setLineWidth(1)
    c.setFillColor(BLUE); c.circle(x + 14, sy + 112, 9, fill=1, stroke=0)
    c.setFillColor(white); c.setFont("DB", 10); c.drawCentredString(x + 14, sy + 108.5, n)
    lines(sy + 34, [t], x=x + 8, size=8.6, gap=10.5, width=bw - 24)
y = sy - 22
y = lines(y, ["While you flip, the printer waits for you (others are paused for up to 10 min).",
              "Not ready? Tap  Let others print first  and flip later — you'll get a message when it's your turn.",
              "Odd number of pages? Some sheets get a blank back — just leave them in the stack."] +
          (["**First time only: send /fliptest to the bot.**", "It prints 2 test sheets so the server learns how our printer flips. After that, always flip the same simple way."]
           if FLIP_TEST_LINE else ["Always flip the same simple way — the server takes care of the rest."]))
y -= 10
y = section(y, 6, "Booklets (like Adobe 'Booklet')")
# booklet picture
bx, by = M + 30, y - 92
for k, (l, r) in enumerate([("8", "1"), ("2", "7")]):
    xx = bx + k * 150
    c.setFillColor(white); c.setStrokeColor(DIM); c.rect(xx, by, 120, 80, fill=1)
    c.setDash(3, 3); c.line(xx + 60, by, xx + 60, by + 80); c.setDash()
    c.setFillColor(INK); c.setFont("DB", 22); c.drawCentredString(xx + 30, by + 30, l); c.drawCentredString(xx + 90, by + 30, r)
    c.setFillColor(DIM); c.setFont("D", 8.5); c.drawCentredString(xx + 60, by - 12, "sheet 1 front" if k == 0 else "sheet 1 back")
lines(by + 62, ["Choose Layout → Booklet.", "4 pages on each sheet,", "2 on each side.",
                "Prints fronts → you flip", "→ prints backs.", "Fold in half (page 1",
                "outside), staple on the fold."], x=bx + 315, size=9.5, gap=12, width=180)
y = by - 34
y = section(y, 7, "Good to know")
y = lines(y, ["Word, PowerPoint and Excel are converted automatically — check with Preview. Excel: choose 'fit each sheet on one page' for wide tables.",
              "Load enough A4 paper — the bot / page tells you the exact number of sheets.",
              "Please use black & white for normal documents — colour ink is expensive.",
              "Several people can send at the same time: jobs wait in a queue and you get told when yours starts.",
              "Every print goes to our print log (Google Sheet): colour and B/W pages separately, split between the payers.",
              "Chose the wrong payer? Tap 'Change who pays' on the Done message (works for 5 minutes).",
              f"Something wrong? Check /status, then ask {ADMIN}."])
c.setFillColor(DIM); c.setFont("D", 9); c.drawCentredString(W / 2, 26, "Room Print · page 2 of 2")
c.save()
print("ok")
