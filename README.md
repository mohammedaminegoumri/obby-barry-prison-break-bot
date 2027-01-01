# 🎮 Obby: Barry's Prison Break — PlayGama Bot

A desktop bot for **Obby: Barry's Prison Break** on PlayGama.

It opens the game in Chromium, clears the PlayGama consent popup, waits for the game to load, clicks **PLAY**, and plays like a human with **WASD + Space** for as many seconds and runs as you set.

## ✨ Features
- Auto-handles the Playgama Consent popup
- Waits for the game canvas, then clicks **PLAY**
- Plays with **WASD** + **Space** (human-like random timing)
- Configurable **seconds per run**, **total runs**, **parallel browsers**
- Optional **proxy rotation** (HTTP / HTTPS / SOCKS4 / SOCKS5)
- Modern dark GUI (Tkinter)
- Error log in `obby_errors.log`

## 📁 Files
obby_app.py # GUI
obby_bot.py # Engine

## 🧰 Requirements
- Python 3.10+
- Playwright + Chromium

## 🚀 Setup
```bash
git clone https://github.com/YOUR_USERNAME/obby-barry-prison-break-bot.git
cd obby-barry-prison-break-bot

python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt
python -m playwright install chromium
