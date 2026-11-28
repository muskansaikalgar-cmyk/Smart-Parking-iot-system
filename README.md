# 🚗 Smart Parking IoT System
### Developed by **Ms Lohar** — 2026

An intelligent IoT-powered smart parking management system for Karnataka, built with Flask and SQLite.

---

## ✨ Features

| Feature | Details |
|---|---|
| 🗺️ Live Map | All parking zones on OpenStreetMap |
| 🏥 Zone Types | Hospital, Mall, Temple, Tourist, Corporate, Railway |
| 📱 QR / UPI Payment | Scannable QR per booking |
| 🛰️ IoT Sensor Detection | Ultrasonic slot sensors, entry/exit gates, CCTV counters |
| 🅿️ Slot Heatmap | Free / Occupied / Reserved visualization |
| 🌙 Dark Mode | Theme toggle, persists in browser |
| 📍 GPS Nearby Finder | Real-time ETA from your location |
| 🚗 KA Plate Validator | Karnataka number plate format check |
| 🔔 Notifications | Real-time booking/payment alerts |
| 🖨️ Printable Pass | Print your parking pass (Ctrl+P) |
| ⭐ Reviews | Rate & review parking zones |
| ❤️ Favorites | Save your favourite zones |

---

## 🚀 Quick Start (Windows)

### Step 1 — Install Python 3.9 or above
Download from: https://www.python.org/downloads/

> ⚠️ During install, check the box **"Add Python to PATH"**

### Step 2 — Run the project
Double-click **`run.bat`**

That's it! It will:
1. Install all required packages automatically
2. Start the Flask server
3. Show the URL to open in your browser

### Step 3 — Open in Chrome
Go to: **http://127.0.0.1:5000**

---

## 🐧 Linux / Mac

```bash
chmod +x run.sh
./run.sh
```

Or manually:
```bash
pip3 install -r requirements.txt
python3 app.py
```

---

## 📁 Project Structure

```
SmartParkingIoT/
│
├── app.py                ← Main Flask application (all routes, models, templates)
├── requirements.txt      ← All Python package dependencies
├── .env                  ← Environment variables (API keys, secret key)
├── run.bat               ← Windows one-click launcher ✅
├── run.sh                ← Linux/Mac launcher
├── README.md             ← This file
│
└── smart_parking.db      ← SQLite database (auto-created on first run)
```

---

## 🗄️ Database

The SQLite database (`smart_parking.db`) is **auto-created** the first time you run the app.

It is pre-loaded with:
- **Karnataka parking zones** across 15+ cities
- **IoT sensor fleet** (ultrasonic slot sensors, gate sensors, CCTV counters)

To **reset** all data, just delete `smart_parking.db` and restart the app.

---

## 🌐 Available Pages

| URL | Page |
|---|---|
| `/` | Home |
| `/search` | Search Parking |
| `/parking-map` | Live Map |
| `/register` | Register |
| `/login` | Login |
| `/dashboard` | Dashboard |
| `/my-bookings` | My Bookings |
| `/my-favorites` | Favorites |
| `/about` | About |
| `/contact` | Contact |
| `/iot-dashboard` | IoT Sensor Dashboard |

---

## 🔌 IoT API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/api/map-data` | GET | All zone locations + availability |
| `/api/zone-spaces/<id>` | GET | Live slot count for a zone |
| `/api/iot/sensors/<id>` | GET | All sensors for a zone |
| `/api/iot/simulate/<id>` | POST | Trigger sensor tick |
| `/api/nearby` | GET | Zones near lat/lon |

---

## ⚙️ Configuration (.env)

```
GOOGLE_MAPS_API_KEY=   ← Optional, leave blank to use OpenStreetMap
SECRET_KEY=            ← Change this in production
FLASK_DEBUG=1          ← Set to 0 in production
```

---

## 🛠️ Troubleshooting

**"python is not recognized"**
→ Reinstall Python and check "Add Python to PATH"

**"pip install fails"**
→ Run: `pip install -r requirements.txt --user`

**Page not loading**
→ Make sure the terminal shows `Running on http://127.0.0.1:5000`
→ Try http://localhost:5000 instead

**"Address already in use"**
→ Another app is using port 5000. Close it or restart your PC.

---

*Smart Parking IoT System — Ms Lohar © 2026*
