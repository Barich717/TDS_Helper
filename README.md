<div align="center">

# 🛡️ TDS Helper

[![Platform](https://shields.io)](https://github.com)
[![Python](https://shields.io)](https://python.org)
[![Release](https://shields.io)](https://github.com)
[![Downloads](https://shields.io)](https://github.com)

**A Windows desktop overlay utility for Tower Defense Simulator (Roblox).**  
Displays strategy steps, narrates them via TTS, shows reference images, and stays pinned on top of the game.

🌐 **Language:** English | [🇷🇺 Русский](README_RU.md)

</div>

---

### 📥 Download & Run

1. Download **`tds_helper.exe`** from the [Releases](../../releases) section.
2. Place it in any convenient folder (e.g. `C:\TDSHelper\`).
3. Double-click `tds_helper.exe` to launch.

On the first run, **next to the `.exe`** the app automatically creates:

```text
TDSHelper/
├── tds_helper.exe          # the app
├── config.json             # settings (created on first run)
├── tds_helper.log          # log file
├── tts_cache/              # per-strategy TTS cache
│   └── <StrategyName>/
│       ├── step_0.wav
│       ├── step_1.wav
│       └── manifest.json
└── strategies/             # your strategies
    └── Example/            # sample (auto-created)
        ├── strategy.txt
        └── materials/
            ├── step1.png
            └── step2.png
```

> ⚠️ **Antivirus Notice:** The app is built with PyInstaller — some AVs may flag the unsigned `.exe` as a false positive. Add it to exclusions or run as administrator.

---

### ✨ Features

- 📋 **Strategy list** — auto-discovers folders in `strategies/`
- ⌨️ **Global Hotkeys** — next / previous / repeat step, reset, refresh, always-on-top toggle, exit to menu
- 🔊 **Step narration (TTS)** — speech synthesis with a content-hash cache
- 🖼️ **Step images** — pulled from the strategy's `materials/` folder
- 🔄 **Live refresh** — hotkey re-reads the `.txt` and re-voices only changed steps
- 📌 **Always on top** — the battle window stays above Roblox
- 🌐 **Two UI languages** — English and Russian (switch in Settings; UI restarts to apply)
- 🎙️ **Voice picker** — any installed system voice
- ⚙️ **Config file `config.json`** — hotkeys, voice, language, last strategy

---

### 📝 Strategy Format

A strategy is a **folder** inside `strategies/` containing a `.txt` file (preferably `strategy.txt`) and, optionally, a materials folder (`materials/`, `images/`, `media/`, or `assets/`).

**Line format in `.txt`:**

```text
# Comment (lines starting with # are ignored)
Step text
Step text | image_name.png
Step text | C:\full\path\to\image.png
```

- Steps are separated by newlines.
- Blank lines are skipped.
- After `|`, specify the image filename relative to `materials/` (or an absolute path).
- No image? Just the text, no `|`.

**Example (`strategies/Example/strategy.txt`):**

```text
Place 2 archers on the first spot | step1.png
Farm 3 cells to the left
Upgrade sniper to max | step2.png
```

> ⚠️ If the folder has several `.txt` files, `strategy.txt` wins. Otherwise the first alphabetically is used (with a warning in the log).

---

### 🎮 Controls

**Default hotkeys:**

| Action | Key |
| :--- | :--- |
| Exit to menu | `F1` |
| Refresh strategy | `F5` |
| Next step | `C` |
| Repeat step | `R` |
| Previous step | `Y` |
| Reset to start | `F9` |
| Always on top (toggle) | `F10` |

All keys can be rebound in **Settings → Hotkeys**. Click a field and press the combo you want (`Ctrl`, `Alt`, `Shift` are supported).

---

### ⚙️ Settings & Configuration

The **Settings** tab lets you:
- **Hotkeys** — rebind any action
- **Text-to-speech** — toggle narration on/off, pick a voice
- **Language** — switch `Русский` / `English` (the UI restarts to apply)
- **Reset** — restore defaults

**`config.json` structure:**

```json
{
  "hotkeys": {
    "menu": "f1",
    "refresh": "f5",
    "next": "c",
    "repeat": "r",
    "prev": "y",
    "reset": "f9",
    "topmost": "f10"
  },
  "tts_enabled": true,
  "voice_id": "",
  "last_strategy": "Example",
  "language": "en"
}
```

#### How TTS Caching Works
Each step hash = `md5(language | selected voice | step text)`. If the text, language, or voice changes, that step is re-synthesized. Otherwise the existing `.wav` from `tts_cache/` is reused. This makes live refresh fast — only edited steps are re-voiced.

---

### 🛠️ Troubleshooting

| Problem | Fix |
| :--- | :--- |
| Hotkeys don't fire | Run `tds_helper.exe` **as administrator** (global keyboard hook requires privileges) |
| No audio | Make sure TTS is on, a valid voice is selected, and `tts_enabled = true` in `config.json` |
| Images don't show | The file must be in the strategy's `materials/` and the name in `.txt` must match exactly |
| Strategy not found | The folder must contain a `.txt` with at least one non-empty line |
| Want to clear the TTS cache | Delete `tts_cache/<StrategyName>/` — it will be rebuilt on next launch |
| Antivirus blocks it | Add the `.exe` to exclusions (PyInstaller false positive) |
| App won't start | Check `tds_helper.log` next to the `.exe` — all diagnostics live there |

---

### 💻 Requirements & Technical Notes

- **OS:** Windows 10/11
- **Privileges:** Administrator — for global hotkeys (optional but recommended)
- **No Python installation needed** — everything is bundled into the `.exe`

<details>
<summary>📦 Build Info</summary>

- **Language:** Python 3
- **Packaging:** PyInstaller (`--onefile --noconsole`)
- **Dependencies:** `pillow`, `pygame`, `pyttsx3`, `keyboard`
- **Portability:** All companion files (`config.json`, `tts_cache/`, `strategies/`, `tds_helper.log`) are created next to the `.exe`.

</details>

---

### 💡 Tip & Credits

> **Tip:** Write strategies directly in `strategies/<Name>/strategy.txt` and drop images into `strategies/<Name>/materials/`. In-game, hit `F10` to pin the window above Roblox and advance steps with `C`.

- **Author:** Barich
- **Testing:** Thunder_Piece
- **Contacts:** See the **"About"** tab inside the app.
