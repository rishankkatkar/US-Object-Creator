<h1 align="center">🪐 US-Object-Creator</h1>

<p align="center">
  <b>Type a name. Get a Universe Sandbox object.</b><br>
  Automatically research any astronomical object and generate a ready-to-load file for Universe Sandbox.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3-blue?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Platform-Windows-lightgrey?logo=windows" alt="Windows">
  <img src="https://img.shields.io/badge/Status-Work%20in%20Progress-orange" alt="Status">
</p>

---

## ✨ What it does

Enter the name of an object like **Jupiter**, **Halley's Comet** or **Sagittarius A\***, and the tool will:

1. 🌐 **Research** its real data on the internet
2. 🧹 **Parse** the raw text into structured values
3. 🛠️ **Build** Universe Sandbox object files from templates
4. 🚀 **Load** it in Universe Sandbox and see it in the simulation

## 🌌 Supported object types

| | | | |
|---|---|---|---|
| 🪐 Planets | 🌙 Moons | 🟠 Gas giants | ⭐ Stars |
| 🕳️ Black holes | ☄️ Comets | 🪨 Small solar system objects | 🔆 Highly stellar objects |

## 📁 Project structure

| File / Folder | Purpose |
|---|---|
| `server.py` | Local server and web interface |
| `static/index.html` | Web UI |
| `researcher.py` | Finds object info online |
| `text_parser.py` | Converts raw text into structured data |
| `ubox_builder.py` | Builds Universe Sandbox object files |
| `chat_assistant.py` | Chat assistant |
| `templates/` | Universe Sandbox object and simulation templates |
| `Start_US_Tool.bat` | One-click Windows launcher |

## ▶️ Getting started

```bash
# 1. Install Python 3
# 2. Install required packages
# 3. Run the tool
python server.py
```

Or just double-click **`Start_US_Tool.bat`** on Windows, then open the address shown in the terminal.

## ⚠️ Notes

- Work in progress. Accuracy depends on information found online, so double-check generated values.
- Unofficial fan-made tool, not affiliated with Giant Army or Universe Sandbox.
