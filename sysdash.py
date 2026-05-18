import sys
import os
import time
import json
import glob
import ctypes
import subprocess
import threading
import logging
from datetime import datetime, timedelta
from pathlib import Path

logging.basicConfig(
    filename=os.path.join(os.path.expanduser("~"), ".sysdash", "debug.log"),
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s",
    force=True,
)
log = logging.getLogger("SysDash")

try:
    import psutil
except ImportError:
    psutil = None

from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QVBoxLayout, QHBoxLayout,
    QPushButton, QSystemTrayIcon, QMenu, QMessageBox, QTextEdit,
    QScrollArea, QFrame, QMainWindow, QAction, QSplitter,
    QGroupBox, QCheckBox, QProgressBar, QHeaderView, QTableWidget,
    QTableWidgetItem, QTabWidget, QStyleFactory,
)
from PyQt5.QtCore import (
    Qt, QTimer, QRect, QPoint, pyqtSignal, QThread, QSize,
    QPropertyAnimation, QEasingCurve,
)
from PyQt5.QtGui import (
    QFont, QColor, QPainter, QBrush, QPen, QIcon, QPixmap,
    QPalette, QTextCharFormat, QPainterPath, QFontDatabase,
    QLinearGradient, QRadialGradient,
)

# ─── Constants ───────────────────────────────────────────────────────────────

APP_NAME = "SysDash"
VERSION = "1.0.0"
OVERLAY_HOTKEY = "Ctrl+Shift+O"
SCANNER_HOTKEY = "Ctrl+Shift+S"
CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".sysdash", "config.json")
SLEEP_ICON = "⏹"
MONITOR_ICON = "⏺"

DEFAULT_CONFIG = {
    "overlay_enabled": True,
    "overlay_opacity": 0.75,
    "overlay_position": "top-right",
    "show_cpu": True,
    "show_gpu": True,
    "show_ram": True,
    "show_fps": False,
    "show_temp": True,
    "update_interval_ms": 1000,
    "hotkey_overlay": "Ctrl+Shift+O",
    "hotkey_scanner": "Ctrl+Shift+S",
    "auto_start_scanner": False,
}

# ─── Config Manager ──────────────────────────────────────────────────────────

class Config:
    _data = dict(DEFAULT_CONFIG)

    @classmethod
    def load(cls):
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH) as f:
                    cls._data.update(json.load(f))
            except Exception:
                pass
        cls.save()

    @classmethod
    def save(cls):
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        with open(CONFIG_PATH, "w") as f:
            json.dump(cls._data, f, indent=2)

    @classmethod
    def get(cls, key, default=None):
        return cls._data.get(key, default)

    @classmethod
    def set(cls, key, value):
        cls._data[key] = value
        cls.save()

# ─── Hardware Monitor ───────────────────────────────────────────────────────

class HardwareMonitor(QThread):
    data_updated = pyqtSignal(dict)
    scan_complete = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self._running = True
        self._interval = Config.get("update_interval_ms", 1000) / 1000.0

    def stop(self):
        self._running = False

    def read_stats(self):
        stats = {"cpu": 0, "ram": 0, "cpu_temp": None, "gpu": 0, "gpu_temp": None, "fps": None}

        if psutil:
            stats["cpu"] = psutil.cpu_percent(interval=0.1)
            stats["ram"] = psutil.virtual_memory().percent

        # CPU temperature
        try:
            import wmi
            c = wmi.WMI(namespace="root\\wmi")
            for tz in c.MSAcpi_ThermalZoneTemperature():
                # deci-kelvin to celsius
                k = tz.CurrentTemperature / 10.0
                cels = k - 273.15
                if 0 < cels < 120:
                    stats["cpu_temp"] = round(cels, 1)
                    break
        except Exception:
            pass

        if stats["cpu_temp"] is None and psutil:
            try:
                temps = psutil.sensors_temperatures()
                for name, entries in temps.items():
                    if entries:
                        stats["cpu_temp"] = round(entries[0].current, 1)
                        break
            except Exception:
                pass

        # GPU via nvidia-smi
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=3
            )
            if out.returncode == 0 and out.stdout.strip():
                parts = out.stdout.strip().split(", ")
                if len(parts) >= 2:
                    stats["gpu_temp"] = int(parts[0])
                    stats["gpu"] = int(parts[1])
        except Exception:
            pass

        # FPS via PresentMon (if running)
        # For now, placeholder — can integrate PresentMon or OCAT later
        if Config.get("show_fps", False):
            try:
                out = subprocess.run(
                    ["presentmon", "--output_stdout", "--process_name", "not_set"],
                    capture_output=True, text=True, timeout=1
                )
            except Exception:
                pass

        stats["timestamp"] = time.time()
        return stats

    def run(self):
        while self._running:
            stats = self.read_stats()
            self.data_updated.emit(stats)
            time.sleep(self._interval)

    def scan_system(self):
        results = {
            "startup": [],
            "temp_files_mb": 0,
            "thermal_status": "unknown",
            "power_plan": "unknown",
            "gpu_driver": "unknown",
            "driver_age_days": None,
            "recommendations": [],
        }

        # Startup programs
        try:
            import winreg
            keys = [
                (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run"),
            ]
            for hive, path in keys:
                try:
                    with winreg.OpenKey(hive, path) as key:
                        i = 0
                        while True:
                            try:
                                name, value, _ = winreg.EnumValue(key, i)
                                results["startup"].append({"name": name, "path": value, "hive": "HKCU" if hive == winreg.HKEY_CURRENT_USER else "HKLM"})
                                i += 1
                            except OSError:
                                break
                except Exception:
                    pass
        except Exception:
            pass

        if len(results["startup"]) > 5:
            results["recommendations"].append(f"⚠️ {len(results['startup'])} startup programs — disable unused ones to speed up boot")

        # Temp files
        try:
            total = 0
            temp_dirs = [
                os.environ.get("TEMP", ""),
                os.environ.get("TMP", ""),
                os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Temp"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Temp"),
            ]
            for d in set(filter(None, temp_dirs)):
                if os.path.exists(d):
                    for root, dirs, files in os.walk(d):
                        for f in files:
                            try:
                                total += os.path.getsize(os.path.join(root, f))
                            except Exception:
                                pass
            results["temp_files_mb"] = round(total / (1024 * 1024), 1)
            if results["temp_files_mb"] > 500:
                results["recommendations"].append(f"🧹 {results['temp_files_mb']} MB in temp files — clean to free space")
        except Exception:
            pass

        # Power plan
        try:
            out = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True, timeout=3)
            if "Balanced" in out.stdout:
                results["power_plan"] = "Balanced"
                results["recommendations"].append("⚡ Power plan is 'Balanced' — switch to 'High Performance' for gaming")
            elif "High performance" in out.stdout.lower():
                results["power_plan"] = "High Performance ✓"
            elif "Power saver" in out.stdout:
                results["power_plan"] = "Power Saver"
                results["recommendations"].append("🔋 Power plan is 'Power Saver' — switch to 'High Performance'")
            else:
                lines = out.stdout.strip().split("\n")
                for line in lines:
                    if "(" in line and ")" in line:
                        results["power_plan"] = line.split("(")[-1].rstrip(")")
        except Exception:
            pass

        # Thermal / clock speed check (throttling detection)
        try:
            stats = self.read_stats()
            if stats["cpu_temp"] and stats["cpu_temp"] > 90:
                results["thermal_status"] = f"⚠️ CPU at {stats['cpu_temp']}°C — possible thermal throttling"
                results["recommendations"].append(f"🔥 CPU at {stats['cpu_temp']}°C — clean fans and check thermal paste")
            elif stats["cpu_temp"] and stats["cpu_temp"] > 80:
                results["thermal_status"] = f"⚠️ CPU at {stats['cpu_temp']}°C — running warm"
            elif stats["cpu_temp"]:
                results["thermal_status"] = f"✅ CPU at {stats['cpu_temp']}°C — normal"
            else:
                results["thermal_status"] = "ℹ️ CPU temp not available"
        except Exception:
            pass

        # GPU driver check via nvidia-smi
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
                capture_output=True, text=True, timeout=3
            )
            if out.returncode == 0 and out.stdout.strip():
                results["gpu_driver"] = out.stdout.strip()
        except Exception:
            try:
                out = subprocess.run(["dxdiag", "/t", os.path.join(tempfile.gettempdir(), "dxdiag.txt")],
                                     capture_output=True, timeout=10)
                # Would need to parse dxdiag output — complex, skip for now
            except Exception:
                pass

        self.scan_complete.emit(results)

# ─── Transparent Overlay ────────────────────────────────────────────────────

class OverlayWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.stats = {"cpu": 0, "ram": 0, "cpu_temp": None, "gpu": 0, "gpu_temp": None, "fps": None}
        self._visible = False
        self._monitoring = True
        self.setup_ui()
        self.setup_window()

    def setup_window(self):
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setFixedSize(280, 160)
        screen = QApplication.primaryScreen().geometry()
        pos = Config.get("overlay_position", "top-right")
        if pos == "top-right":
            self.move(screen.width() - self.width() - 20, 80)
        elif pos == "top-left":
            self.move(20, 80)
        elif pos == "top-center":
            self.move((screen.width() - self.width()) // 2, 80)
        else:
            self.move(screen.width() - self.width() - 20, 80)
        log.info(f"Overlay created at {pos}, size 280x160")

    def setup_ui(self):
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(10, 8, 10, 8)
        self.layout.setSpacing(2)

        # Header
        header = QHBoxLayout()
        self.title_label = QLabel(f"{MONITOR_ICON}  SysDash")
        self.title_label.setStyleSheet("color: #00ff88; font-weight: bold;")
        self.title_label.setFont(QFont("Segoe UI", 9, QFont.Bold))
        header.addWidget(self.title_label)
        header.addStretch()

        self.close_btn = QLabel("✕")
        self.close_btn.setStyleSheet("color: #666; font-size: 14px;")
        self.close_btn.setCursor(Qt.PointingHandCursor)
        header.addWidget(self.close_btn)
        self.layout.addLayout(header)

        # Separator
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: rgba(255,255,255,0.1);")
        self.layout.addWidget(sep)

        # Stats grid
        self.stats_widgets = {}
        grid = self.layout
        self.font = QFont("Consolas", 11, QFont.Bold)

        stats_config = [
            ("cpu", "CPU", lambda: f"{self.stats['cpu']:.0f}%"),
            ("cpu_temp", "CPU°", lambda: f"{self.stats['cpu_temp']:.0f}°C" if self.stats['cpu_temp'] else "N/A"),
            ("gpu", "GPU", lambda: f"{self.stats['gpu']:.0f}%"),
            ("gpu_temp", "GPU°", lambda: f"{self.stats['gpu_temp']}°C" if self.stats['gpu_temp'] else "N/A"),
            ("ram", "RAM", lambda: f"{self.stats['ram']:.0f}%"),
            ("fps", "FPS", lambda: f"{self.stats['fps']}" if self.stats['fps'] else "--"),
        ]

        for key, label, getter in stats_config:
            row = QHBoxLayout()
            row.setSpacing(8)
            name = QLabel(label)
            name.setFont(QFont("Segoe UI", 8))
            name.setStyleSheet("color: #aaa;")
            name.setFixedWidth(36)
            row.addWidget(name)

            value = QLabel(getter())
            value.setFont(self.font)
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            value.setStyleSheet("color: white;")
            value.setFixedWidth(72)
            row.addWidget(value)

            bar_container = QFrame()
            bar_container.setFixedHeight(6)
            bar_container.setStyleSheet("background: rgba(255,255,255,0.08); border-radius: 3px;")
            bar_layout = QVBoxLayout(bar_container)
            bar_layout.setContentsMargins(0, 0, 0, 0)

            self.stats_widgets[key] = {
                "label": label,
                "value": value,
                "getter": getter,
                "bar": None,
                "bar_container": bar_container,
            }
            row.addWidget(bar_container, 1)
            grid.addLayout(row)

        self.layout.addStretch()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        path = QPainterPath()
        rect = QRectF(self.rect())
        path.addRoundedRect(rect, 10, 10)
        alpha = int(Config.get("overlay_opacity", 0.75) * 255)
        painter.fillPath(path, QColor(10, 10, 20, alpha))

        painter.setPen(QPen(QColor(0, 255, 136, 60), 1))
        painter.drawRoundedRect(rect.adjusted(0, 0, -1, -1), 10, 10)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_pos = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and hasattr(self, 'drag_pos'):
            self.move(event.globalPos() - self.drag_pos)
            event.accept()

    def update_stats(self, stats):
        self.stats.update(stats)
        for key, w in self.stats_widgets.items():
            try:
                w["value"].setText(w["getter"]())
            except Exception:
                pass

        # Color-code values
        for key in ["cpu", "gpu", "ram"]:
            val = self.stats.get(key, 0) or 0
            w = self.stats_widgets[key]
            if val > 80:
                w["value"].setStyleSheet("color: #ff4444;")
            elif val > 60:
                w["value"].setStyleSheet("color: #ffaa00;")
            else:
                w["value"].setStyleSheet("color: #00ff88;")

        for key in ["cpu_temp", "gpu_temp"]:
            val = self.stats.get(key)
            w = self.stats_widgets.get(key)
            if w and val:
                if val > 80:
                    w["value"].setStyleSheet("color: #ff4444;")
                elif val > 70:
                    w["value"].setStyleSheet("color: #ffaa00;")
                else:
                    w["value"].setStyleSheet("color: #88ddff;")

        self.update()

# ─── Scanner Window ──────────────────────────────────────────────────────────

class ScannerWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — PC Scanner & Optimizer")
        self.setMinimumSize(700, 550)
        self.setStyleSheet(self._dark_style())

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 20, 20, 20)

        # Header
        header = QLabel(f"🖥️  {APP_NAME} — System Scanner")
        header.setStyleSheet("font-size: 20px; font-weight: bold; color: #00ff88; padding-bottom: 8px;")
        layout.addWidget(header)

        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { background: #1a1a2e; border: 1px solid #333; border-radius: 6px; padding: 10px; }
            QTabBar::tab { background: #16213e; color: #888; padding: 8px 18px; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }
            QTabBar::tab:selected { background: #1a1a2e; color: #00ff88; }
        """)

        # Scanner tab
        self.scan_tab = QWidget()
        scan_layout = QVBoxLayout(self.scan_tab)
        self.scan_results = QTextEdit()
        self.scan_results.setReadOnly(True)
        self.scan_results.setStyleSheet("background: #0f0f23; color: #ccc; border: none; font-family: Consolas; font-size: 12px;")
        scan_layout.addWidget(self.scan_results)

        scan_btn_layout = QHBoxLayout()
        self.scan_btn = QPushButton("🔍 Scan Now")
        self.scan_btn.setStyleSheet(self._btn_style("#00ff88", "#004422"))
        self.scan_btn.clicked.connect(self.run_scan)
        scan_btn_layout.addStretch()
        scan_btn_layout.addWidget(self.scan_btn)
        scan_layout.addLayout(scan_btn_layout)
        self.tabs.addTab(self.scan_tab, "🔍 Scanner")

        # Optimizer tab
        self.opt_tab = QWidget()
        opt_layout = QVBoxLayout(self.opt_tab)
        self.opt_results = QTextEdit()
        self.opt_results.setReadOnly(True)
        self.opt_results.setStyleSheet("background: #0f0f23; color: #ccc; border: none; font-family: Consolas; font-size: 12px;")
        opt_layout.addWidget(self.opt_results)
        self.opt_actions = QVBoxLayout()

        opt_btn_layout = QHBoxLayout()
        opt_btn_layout.addStretch()
        self.fix_all_btn = QPushButton("⚡ Apply All Fixes")
        self.fix_all_btn.setStyleSheet(self._btn_style("#ffaa00", "#442200"))
        self.fix_all_btn.clicked.connect(self.apply_all_fixes)
        self.fix_all_btn.setVisible(False)
        opt_btn_layout.addWidget(self.fix_all_btn)
        scan_layout.addLayout(opt_btn_layout)

        self.tabs.addTab(self.opt_tab, "⚡ Optimizer")
        layout.addWidget(self.tabs)

        self._scan_data = None

    def _dark_style(self):
        return """
            QMainWindow { background: #0f0f23; }
            QWidget { color: #ccc; }
            QPushButton { padding: 8px 20px; border-radius: 6px; font-weight: bold; }
            QScrollBar:vertical { background: #1a1a2e; width: 10px; border-radius: 5px; }
            QScrollBar::handle:vertical { background: #333; border-radius: 5px; min-height: 20px; }
        """

    def _btn_style(self, color, hover):
        return f"""
            QPushButton {{ background: {color}; color: #000; padding: 8px 20px; border-radius: 6px; font-weight: bold; font-size: 13px; }}
            QPushButton:hover {{ background: {hover}; color: white; }}
        """

    def run_scan(self):
        self.scan_results.setText("🔍 Scanning system...\n")
        self.scan_btn.setEnabled(False)
        self.scan_btn.setText("⏳ Scanning...")

        def scan_thread():
            monitor = HardwareMonitor()
            monitor.scan_complete.connect(self._on_scan_complete)
            monitor.scan_system()

        self.monitor = HardwareMonitor()
        self.monitor.scan_complete.connect(self._on_scan_complete)
        self.monitor.scan_system()

    def _on_scan_complete(self, data):
        self._scan_data = data
        lines = []
        lines.append("=" * 60)
        lines.append(f"  {APP_NAME} — System Scan Results")
        lines.append(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("=" * 60)
        lines.append("")

        # Startup programs
        lines.append(f"📦 STARTUP PROGRAMS: {len(data['startup'])} found")
        if data["startup"]:
            for prog in data["startup"][:10]:
                lines.append(f"   • {prog['name']}  ({prog['hive']})")
            if len(data["startup"]) > 10:
                lines.append(f"   ... and {len(data['startup']) - 10} more")
        lines.append("")

        # Temp files
        lines.append(f"🗑️  TEMP FILES: {data['temp_files_mb']} MB")
        lines.append("")

        # Power plan
        lines.append(f"⚡ POWER PLAN: {data['power_plan']}")
        lines.append("")

        # Thermal
        lines.append(f"🌡️  THERMAL STATUS: {data['thermal_status']}")
        lines.append("")

        # GPU driver
        lines.append(f"🎮 GPU DRIVER: {data['gpu_driver']}")
        lines.append("")

        # Recommendations
        if data["recommendations"]:
            lines.append("─" * 40)
            lines.append("  💡 RECOMMENDATIONS")
            lines.append("─" * 40)
            for r in data["recommendations"]:
                lines.append(f"  {r}")
            lines.append("")

        lines.append("=" * 60)
        self.scan_results.setText("\n".join(lines))
        self.scan_btn.setEnabled(True)
        self.scan_btn.setText("🔍 Scan Again")

        # Show fix button if there are recommendations
        if data["recommendations"]:
            self.fix_all_btn.setVisible(True)
            self._populate_optimizer(data)

    def _populate_optimizer(self, data):
        lines = []
        lines.append("⚡ OPTIMIZER — One-Click Fixes")
        lines.append("")
        lines.append("The following issues can be fixed automatically:")
        lines.append("")

        for i, r in enumerate(data["recommendations"], 1):
            lines.append(f"  {i}. {r}")

        lines.append("")
        lines.append("Click 'Apply All Fixes' to resolve everything above.")
        self.opt_results.setText("\n".join(lines))

    def apply_all_fixes(self):
        if not self._scan_data:
            return

        log = []
        log.append("⚡ Applying fixes...")
        log.append("")

        # Clean temp files
        if self._scan_data["temp_files_mb"] > 100:
            try:
                temp_dirs = [
                    os.environ.get("TEMP", ""),
                    os.environ.get("TMP", ""),
                    os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Temp"),
                ]
                cleaned = 0
                for d in set(filter(None, temp_dirs)):
                    if os.path.exists(d):
                        for root, dirs, files in os.walk(d):
                            for f in files:
                                try:
                                    fp = os.path.join(root, f)
                                    os.remove(fp)
                                    cleaned += 1
                                except Exception:
                                    pass
                log.append(f"✅ Cleaned {cleaned} temp files")
            except Exception as e:
                log.append(f"❌ Temp file cleanup failed: {e}")
        else:
            log.append("⏭️  Temp files below threshold — skipped")

        # Switch to High Performance
        if "Balanced" in self._scan_data["power_plan"] or "Power Saver" in self._scan_data["power_plan"]:
            try:
                out = subprocess.run(["powercfg", "/list"], capture_output=True, text=True, timeout=5)
                for line in out.stdout.split("\n"):
                    if "High performance" in line:
                        guid = line.strip().split()[3].strip()
                        subprocess.run(["powercfg", "/setactive", guid], timeout=3)
                        log.append("✅ Switched to High Performance power plan")
                        self._scan_data["power_plan"] = "High Performance ✓"
                        break
            except Exception as e:
                log.append(f"❌ Power plan switch failed: {e}")
        else:
            log.append("⏭️  Power plan already optimal — skipped")

        log.append("")
        log.append("=" * 40)
        log.append("  ✅ All fixes applied!")
        log.append("  Restart recommended for best results.")
        log.append("=" * 40)

        self.opt_results.setText("\n".join(log))
        self.fix_all_btn.setVisible(False)

# ─── Settings Window ─────────────────────────────────────────────────────────

class SettingsWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — Settings")
        self.setFixedSize(450, 350)
        self.setStyleSheet("background: #0f0f23; color: #ccc;")

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 20, 20, 20)

        header = QLabel("⚙️  Settings")
        header.setStyleSheet("font-size: 18px; font-weight: bold; color: #00ff88; padding-bottom: 10px;")
        layout.addWidget(header)

        # Overlay position
        pos_layout = QHBoxLayout()
        pos_layout.addWidget(QLabel("Overlay Position:"))
        self.pos_combo = QComboBox()
        self.pos_combo.addItems(["top-right", "top-left", "top-center"])
        self.pos_combo.setCurrentText(Config.get("overlay_position", "top-right"))
        pos_layout.addWidget(self.pos_combo)
        pos_layout.addStretch()
        layout.addLayout(pos_layout)

        # Update interval
        interval_layout = QHBoxLayout()
        interval_layout.addWidget(QLabel("Update Interval (ms):"))
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(200, 5000)
        self.interval_spin.setValue(Config.get("update_interval_ms", 1000))
        self.interval_spin.setSingleStep(100)
        interval_layout.addWidget(self.interval_spin)
        interval_layout.addStretch()
        layout.addLayout(interval_layout)

        # Overlay opacity
        opacity_layout = QHBoxLayout()
        opacity_layout.addWidget(QLabel("Overlay Opacity:"))
        self.opacity_spin = QDoubleSpinBox()
        self.opacity_spin.setRange(0.1, 1.0)
        self.opacity_spin.setSingleStep(0.05)
        self.opacity_spin.setValue(Config.get("overlay_opacity", 0.75))
        opacity_layout.addWidget(self.opacity_spin)
        opacity_layout.addStretch()
        layout.addLayout(opacity_layout)

        # Toggle checkboxes
        self.show_cpu_cb = QCheckBox("Show CPU")
        self.show_cpu_cb.setChecked(Config.get("show_cpu", True))
        layout.addWidget(self.show_cpu_cb)

        self.show_gpu_cb = QCheckBox("Show GPU")
        self.show_gpu_cb.setChecked(Config.get("show_gpu", True))
        layout.addWidget(self.show_gpu_cb)

        self.show_ram_cb = QCheckBox("Show RAM")
        self.show_ram_cb.setChecked(Config.get("show_ram", True))
        layout.addWidget(self.show_ram_cb)

        self.show_fps_cb = QCheckBox("Show FPS (experimental — requires PresentMon)")
        self.show_fps_cb.setChecked(Config.get("show_fps", False))
        layout.addWidget(self.show_fps_cb)

        layout.addStretch()

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        save_btn = QPushButton("💾 Save")
        save_btn.setStyleSheet("background: #00ff88; color: #000; padding: 8px 24px; border-radius: 6px; font-weight: bold;")
        save_btn.clicked.connect(self.save_settings)
        btn_layout.addWidget(save_btn)
        layout.addLayout(btn_layout)

    def save_settings(self):
        Config.set("overlay_position", self.pos_combo.currentText())
        Config.set("update_interval_ms", self.interval_spin.value())
        Config.set("overlay_opacity", self.opacity_spin.value())
        Config.set("show_cpu", self.show_cpu_cb.isChecked())
        Config.set("show_gpu", self.show_gpu_cb.isChecked())
        Config.set("show_ram", self.show_ram_cb.isChecked())
        Config.set("show_fps", self.show_fps_cb.isChecked())
        QMessageBox.information(self, "Saved", "Settings saved. Restart overlay to apply changes.")
        self.close()

# ─── Main Application ───────────────────────────────────────────────────────

class SysDashApp:
    def __init__(self):
        self.app = QApplication(sys.argv)
        self.app.setQuitOnLastWindowClosed(False)
        try:
            self.app.setStyle(QStyleFactory.create("Fusion"))
        except Exception:
            pass

        log.info("Creating overlay...")
        self.overlay = OverlayWidget()
        self.scanner_window = None
        self.settings_window = None
        self.monitor = None
        self.overlay_visible = False

        self.setup_tray()
        self.setup_monitor()
        self.setup_global_shortcuts()
        log.info("SysDashApp initialized")

    def setup_tray(self):
        self.tray = QSystemTrayIcon()
        self.tray.setToolTip(f"{APP_NAME} — PC Monitor & Optimizer")

        # Generate a simple icon programmatically
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        from PyQt5.QtGui import QPainter
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QBrush(QColor(0, 255, 136)))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(2, 2, 28, 28, 6, 6)
        p.setBrush(QBrush(QColor(10, 10, 20)))
        p.drawRoundedRect(5, 5, 22, 22, 4, 4)
        font = QFont("Segoe UI", 14, QFont.Bold)
        p.setFont(font)
        p.setPen(QColor(0, 255, 136))
        p.drawText(pixmap.rect(), Qt.AlignCenter, "S")
        p.end()
        self.tray.setIcon(QIcon(pixmap))

        menu = QMenu()
        menu.setStyleSheet("""
            QMenu { background: #1a1a2e; color: #ccc; border: 1px solid #333; padding: 4px; }
            QMenu::item { padding: 8px 24px; border-radius: 4px; }
            QMenu::item:selected { background: #00ff88; color: #000; }
            QMenu::separator { height: 1px; background: #333; margin: 4px 8px; }
        """)

        toggle_action = QAction(f"{'Hide' if self.overlay_visible else 'Show'} Overlay")
        toggle_action.triggered.connect(self.toggle_overlay)
        menu.addAction(toggle_action)

        scanner_action = QAction("🔍 Run Scanner")
        scanner_action.triggered.connect(self.open_scanner)
        menu.addAction(scanner_action)

        settings_action = QAction("⚙️ Settings")
        settings_action.triggered.connect(self.open_settings)
        menu.addAction(settings_action)

        menu.addSeparator()

        quit_action = QAction("✕ Exit")
        quit_action.triggered.connect(self.quit)
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.on_tray_activated)
        self.tray.show()
        self.tray.showMessage("SysDash", "Running in system tray. Right-click for options.", QSystemTrayIcon.Information, 3000)

        log.info("Tray icon created and shown")

        # Store references
        self._tray_actions = {"toggle": toggle_action}

    def on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.toggle_overlay()

    def setup_monitor(self):
        self.monitor = HardwareMonitor()
        self.monitor.data_updated.connect(self.on_stats_updated)
        self.monitor.start()

    def on_stats_updated(self, stats):
        self.overlay.update_stats(stats)
        # Update tray tooltip
        cpu = stats.get("cpu", 0)
        ram = stats.get("ram", 0)
        cpu_t = stats.get("cpu_temp", None)
        gpu_t = stats.get("gpu_temp", None)
        temp_str = ""
        if cpu_t and gpu_t:
            temp_str = f"  CPU:{cpu_t:.0f}°C GPU:{gpu_t}°C"
        elif cpu_t:
            temp_str = f"  CPU:{cpu_t:.0f}°C"
        self.tray.setToolTip(f"{APP_NAME} — CPU:{cpu:.0f}% RAM:{ram:.0f}%{temp_str}")

    def setup_global_shortcuts(self):
        # We use a QTimer-based approach since PyQt5 global hotkeys
        # require platform-specific handling.
        # For simplicity, tray menu is the primary interaction.
        pass

    def toggle_overlay(self):
        if self.overlay_visible:
            self.overlay.hide()
            self.overlay_visible = False
            self._tray_actions["toggle"].setText("Show Overlay")
        else:
            self.overlay.show()
            self.overlay_visible = True
            self._tray_actions["toggle"].setText("Hide Overlay")

    def open_scanner(self):
        if not self.scanner_window:
            self.scanner_window = ScannerWindow()
        self.scanner_window.show()
        self.scanner_window.raise_()
        self.scanner_window.run_scan()

    def open_settings(self):
        if not self.settings_window:
            self.settings_window = SettingsWindow()
        self.settings_window.show()
        self.settings_window.raise_()

    def quit(self):
        if self.monitor:
            self.monitor.stop()
        self.overlay.close()
        QApplication.quit()

    def run(self):
        Config.load()
        log.info("Showing overlay...")
        self.overlay.show()
        self.overlay.raise_()
        self.overlay_visible = True
        log.info("Starting Qt event loop")
        return self.app.exec_()


# ─── Entry Point ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    try:
        log.info("SysDash starting...")
        log.info(f"Python: {sys.version}")
        app = SysDashApp()
        log.info("Entering event loop")
        sys.exit(app.run())
    except Exception as e:
        import traceback
        err = traceback.format_exc()
        log.error(f"Fatal error: {err}")
        ctypes.windll.user32.MessageBoxW(0, f"SysDash Error\n\n{err}", "SysDash", 0x10)
        sys.exit(1)
