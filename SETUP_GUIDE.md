# Wi-Fi + Telegram Print Server — Setup Guide

Turn any old Windows laptop + a USB printer into a shared printer that phones and
laptops can use over Wi-Fi (web page) or from anywhere through a Telegram bot.

**Version:** 2026-11-24 (v3) · built for an Epson L130 (USB, one-sided), works with any Windows printer.

---

## 1. What it does

| Feature | Web page | Telegram bot |
|---|---|---|
| Print PDFs and photos | ✅ | ✅ (share from WhatsApp → Telegram → bot) |
| Print Word, PowerPoint, Excel (converted with LibreOffice) | ✅ | ✅ |
| Excel: fit each sheet on one page | ✅ | ✅ |
| Several files in one job | ✅ pick many | ✅ send many, they join one job |
| Copies + collate | ✅ | ✅ |
| Colour: Auto per page (colour pages in colour, B/W pages black ink only), All B/W, All colour | ✅ | ✅ |
| Choose pages (1-3,5) | ✅ | ✅ |
| Odd / even pages only | ✅ | ✅ |
| Two-sided on a one-sided printer (you flip once) | ✅ | ✅ |
| Booklet (fold & staple, Adobe-style) | ✅ | ✅ |
| Pages per sheet (1, 2, 4, 6, 9) | ✅ | ✅ |
| Paper size (forced A4 by default), fit to page, orientation (auto-detected) | ✅ | ✅ |
| One-tap switches for two-choice settings | ✅ sliders | ✅ "B/W ⇄" buttons |
| Who is printing (5 names, asked once) | ✅ once per device | ✅ once per Telegram user |
| "Who pays?" on every print: Just me / Everyone / Choose people / Outsider; split equally, one copy each, or copies per person | ✅ pop-up | ✅ buttons |
| "Change who pays" for 5 min after printing | ✅ | ✅ |
| Log every real print to a Google Sheet (with offline queue) | ✅ | ✅ |
| Live progress: upload %, converting, sending, page X of Y, done | ✅ | ✅ one edited status message |
| Cancel / Retry | ✅ | ✅ buttons on the status message |
| Admin page: last 20 log rows, pending count, Retry now | ✅ `/admin` | — |
| Keeps see-through parts of logos (PDF transparency group) when re-laying pages | ✅ | ✅ |
| Print preview | ✅ | ✅ (photos in the chat) |
| Live queue: who is printing, time left | ✅ | `/status` |
| Tells you how many sheets to load | ✅ | ✅ |
| Learns the printer speed for time estimates | ✅ | ✅ |
| Flip test to learn how the printer flips | ✅ | `/fliptest` |
| Only allowed people can print | — (same Wi-Fi only) | ✅ allow-list, admin approves with one tap |

### How it works (short)

```
Phone/laptop ──Wi-Fi──► web page (app.py + pages.py) ─┐
Phone anywhere ─► Telegram ─► bot (bot.py) ───────────┼─► core.py: queue ─► layout engine ─► SumatraPDF ─► USB printer
                                                       │                 └─ Windows spooler (page X of Y)
                                                       └─ core.py: print log ─► SQLite + CSV ─► Google Sheet
```

1. Every file becomes a PDF (photos are converted; Word/PowerPoint/Excel are converted
   by LibreOffice running hidden in the background).
2. The **layout engine** (pypdf) builds the exact pages that go to paper: page
   selection → pages-per-sheet or booklet order → resized and centred on the paper.
   Two-sided jobs are split into a *front* pass and a *back* pass.
3. **SumatraPDF** prints that PDF silently at 100% (no driver scaling surprises).
4. A single **queue** prints one job at a time and waits until Windows has finished
   before starting the next, so estimates and "who is printing" are correct.
5. While printing, the server reads the **Windows print queue** (pywin32) every second and
   shows the real *page X of Y*. Progress bars only move on real events — no fake animation.
6. When a job really finished (SumatraPDF exit 0, nothing cancelled), one row goes to the
   **print log**: saved locally first, then sent to the Google Sheet in the background.

### Code files

| File | What it does |
|---|---|
| `core.py` | Settings, layout engine, queue, spooler watching, progress tracking, print log, test pages |
| `app.py` | Web server (Flask/waitress), API, admin page; `python app.py --test-log` |
| `pages.py` | HTML + JavaScript of the web page and admin page |
| `bot.py` | Telegram bot |

---

## 2. What you need

- A Windows 10/11 PC that can stay on (an old laptop is perfect).
- A printer installed in Windows and set as the **default printer**.
- Internet once for setup (to install Python libraries).
- Optional: Telegram, for the bot.

---

## 3. Setup steps (about 20 minutes)

### Step 1 — Folder
Make a folder, e.g. `Desktop\printserver`, and put these kit files in it:
`core.py`, `app.py`, `pages.py`, `bot.py`, `start.bat`, `requirements.txt`, `allowed_users.txt`.
The first start creates `settings.json` — edit it for your names, printer and paper (see section 4).

### Step 2 — Python
Install Python 3 from python.org. On the first screen **tick "Add Python to PATH"**.

### Step 3 — SumatraPDF
Download **SumatraPDF portable 64-bit** from sumatrapdfreader.org and put the `.exe` in
the folder (any name starting with `Sumatra` works).

### Step 3b — LibreOffice (for Word / PowerPoint / Excel)
Install LibreOffice (free) from libreoffice.org → Download → Windows x86-64, default options.
The server finds it automatically (`C:\Program Files\LibreOffice`) — no restart needed.
The server window shows `Word/PowerPoint/Excel: ON` when it is found.
Without it, only PDFs and photos can be printed.

### Step 4 — Printer
1. Settings → Printers & scanners → your printer → **Set as default**.
2. Printing preferences → **Paper size = A4** (or your paper). Wrong paper size here
   makes prints smaller or shifted. The server window and the admin page warn you
   (`WARNING: the printer driver paper size is Letter, not A4`) until it matches.

### Step 5 — First start
Double-click `start.bat`. The first time it creates a `venv` and installs the libraries
(needs internet). It then shows the links, e.g. `http://192.168.0.108:5000`.
Open `http://localhost:5000` on the PC to check the page works.

### Step 6 — Let other devices in (firewall)
Open **PowerShell as Administrator** and run:

```powershell
Get-NetConnectionProfile | Set-NetConnectionProfile -NetworkCategory Private
New-NetFirewallRule -DisplayName "Print Server 5000" -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow -Profile Any
```

### Step 7 — If phones still can't open the page
Many routers block devices from talking to each other ("AP / client isolation").
Either turn that off in the router, **or** use the PC's own hotspot:
Settings → Network & Internet → **Mobile hotspot → On**. Phones join that hotspot and
open `http://192.168.137.1:5000` (the server window marks this link "laptop hotspot").

### Step 8 — Telegram bot (optional, recommended)
1. In Telegram open **@BotFather** → `/newbot` → choose a name and a username ending in `bot`.
2. Copy the token. Create `bot_token.txt` in the folder and paste **only** the token.
   Never share it or paste it in chats; if it leaks, use `/revoke` in BotFather.
3. Restart `start.bat` → it should say `Telegram bot: ON`.
4. **You become the admin:** send `hi` to the bot (while the list is empty it replies with
   your Telegram ID) and put it as the **first** line of `allowed_users.txt`
   (or any line with `# admin`). Restart once.
5. **New people:** they send `hi` to the bot. You get a message with their name and
   **✅ Always / ⏱ 1 hour / 📅 1 day / ❌ Deny** buttons. Allowing adds them to
   `allowed_users.txt` and tells them they're in. Time-limited access ends by itself
   (they are told). `/users` (admin only) lists everyone and the time left, with buttons:
   👑 Make admin / ⬇ Remove admin, ♾ Permanent, 🗑 Remove.
6. **More admins:** tap 👑 Make admin in `/users` (or add `(admin)` to a line).
   Requests go to all admins; the first tap wins. The first ID in the file is the
   owner and always stays admin.
7. Profile picture: BotFather → `/setuserpic` → choose the bot → send `bot_profile_picture.png`.
   (Description and command menu are set automatically.)

### Step 8b — Print log in a Google Sheet (optional)
1. Make a Google Apps Script **web app** (Deploy → Web app, access "Anyone") that accepts a
   POST with JSON and answers `{"ok": true}` (or `{"ok": true, "duplicate": true}` for a
   `job_id` it already has). The server sends:
   ```json
   {"token": "...", "date": "2026-11-24", "type": "B/W", "printed_by": "Person1",
    "source": "Website", "note": "", "job_id": "uuid",
    "split": [{"who": "Person1", "pages": 3, "sheets": 2}]}
   ```
   `type` is `B/W` or `Color`; `source` is `Website` or `Telegram bot`; `note` is empty,
   `outsider`, `TEST PAGE` (flip test) or `TEST`. A job with colour and B/W pages sends
   **two rows** (job_id ending `-C` and `-BW`).
2. Put the web app URL in `settings.json` → `"sheet_url"`.
3. Put the secret token in a file **`sheet_token.txt`** (only the token) — or in the
   environment variable `SHEET_TOKEN`. It is never shown on any page or in logs.
4. Restart. The window says `Sheet logging: ON`.
5. Test once, by hand: in the folder run `venv\Scripts\python.exe app.py --test-log`
   → one row with note `TEST` appears in the sheet (delete it afterwards).

How it is counted: **pages** = printed sides with ink (copies included, blank padding
not counted); **sheets** = paper used (two-sided = sides ÷ 2 rounded up, per copy).
**Colour or B/W is decided per page** by what is on it (see 5d), so 2 colour + 3 B/W pages
log as Color 2 and B/W 3; a sheet counts as colour if either side has colour.
**Who pays** is asked on every print (see 5e) and the split is written with 2 decimals.
Rows wait `pay_change_min` minutes (5) before they are sent, so "Change who pays" can
still fix them. Only jobs that really printed are logged; cancelled
or failed parts are not. Every row is saved first in `print_log.db` (and `print_log.csv`
as a backup), then sent in the background with retries (at start, after each job, every
30 s, slower after repeated errors). The same `job_id` is reused on retries, so no
double rows. Printing never waits for the sheet. **Admin page** (`/admin`): last 20 rows,
how many are waiting, and a **Retry now** button.

### Step 9 — Two-sided setup (once)
Send `/fliptest` to the bot (or press **Two-sided flip test** on the admin page).
(Thin missing lines in prints = clogged print head: use the printer's own nozzle check and
head cleaning from its buttons, see the printer manual.)
It prints 2 sheets, you flip as instructed, it prints the backs, then you tap what
happened (correct / upside-down / wrong order). The answer is saved in `config.json`.
When it is correct, set `"flip_test": false` in `settings.json` to hide the test from users
(and make the user guide with `--no-fliptest`).

### Step 9b — Guide for the people who print
`pip install reportlab`, then run
`python make_user_guide.py "<hotspot name>" "<hotspot password>"`.
It makes a 2-page PDF with QR codes (bot, web page, and scan-to-join Wi-Fi).
Edit the names and links inside the script for your own printer and bot.

### Step 10 — Start automatically (power cuts, restarts)
1. **Auto-start:** Win+R → `shell:startup` → copy `autostart_launcher.bat` into that folder.
   After login it waits 15 s for Wi-Fi, then starts the server minimized.
   (Edit the path inside if your folder isn't `Desktop\printserver`.)
2. **Hotspot:** `hotspot.ps1` (started by `start.bat`) turns the Mobile hotspot on and
   checks every minute, because Windows switches it off after restarts or when idle.
   See `hotspot.log`. Delete `hotspot.ps1` if you don't use the hotspot.
3. **Auto sign-in** (if Windows has a password): Win+R → `netplwiz` → untick
   "Users must enter a user name and password" (if shown).
4. **Turn on with power:** in the BIOS look for "Power on AC / AC recovery / Restore on AC
   power loss" so the PC starts when electricity returns (useful with a dead battery).
5. Power settings → never sleep when plugged in. Router: reserve a fixed IP for the PC.

What survives a restart: users/admins/time limits, bot token, flip and speed settings.
What is lost: the print queue, waiting two-sided jobs, unanswered access requests —
the admin gets a "server started" message so people can resend. Leftover files are
cleaned automatically. If the server crashes, `start.bat` restarts it after 5 s.

---

## 4. Files in the folder

| File | What it is | Share it? |
|---|---|---|
| `core.py`, `app.py`, `pages.py`, `bot.py` | The server (see "Code files" above) | yes |
| `settings.json` | Your settings (names, printer, paper, sheet URL…) | yes, without private data |
| `sheet_token.txt` | Google Sheet token | **never** |
| `print_log.db`, `print_log.csv` | Local print log + send queue | no |
| `start.bat` | Starts everything, installs/updates libraries, restarts after a crash | yes |
| `hotspot.ps1` | Keeps the Mobile hotspot on (optional) | yes |
| `autostart_launcher.bat` | Copy into `shell:startup` for auto-start | yes |
| `hotspot.log` | What the hotspot keeper did | no |
| `requirements.txt` | flask, waitress, pypdf, pypdfium2, pillow, pywin32 | yes |
| `allowed_users.txt` | Telegram IDs allowed to print | no (private) |
| `bot_token.txt` | Bot password | **never** |
| `config.json` | Learned flip settings (made by the flip test) | no |
| `speed.json` | Learned printer speed | no |
| `uploads\` | Temporary files (auto-deleted) | no |

Settings in `settings.json` (restart after editing):

| Key | Meaning |
|---|---|
| `server_name` | Name on the page and in the bot |
| `printer_name` | Empty = Windows default printer, or e.g. `EPSON L130 Series` |
| `port`, `max_mb` | Web port (5000), largest upload |
| `paper` | Paper the job is printed on (default `A4`) |
| `names` | The people who can be chosen (who prints / who pays) |
| `telegram_names` | Telegram ID → name (filled automatically when people choose) |
| `sheet_url` | Google Apps Script web app URL (token goes in `sheet_token.txt`) |
| `pad_blank_backs` | `true`: odd page counts get a blank back sheet (simplest). `false`: no blank pages; you take some sheets out before the back pass (the server lists which) |
| `margin_mm` | Printer's unprintable border (3 mm) for Fit to page |
| `hold_min` | Minutes the printer waits for someone flipping |
| `flip_test` | Show the flip test |
| `start_sec` | Printer warm-up time for estimates |
| `pay_change_min` | Minutes "Change who pays" works (log rows wait this long) |

---

## 5. How two-sided and booklet work (for a one-sided printer)

- The server prints all **front sides** first and tells you how many sheets.
- You pick up the stack **without changing the order**, turn it over **like a book page
  (left ↔ right)**, and put it back the same way as blank paper (top edge in first).
- You press **Print back sides**. If the flip test said your printer needs it, the server
  reverses the order or turns the back pages for you — your hands always do the same thing.
- **Odd number of sides with copies** (e.g. 3 pages × 3 copies two-sided): by default every
  copy gets a blank back page, so each copy stays one clean set and you never sort sheets
  (6 sheets, 9 printed sides). With `"pad_blank_backs": false` no blank page is sent; the
  server instead tells you which sheets to take out of the flipped stack before the back
  pass (e.g. "sheet 2, 4, 6, counted from the top"), and puts them back after.
- **Booklet:** pages are reordered like Adobe "Booklet" (for 8 pages: 8|1, 2|7, 6|3, 4|5),
  two half-size pages per side. The back pass is turned 180° automatically so a normal
  left↔right flip works. Fold the stack in half (page 1 outside) and staple on the fold.
- Several files in a two-sided job: each file starts on a new sheet.
- **Printer hold:** after the front sides, the printer is reserved for that person for
  `HOLD_MIN` minutes (default 10). Other jobs wait (the queue shows ⏸ Paused) and the
  back sides jump to the front. If nobody flips in time, the printer moves on; the back
  sides stay saved.
- **Let others print first:** the flipping person can tap ⏭ to release the printer and
  flip later. When they ask for the back sides while someone else prints, they're told
  not to load paper yet, and the printer is reserved for them as soon as it's free.

---

## 5b. Quality

- **Paper size** is forced to `paper` (A4) for every job; documents in Letter etc. are
  centred on A4.
- **Fit to page** (default ON) shrinks the page into the printable area (A4 minus
  `margin_mm`), so nothing is cut. The preview draws this area as a dashed line. With Fit
  off, the preview warns *"Top may be cut – turn on Fit to page"* if content is in the margin.
- **Orientation** is detected from the first page (landscape photos/slides → landscape);
  you can switch it.

## 5d. Colour per page

- **Auto** (default): before printing, the server looks at every printed side. A side is
  *colour* if more than 0.3 % of it is clearly coloured (light tints, yellowish scans and
  thin coloured links are ignored). The preview shows a 🎨/⚫ badge on each page — tap it
  (web) or use 🎨 Colour → ✏️ Fix colour pages (bot) if a page was judged wrong.
- Printing: colour pages are sent in colour, B/W stretches of 5 or more pages are sent
  with black ink only (each switch costs printer warm-up time, so short B/W stretches between
  colour pages print in colour mode; they are still logged as B/W).
- **All B/W**: everything black ink only, logged as B/W. **All colour**: everything in
  colour, logged as Color.
- A dark colour logo printed in **B/W** comes out dark grey/black — that is the
  printer turning colours into grey, not a fault. Print the page in colour (Auto does it).

## 5e. Who pays

After tapping Print: **👤 Just me** (prints at once), **👥 Everyone**, **☑ Choose people**,
**🙋 For an outsider** (you pay, note "outsider"). With 2+ people **and** 2+ copies it also
asks: **➗ Equally**, **📄 One copy each** (when copies = people), or **✏️ Different amounts**
(copies per person must add up). A check line ("Person1 8 pages · Person2 4") is shown before
printing. The Done message has **💰 Change who pays** for 5 minutes (`pay_change_min`).

## 6. Troubleshooting

| Problem | Fix |
|---|---|
| Phone: "site can't be reached" | Step 6 firewall, then Step 7 (router isolation → use hotspot) |
| Works on PC only with `localhost` | Firewall rule / network is Public → Step 6 |
| Print smaller or shifted | Printer paper size must be A4 (Step 4); use "Actual size" |
| Back sides upside-down / wrong sheets | Run the flip test again |
| Bot doesn't answer | PC needs internet; check `bot_token.txt`; window must say `Telegram bot: ON` |
| New person gets no answer | Admin must be the first ID in `allowed_users.txt`; admin taps Allow |
| "libraries missing" warning | Run `start.bat` once with internet |
| Word/PowerPoint/Excel refused | Install LibreOffice (Step 3b); window must show `Word/PowerPoint/Excel: ON` |
| Admin page: entries stay "waiting" | Check `sheet_url` and `sheet_token.txt`; the last error is shown; press Retry now |
| Colour logo prints black | It was printed in B/W (colours become dark grey). Use Auto or All colour |
| A page got the wrong 🎨/⚫ badge | Tap the badge in the preview (web) or 🎨 Colour → ✏️ Fix colour pages (bot) |
| Page count shows "not available" | `pywin32` missing — run `start.bat` with internet |
| Office file looks slightly different | Check with Preview; complex files may differ a little from Microsoft Office — save as PDF in that case |

---

## 7. Changelog (update this when features change)

- **2026-11-21** — First full version: web page + Telegram bot, queue with live status and
  time estimates, multi-file jobs, copies/collate, colour, page selection, odd/even,
  manual two-sided with flip test, booklet, pages per sheet, paper/fit/orientation,
  print preview, sheet counts, page normalisation (Letter→A4 centred), redesigned web page,
  bot profile picture.
- **2026-11-21** — User guide: hotspot name, password and scan-to-join Wi-Fi QR code.
- **2026-11-21** — `FLIP_TEST` switch: hide the flip test after setup is done.
- **2026-11-21** — Admin approval: new people ask in the bot, admin taps Allow/Deny; `/users` to remove.
- **2026-11-21** — Time-limited access (1 hour / 1 day) with automatic expiry; removed people are told.
- **2026-11-21** — Auto-start launcher, hotspot keeper, crash auto-restart, startup cleanup, admin start message, duplicate-start check.
- **2026-11-21** — Word, PowerPoint, Excel (and .txt/.rtf/.odt/.csv) via LibreOffice; Excel fit-sheet option.
- **2026-11-21** — "Let others print first" (release the hold, flip later, reserved turn when free).
- **2026-11-21** — Printer hold during two-sided flipping; back sides get priority; 10-min timeout.
- **2026-11-21** — Multiple admins (owner + admins), make/remove admin and make-permanent buttons in `/users`.
- **2026-11-24 (v3)** — Code split into `core.py`, `app.py`, `pages.py`, `bot.py`; settings in `settings.json`.
- **2026-11-24** — Google Sheet print log: local SQLite + CSV queue, background sending with retries, same job_id, admin page, `--test-log`.
- **2026-11-24** — Who prints (5 names, asked once), who pays (multi-select / Everyone), Outsider.
- **2026-11-24** — One-tap switches (web sliders, bot "⇄" buttons) for all two-choice settings.
- **2026-11-24** — Fit to page default ON with printable area in preview + cut warning; forced A4; orientation auto-detect.
- **2026-11-24** — Odd pages × copies two-sided: blank-back padding (default) or "remove these sheets" mode.
- **2026-11-24** — Real live progress: upload % with speed, converting, sending, page X of Y from the Windows spooler, Cancel, Retry, "still working"; bot edits one status message.
- **2026-11-24** — "Who pays?" asked on every print (Just me / Everyone / Choose people / Outsider; equally, one copy each, different amounts), check line, "Change who pays" for 15 min.
- **2026-11-24** — Colour per page (Auto / All B/W / All colour), 🎨/⚫ badges in preview, separate Color and B/W log rows, B/W pages printed with black ink only.
- **2026-11-24** — Keep PDF transparency groups (see-through logos) when re-laying pages.
- **2026-11-24** — Removed the test page option (website and bot).
- **2026-11-24** — Faster: page colours are found once per file (setting buttons react instantly); bot previews run in the background; bot fixes colours with page buttons like the web badges; page progress follows the new Windows print job; web page is never cached; 'Change who pays' window 5 min.
