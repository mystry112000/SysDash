# 🖥️ SysDash — Real-time PC Monitor & System Optimizer

**A lightweight, transparent gaming overlay + PC diagnostic scanner in one desktop app.**

SysDash sits in your system tray, shows live hardware stats on top of your games (CPU, GPU, RAM, temperatures), and scans your PC for performance bottlenecks — all without slowing you down.

---

## ✨ Features

### 🎮 Gaming Overlay
- **Transparent, click-through** overlay — shows stats without blocking mouse/game input
- **Real-time** CPU, GPU, RAM usage + temperatures
- **Drag anywhere** on your screen
- **Semi-transparent** dark design — easy on the eyes
- **Color-coded** warnings (green = good, yellow = warm, red = hot)

### 🔍 PC Scanner
- **Startup programs audit** — finds what's eating your boot time
- **Temp file analysis** — counts junk eating your disk space
- **Power plan check** — warns if you're on Power Saver during gaming
- **Thermal status** — detects CPU throttling risk
- **GPU driver info** — shows your current driver version

### ⚡ One-Click Optimizer
- **Clean temp files** — frees GBs of junk
- **Switch to High Performance** power plan
- **Disable bloated startup programs** (coming soon)
- More fixes planned

---

## 🚀 Quick Start

### Option 1: Run from source (Python)

```bash
# 1. Install Python 3.9+ from python.org
# 2. Install dependencies
pip install -r requirements.txt

# 3. Run
python sysdash.py
```

### Option 2: Build EXE (portable)

```bash
# Double-click build.bat or run:
build.bat
# Output: dist\SysDash.exe
```

### Option 3: Download release
Grab the latest `SysDash.exe` from [Releases](https://github.com/mystry112000/SysDash/releases) (coming soon).

---

## 🎯 How to Use

1. **Launch SysDash** — it starts in your system tray
2. **Overlay appears** — shows real-time stats at top of screen
3. **Right-click tray icon** → options:
   - `Show/Hide Overlay` — toggle the overlay on/off
   - `Run Scanner` — analyze your PC for performance issues
   - `Settings` — change position, opacity, update rate
4. **Hotkeys** (planned):
   - `Ctrl+Shift+O` — toggle overlay
   - `Ctrl+Shift+S` — run scanner

---

## 📊 What Each Stat Means

| Stat | What It Shows | Good | Warning | Critical |
|------|--------------|------|---------|----------|
| CPU | Processor usage % | < 60% | 60-80% | > 80% |
| CPU° | Processor temperature | < 70°C | 70-80°C | > 80°C |
| GPU | Graphics card usage % | < 60% | 60-80% | > 80% |
| GPU° | Graphics card temperature | < 70°C | 70-80°C | > 80°C |
| RAM | Memory usage % | < 60% | 60-80% | > 80% |
| FPS | Frames per second | — | — | — |

---

## 🛠️ Requirements

- **OS:** Windows 10 or 11
- **Python** 3.9+ (to run from source)
- **NVidia GPU** (for GPU stats — AMD support planned)
- **Admin rights** (for scanner/optimizer features like power plan switching)

---

## 🔧 Dependencies

- `PyQt5` — desktop GUI with transparent windows
- `psutil` — CPU, RAM, disk monitoring
- `wmi` — CPU temperature (Windows)
- `pywin32` — Windows API access

---

## 🗺️ Roadmap

- [x] Transparent gaming overlay
- [x] CPU, RAM, GPU monitoring
- [x] Temperature tracking
- [x] PC scanner (startup, temps, power plan)
- [x] One-click optimizer
- [ ] FPS tracking (PresentMon integration)
- [ ] Hotkey support (global shortcuts)
- [ ] AMD GPU support
- [ ] Per-core CPU usage
- [ ] Network usage monitor
- [ ] Historical graphs
- [ ] Game-specific profiles
- [ ] Auto-start with Windows option

---

## 📁 File Structure

```
SysDash/
├── sysdash.py         # Main app — overlay, scanner, optimizer
├── requirements.txt   # Python dependencies
├── build.bat          # Build portable EXE
├── .gitignore
└── README.md
```

---

## 🔗 Related Projects

- [📦 API Cheat Sheet](https://github.com/mystry112000/API-Cheat-Sheet) — 12 API integration examples
- [🤖 Discord Bot Templates](https://github.com/mystry112000/Discord-Bot-Templates) — 6 ready-to-run bots
- [📝 Cheat Sheets](https://github.com/mystry112000/Cheat-Sheets) — Git, HTML, CSS, Python, JS
- [📚 Free Media Resources](https://github.com/mystry112000/Free-Media-Resources) — 100+ free design assets

---

**MIT License** — Use, modify, share. A star is appreciated ⭐
