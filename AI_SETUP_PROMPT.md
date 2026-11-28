# Prompt for an AI assistant to set up this print server

Copy everything in the box below into an AI assistant that can control your computer
(for example Claude with access to your computer). Attach or point it to this kit folder.
Fill in the parts in [brackets] first.

---

```
You are helping me set up a Wi-Fi + Telegram print server on a Windows PC, using the
files in this kit folder: core.py, app.py, pages.py, bot.py, start.bat, requirements.txt,
allowed_users.txt, SETUP_GUIDE.md, bot_profile_picture.png. Read SETUP_GUIDE.md first and follow it.

My setup:
- PC: [Windows 10/11 laptop], folder to use: [C:\Users\<me>\Desktop\printserver]
- Printer: [model, e.g. Epson L130], connected by [USB], paper: [A4]
- Printer is one-sided: [yes/no]
- Network: [home router Wi-Fi / phone hotspot / laptop hotspot]
- Telegram bot wanted: [yes/no]. Bot name: [e.g. Room Print]
- Name shown on the page: [e.g. Room Print]
- People who print/pay: [e.g. Alex, Sam, Riya]
- Google Sheet log wanted: [yes/no] (I have an Apps Script web app URL: [yes/no])

Do this, in order, and tell me after each step what you did and what I must do:
1. Copy the kit files into the folder. Check Python 3 is installed (if not, tell me to
   install it from python.org with "Add Python to PATH" ticked).
2. Tell me to download SumatraPDF portable 64-bit into the folder (or do it if you can).
   Also tell me to install LibreOffice (free) so Word/PowerPoint/Excel can be printed.
3. Check my printer is the Windows default printer and its paper size is [A4].
   If not, tell me exactly where to change it.
4. After the first start, edit settings.json: server_name, names, paper, and
   printer_name only if the printer is not the default. If I want the sheet log, put
   the web app URL in sheet_url. I will put the token into sheet_token.txt myself —
   never ask me to paste it in the chat. Then I run the manual test:
   venv\Scripts\python.exe app.py --test-log
5. Run start.bat, wait for it to install libraries, and read the links it prints.
   Open http://localhost:5000 to confirm the page works.
6. Give me the two PowerShell (Administrator) commands from the guide to make the
   network Private and open port 5000. Do not change firewall or security settings
   yourself; I will run them.
7. Test the link from my phone. If it fails with "unreachable", explain router client
   isolation and tell me how to use the PC's Mobile hotspot instead
   (link http://192.168.137.1:5000).
8. If I want the bot: guide me through @BotFather /newbot. I will paste the token into
   bot_token.txt myself — never ask me to paste the token in the chat. Restart start.bat
   and check it says "Telegram bot: ON". Then put my Telegram ID (the bot tells me it)
   as the FIRST line of allowed_users.txt so I am the admin who approves new people. Tell me to set the profile picture with /setuserpic.
9. Run the flip test (/fliptest in the bot, or the button on the /admin page)
   and help me answer it. Then set "flip_test": false in settings.json.
   Then test 3 pages × 3 copies two-sided, and a file with colour and B/W pages (check the
   🎨/⚫ badges in the preview and the Color/B/W rows in the sheet).
10. Help me copy autostart_launcher.bat into shell:startup, set up Windows auto sign-in,
    check the BIOS 'power on AC' option, and stop the PC from sleeping. If I use the
    laptop hotspot, keep hotspot.ps1 (it keeps the hotspot on); otherwise delete it.
11. Make a short guide for the people who will use the printer (link, bot name,
    how to get access, how two-sided flipping works).

Rules: keep explanations short and simple. Never handle passwords or tokens yourself.
Ask before changing anything outside the print server folder.
```

---

## Keeping it up to date

When the server gets new features, update in this order:
1. `core.py` / `app.py` / `pages.py` / `bot.py` (and `requirements.txt` if a new library is needed — `start.bat` installs it).
2. `SETUP_GUIDE.md` → feature table + changelog.
3. This prompt → only if the setup steps changed.
4. The user guide PDF for the people who print.
