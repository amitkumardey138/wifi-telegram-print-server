# Wi-Fi + Telegram Print Server for a Shared USB Printer

Five of us share one **USB-only printer** (Epson L130) in our university room. Instead of everyone carrying a laptop to it, this project turns an old Windows laptop into a **print server**: anyone can print from their phone or laptop through a **web page** or a **Telegram bot**, and every job is logged so ink costs are split fairly by pages printed.

## Features
- **Web page** (Flask + Waitress) on the laptop's Wi-Fi hotspot: upload files, preview, and print.
- **Telegram bot:** forward a PDF from WhatsApp/Telegram to the bot and print it in a few taps, from anywhere with internet. New users are approved by the admin.
- **Print options:** copies, page ranges, odd/even pages and guided **manual two-sided printing** (the flip direction is learned with a 2-sheet test), pages per sheet, booklet, colour or B/W.
- **Many file types:** PDF, images, Word, PowerPoint and Excel.
- **Who pays:** split a job between people (evenly, per copy, or custom).
- **Google Sheets log** (optional): each job is sent to a sheet through a Google Apps Script web app, so everyone can see pages and ink cost per person.
- **Runs unattended:** restarts after crashes and starts with Windows; keeps the hotspot on.

## How it works
`core.py` (job queue, printing through SumatraPDF, logging) · `app.py` (web server) · `pages.py` (HTML) · `bot.py` (Telegram bot, using the Bot API directly).

## Set it up
Full steps, settings and troubleshooting are in **[SETUP_GUIDE.md](SETUP_GUIDE.md)**. Want an AI assistant to walk you through it? Paste **[AI_SETUP_PROMPT.md](AI_SETUP_PROMPT.md)** into one.

Quick version (Windows):
1. Install Python 3 and put **SumatraPDF portable (64-bit)** in this folder.
2. Double-click `start.bat`. It installs the libraries and creates `settings.json`. Put your names, printer and paper size there.
3. Optional: create a bot with @BotFather and put **only** its token in `bot_token.txt`.
4. Optional: set up the Google Sheet log (SETUP_GUIDE, section 8b).
5. Make a 2-page guide for your users: `python make_user_guide.py "<hotspot name>" "<hotspot password>"`.

> 🔒 Never share or commit `bot_token.txt`, `sheet_token.txt` or `settings.json`. They are in `.gitignore`.

## Tools
Python · Flask · Waitress · pypdf / pypdfium2 · Pillow · pywin32 · Telegram Bot API · Google Apps Script · SumatraPDF

## Author
Amit Kumar Dey, EEE, CUET · [LinkedIn](https://www.linkedin.com/in/amitkumardey138)
