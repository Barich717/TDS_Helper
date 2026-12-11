"""
TDS Strategy Player — menu version
"""
import os
import sys
import json
import queue
import hashlib
import threading
import tkinter as tk
from tkinter import ttk, messagebox

try:
    from PIL import Image, ImageTk
    import pygame
    import pyttsx3
    import keyboard
except ImportError as e:
    print("Установите зависимости: pip install pillow pygame pyttsx3 keyboard")
    print("Ошибка:", e)
    sys.exit(1)


# ============ НАСТРОЙКИ / КОНСТАНТЫ ============
STRATEGIES_DIR = "strategies"
CACHE_ROOT     = "tts_cache"
CONFIG_FILE    = "config.json"
LOGO_FILE      = "logo.png"

MATERIALS_FOLDER         = "materials"
ACCEPTED_MATERIALS_NAMES = ("materials", "images", "media", "assets")

TTS_RATE   = 200
TTS_VOLUME = 1.0

WINDOW_W, WINDOW_H = 1000, 700
MENU_W,   MENU_H   = 900, 650
ALWAYS_ON_TOP = True

HOTKEY_LABELS = {
    "menu":    "Выйти в меню",
    "refresh": "Обновить стратегию",
    "next":    "Следующий шаг",
    "repeat":  "Повторить шаг",
    "prev":    "Предыдущий шаг",
    "reset":   "Сброс в начало",
    "topmost": "Поверх всех окон (вкл/выкл)",
}
# ===============================================


def log(msg):
    print(msg, flush=True)


# ---------- Конфиг ----------

def default_config():
    return {
        "hotkeys": {
            "menu": "f1",
            "refresh": "f5",
            "next": "c",
            "repeat": "r",
            "prev": "y",
            "reset": "f9",
            "topmost": "f10",
        },
        "tts_enabled": True,
        "voice_id": "",
        "last_strategy": "",
    }


def load_config():
    cfg = default_config()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data.get("hotkeys"), dict):
                cfg["hotkeys"].update(data["hotkeys"])
            for k in ("tts_enabled", "voice_id", "last_strategy"):
                if k in data:
                    cfg[k] = data[k]
        except Exception as e:
            log(f"Ошибка чтения config.json: {e}")
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except OSError as e:
        log(f"Не удалось сохранить config.json: {e}")


# ---------- Поиск .txt ----------

def _txt_files_in(dirpath):
    try:
        return sorted(
            n for n in os.listdir(dirpath)
            if n.lower().endswith(".txt") and os.path.isfile(os.path.join(dirpath, n))
        )
    except OSError:
        return []


def has_strategy_file(dirpath):
    return len(_txt_files_in(dirpath)) > 0


def find_strategy_file(dirpath):
    txt = _txt_files_in(dirpath)
    if not txt:
        return None
    for name in txt:
        if name.lower() == "strategy.txt":
            return os.path.join(dirpath, name)
    if len(txt) == 1:
        return os.path.join(dirpath, txt[0])
    log(f"ВНИМАНИЕ: в «{os.path.basename(dirpath)}» несколько .txt: {txt}")
    log(f"          Использую «{txt[0]}». Переименуйте в strategy.txt.")
    return os.path.join(dirpath, txt[0])


# ---------- Стратегии ----------

def ensure_example_strategy():
    example_dir = os.path.join(STRATEGIES_DIR, "Example")
    os.makedirs(os.path.join(example_dir, MATERIALS_FOLDER), exist_ok=True)
    strategy_file = os.path.join(example_dir, "strategy.txt")
    if not os.path.exists(strategy_file):
        with open(strategy_file, "w", encoding="utf-8") as f:
            f.write("# Пример стратегии\n")
            f.write("# Формат: текст шага | имя_картинки.png (файл из папки materials/)\n")
            f.write("Поставь 2 стрелка на первую точку | step1.png\n")
            f.write("Ферма на 3 клетки влево\n")
            f.write("Апгрейд снайпера до максимума | step2.png\n")


def list_strategies():
    os.makedirs(STRATEGIES_DIR, exist_ok=True)
    result = []
    for name in sorted(os.listdir(STRATEGIES_DIR)):
        path = os.path.join(STRATEGIES_DIR, name)
        if os.path.isdir(path) and has_strategy_file(path):
            result.append((name, path))
    return result


def find_materials_dir(strategy_dir):
    for name in ACCEPTED_MATERIALS_NAMES:
        p = os.path.join(strategy_dir, name)
        if os.path.isdir(p):
            return p
    p = os.path.join(strategy_dir, MATERIALS_FOLDER)
    os.makedirs(p, exist_ok=True)
    return p


def parse_strategy(path):
    if not path or not os.path.exists(path):
        return []
    steps = []
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "|" in line:
                text, img = line.split("|", 1)
                text, img = text.strip(), img.strip()
            else:
                text, img = line, None
            if text:
                steps.append((text, img))
    return steps


# ---------- Синтез ----------

def synthesize(steps, cache_dir, config):
    os.makedirs(cache_dir, exist_ok=True)
    manifest_file = os.path.join(cache_dir, "manifest.json")

    old_manifest = {}
    if os.path.exists(manifest_file):
        try:
            with open(manifest_file, "r", encoding="utf-8") as f:
                old_manifest = json.load(f)
        except Exception:
            old_manifest = {}

    voice_id = config.get("voice_id", "")
    hash_prefix = f"v={voice_id}|"

    new_manifest = {}
    pending = []
    for i, (text, _) in enumerate(steps):
        h = hashlib.md5((hash_prefix + text).encode("utf-8")).hexdigest()
        new_manifest[str(i)] = h
        wav = os.path.join(cache_dir, f"step_{i}.wav")
        need = (
            not os.path.exists(wav)
            or os.path.getsize(wav) == 0
            or old_manifest.get(str(i)) != h
        )
        if need:
            pending.append((i, text, wav))

    for fname in os.listdir(cache_dir):
        if not (fname.startswith("step_") and fname.endswith(".wav")):
            continue
        try:
            idx = int(fname[5:-4])
        except ValueError:
            continue
        if idx >= len(steps):
            try:
                os.remove(os.path.join(cache_dir, fname))
            except OSError:
                pass

    if pending:
        log(f"Синтез {len(pending)} из {len(steps)} шагов...")
        engine = pyttsx3.init()
        if voice_id:
            try:
                engine.setProperty("voice", voice_id)
            except Exception as e:
                log(f"Не удалось установить голос {voice_id}: {e}")
        else:
            for v in engine.getProperty("voices"):
                if "zira" in v.name.lower() or "zira" in v.id.lower():
                    engine.setProperty("voice", v.id)
                    break
        engine.setProperty("rate", TTS_RATE)
        engine.setProperty("volume", TTS_VOLUME)
        for i, text, wav in pending:
            log(f"  [{i+1}/{len(steps)}] {text[:60]}")
            engine.save_to_file(text, wav)
        engine.runAndWait()
        log("Синтез завершён.")
    else:
        log(f"Кэш TTS актуален ({len(steps)} шагов).")

    try:
        with open(manifest_file, "w", encoding="utf-8") as f:
            json.dump(new_manifest, f, indent=2)
    except OSError as e:
        log(f"Не удалось сохранить manifest: {e}")


# ---------- Окно воспроизведения ----------

class StrategyApp:
    def __init__(self, strategy_path, steps, strategy_name, materials_dir,
                 cache_dir, sounds, config):
        self.strategy_path = strategy_path
        self.steps         = steps
        self.strategy_name = strategy_name
        self.materials_dir = materials_dir
        self.cache_dir     = cache_dir
        self.sounds        = sounds
        self.config        = config
        self.audio_enabled = bool(config.get("tts_enabled", True))
        self.hotkeys       = dict(config.get("hotkeys", {}))

        self.current = -1
        self.exiting = False
        self.events = queue.Queue()
        self.current_photo = None
        self.topmost = ALWAYS_ON_TOP
        self.refreshing = False

        self.root = tk.Tk()
        self.root.title(f"TDS Strategy — {strategy_name}")
        self.root.geometry(f"{WINDOW_W}x{WINDOW_H}")
        self.root.configure(bg="#111")
        self.root.attributes("-topmost", self.topmost)

        top_bar = tk.Frame(self.root, bg="#111")
        top_bar.pack(side="top", fill="x", pady=4)

        self.counter = tk.Label(
            top_bar, text=f"Шаг: -/{len(steps)}",
            font=("Segoe UI", 14, "bold"), bg="#111", fg="#4fc3f7",
        )
        self.counter.pack(side="left", padx=10)

        self._menu_btn = tk.Button(
            top_bar, text="← Меню", command=self._exit_to_menu,
            bg="#333", fg="#eee", font=("Segoe UI", 10),
            borderwidth=0, activebackground="#4fc3f7",
            activeforeground="#000", padx=12, cursor="hand2",
        )
        self._menu_btn.pack(side="right", padx=10)

        self.image_label = tk.Label(self.root, bg="#000")
        self.image_label.pack(expand=True, fill="both", padx=8, pady=4)

        self.text_label = tk.Label(
            self.root, text="", font=("Segoe UI", 13),
            bg="#111", fg="#eee", wraplength=WINDOW_W - 20, justify="left",
        )
        self.text_label.pack(side="bottom", fill="x", padx=10, pady=6)

        hk = self.hotkeys
        hint = (
            f"{hk.get('menu', 'f1').upper()}=меню  "
            f"{hk.get('refresh', 'f5').upper()}=обновить  "
            f"{hk.get('next', 'c').upper()}=вперёд  "
            f"{hk.get('repeat', 'r').upper()}=повтор  "
            f"{hk.get('prev', 'y').upper()}=назад  "
            f"{hk.get('reset', 'f9').upper()}=сброс  "
            f"{hk.get('topmost', 'f10').upper()}=поверх"
        )
        if not self.audio_enabled:
            hint += "   [озвучка выключена]"
        tk.Label(self.root, text=hint, font=("Segoe UI", 9),
                 bg="#111", fg="#777").pack(side="bottom", fill="x", pady=2)

        if self.audio_enabled:
            try:
                if not pygame.mixer.get_init():
                    pygame.mixer.init(frequency=22050, size=-16,
                                      channels=2, buffer=512)
            except Exception as e:
                log(f"pygame.mixer.init: {e}")

        self._register_hotkeys()
        self.root.after(20, self._tick)

    def _register_hotkeys(self):
        hk = self.hotkeys
        try:
            keyboard.add_hotkey(hk.get("menu", "f1"),
                                lambda: self.events.put("menu"))
            keyboard.add_hotkey(hk.get("refresh", "f5"),
                                lambda: self.events.put("refresh"))
            keyboard.add_hotkey(hk.get("next", "c"),
                                lambda: self.events.put("next"))
            keyboard.add_hotkey(hk.get("repeat", "r"),
                                lambda: self.events.put("repeat"))
            keyboard.add_hotkey(hk.get("prev", "y"),
                                lambda: self.events.put("prev"))
            keyboard.add_hotkey(hk.get("reset", "f9"),
                                lambda: self.events.put("reset"))
            keyboard.add_hotkey(hk.get("topmost", "f10"),
                                lambda: self.events.put("topmost"))
        except Exception as e:
            log(f"Ошибка регистрации горячих клавиш: {e}")
            log("Попробуйте запустить от имени администратора.")

    def _tick(self):
        try:
            while not self.exiting:
                try:
                    item = self.events.get_nowait()
                except queue.Empty:
                    break
                if isinstance(item, tuple):
                    self._handle_async(item)
                elif item == "refresh":
                    self._start_refresh()
                else:
                    self._handle(item)
        except tk.TclError:
            # окно уже уничтожено — выходим тихо
            self.exiting = True
            return

        if not self.exiting:
            try:
                self.root.after(15, self._tick)
            except tk.TclError:
                pass

    def _exit_to_menu(self):
        self.events.put("menu")

    def _handle(self, action):
        if action == "next":
            if self.current + 1 < len(self.steps):
                self.current += 1
                self._show_current(play=True)
        elif action == "prev":
            if self.current > 0:
                self.current -= 1
                self._show_current(play=True)
        elif action == "repeat":
            if 0 <= self.current < len(self.steps):
                self._show_current(play=True)
        elif action == "topmost":
            self.topmost = not self.topmost
            self.root.attributes("-topmost", self.topmost)
        elif action == "menu":
            self.exiting = True
            self._stop_audio()
            # 1) Скрываем окно немедленно — даже если destroy() в run()
            #    почему-то не сработает, пользователь этого не увидит
            try:
                self.root.withdraw()
                self.root.update_idletasks()
            except Exception as e:
                log(f"withdraw() не сработал: {e}")
            # 2) Останавливаем mainloop
            try:
                self.root.quit()
            except Exception as e:
                log(f"quit() не сработал: {e}")

    def _start_refresh(self):
        if self.refreshing:
            log("Обновление уже идёт...")
            return
        if not self.audio_enabled:
            log("Озвучка выключена — обновление только текста.")
        self.refreshing = True
        self.counter.config(text="⟳ Обновление стратегии...")
        threading.Thread(target=self._do_refresh, daemon=True).start()

    def _do_refresh(self):
        try:
            import pythoncom
            pythoncom.CoInitialize()
        except ImportError:
            pythoncom = None

        try:
            strategy_file = find_strategy_file(os.path.dirname(self.strategy_path))
            if not strategy_file:
                log(f"Не найден .txt в папке «{self.strategy_name}».")
                self.events.put(("refresh_fail", None))
                return
            self.strategy_path = strategy_file

            new_steps = parse_strategy(strategy_file)
            if not new_steps:
                log(f"Стратегия «{self.strategy_name}» пуста — оставляю старую.")
                self.events.put(("refresh_fail", None))
                return

            new_sounds = []
            if self.audio_enabled:
                synthesize(new_steps, self.cache_dir, self.config)
                for i in range(len(new_steps)):
                    wav = os.path.join(self.cache_dir, f"step_{i}.wav")
                    try:
                        new_sounds.append(pygame.mixer.Sound(wav))
                    except Exception as e:
                        log(f"Не загрузился звук {wav}: {e}")
                        new_sounds.append(None)

            self.events.put(("refresh_done", (new_steps, new_sounds)))
        except Exception as e:
            log(f"Ошибка обновления: {e}")
            self.events.put(("refresh_fail", None))
        finally:
            if pythoncom is not None:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass

    def _handle_async(self, item):
        kind = item[0]
        self.refreshing = False

        if kind == "refresh_done":
            _, (new_steps, new_sounds) = item
            self._stop_audio()
            self.steps = new_steps
            self.sounds = new_sounds

            if self.current >= len(self.steps):
                self.current = len(self.steps) - 1
            if self.current < -1:
                self.current = -1

            if self.current >= 0:
                self._show_current(play=False)
            else:
                self.counter.config(text=f"Шаг: -/{len(self.steps)}")
                self.image_label.config(image="")
                self.current_photo = None
                self.text_label.config(text="")

            log(f"Стратегия обновлена: {len(self.steps)} шагов.")
        else:
            log("Обновление не удалось.")
            if self.current >= 0:
                self._show_current(play=False)
            else:
                self.counter.config(text=f"Шаг: -/{len(self.steps)}")

    def _show_current(self, play):
        text, img = self.steps[self.current]
        if play:
            self._play(self.current)
        self.counter.config(text=f"Шаг: {self.current + 1}/{len(self.steps)}")
        self.text_label.config(text=text)
        self._show_image(img)

    def _show_image(self, img):
        if not img:
            self.image_label.config(image="")
            self.current_photo = None
            return
        path = img if os.path.isabs(img) else os.path.join(self.materials_dir, img)
        if not os.path.exists(path):
            self.image_label.config(image="")
            self.current_photo = None
            log(f"Картинка не найдена: {path}")
            return
        try:
            pil = Image.open(path)
            w = self.image_label.winfo_width()  or WINDOW_W
            h = self.image_label.winfo_height() or (WINDOW_H - 120)
            pil.thumbnail((w, h), Image.LANCZOS)
            photo = ImageTk.PhotoImage(pil, master=self.root)  # ← master=self.root
            self.image_label.config(image=photo)
            self.current_photo = photo
        except Exception as e:
            log(f"Ошибка изображения {path}: {e}")

    def _play(self, idx):
        if not self.audio_enabled:
            return
        self._stop_audio()
        snd = self.sounds[idx] if 0 <= idx < len(self.sounds) else None
        if snd is not None:
            snd.play()

    def _stop_audio(self):
        if not self.audio_enabled:
            return
        try:
            pygame.mixer.stop()
        except Exception:
            pass

    def run(self):
        try:
            self.root.mainloop()
        finally:
            try:
                keyboard.unhook_all()
            except Exception:
                pass


# ---------- Главное меню ----------

class MainMenu:
    def __init__(self):
        self.config = load_config()
        self.voice_options = None
        self.strategies = []
        self.logo_photo = None
        self.hotkey_vars = {}

        self.root = tk.Tk()
        self.root.title("TDS Helper")
        self.root.geometry(f"{MENU_W}x{MENU_H}")
        self.root.configure(bg="#1a1a1a")
        self.root.minsize(760, 560)

        self._build_logo()
        self._build_notebook()
        self._build_status()
        self._refresh_strategy_list()

    # ---- Логотип ----
    def _build_logo(self):
        frame = tk.Frame(self.root, bg="#222", height=110)
        frame.pack(fill="x")
        frame.pack_propagate(False)

        if os.path.exists(LOGO_FILE):
            try:
                img = Image.open(LOGO_FILE)
                img.thumbnail((300, 95), Image.LANCZOS)
                self.logo_photo = ImageTk.PhotoImage(img)
                tk.Label(frame, image=self.logo_photo, bg="#222").pack(pady=8)
                return
            except Exception as e:
                log(f"Не удалось загрузить logo.png: {e}")

        tk.Label(
            frame,
            text="[ МЕСТО ДЛЯ ЛОГОТИПА ]\nположите logo.png рядом со скриптом",
            font=("Segoe UI", 11), bg="#222", fg="#666", justify="center",
        ).pack(expand=True)

    # ---- Вкладки ----
    def _build_notebook(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("TNotebook",     background="#1a1a1a", borderwidth=0)
        style.configure("TNotebook.Tab", background="#2a2a2a", foreground="#ccc",
                        padding=(18, 8), font=("Segoe UI", 10))
        style.map("TNotebook.Tab",
                  background=[("selected", "#4fc3f7")],
                  foreground=[("selected", "#000")])

        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=10, pady=8)

        self.tab_strategies = tk.Frame(nb, bg="#1a1a1a")
        self.tab_settings   = tk.Frame(nb, bg="#1a1a1a")
        self.tab_about      = tk.Frame(nb, bg="#1a1a1a")
        nb.add(self.tab_strategies, text="Стратегии")
        nb.add(self.tab_settings,   text="Настройки")
        nb.add(self.tab_about,      text="О разработчиках")

        self._build_strategies_tab()
        self._build_settings_tab()
        self._build_about_tab()

    # ---- Вкладка «Стратегии» ----
    def _build_strategies_tab(self):
        parent = self.tab_strategies
        tk.Label(parent, text="Доступные стратегии:", font=("Segoe UI", 12, "bold"),
                 bg="#1a1a1a", fg="#eee").pack(anchor="w", padx=8, pady=(10, 4))

        list_frame = tk.Frame(parent, bg="#1a1a1a")
        list_frame.pack(fill="both", expand=True, padx=8)

        scroll = tk.Scrollbar(list_frame)
        scroll.pack(side="right", fill="y")

        self.strategy_list = tk.Listbox(
            list_frame, font=("Segoe UI", 11), activestyle="none",
            bg="#2a2a2a", fg="#eee", selectbackground="#4fc3f7",
            selectforeground="#000", borderwidth=0, highlightthickness=0,
            yscrollcommand=scroll.set,
        )
        self.strategy_list.pack(fill="both", expand=True)
        scroll.config(command=self.strategy_list.yview)
        self.strategy_list.bind("<Double-Button-1>", lambda e: self._launch_selected())

        buttons = tk.Frame(parent, bg="#1a1a1a")
        buttons.pack(fill="x", padx=8, pady=10)

        tk.Button(buttons, text="▶  Запустить", command=self._launch_selected,
                  width=16, bg="#4fc3f7", fg="#000",
                  font=("Segoe UI", 11, "bold"), borderwidth=0).pack(side="left")
        tk.Button(buttons, text="⟳  Обновить список", command=self._refresh_strategy_list,
                  width=18, bg="#333", fg="#eee",
                  font=("Segoe UI", 10), borderwidth=0).pack(side="left", padx=8)
        tk.Button(buttons, text="📁  Открыть папку", command=self._open_strategies_folder,
                  width=16, bg="#333", fg="#eee",
                  font=("Segoe UI", 10), borderwidth=0).pack(side="left")

    # ---- Вкладка «Настройки» ----
    def _build_settings_tab(self):
        parent = self.tab_settings

        body = tk.Frame(parent, bg="#1a1a1a")
        body.pack(fill="both", expand=True, padx=14, pady=10)

        # --- Горячие клавиши ---
        tk.Label(body, text="Горячие клавиши", font=("Segoe UI", 12, "bold"),
                 bg="#1a1a1a", fg="#eee").grid(row=0, column=0, columnspan=2,
                                               sticky="w", pady=(0, 4))
        tk.Label(body, text="Кликните в поле и нажмите нужную комбинацию клавиш",
                 font=("Segoe UI", 9, "italic"), bg="#1a1a1a", fg="#888",
                 ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(0, 8))

        row = 2
        self.hotkey_vars = {}
        for key, label in HOTKEY_LABELS.items():
            tk.Label(body, text=label + ":", font=("Segoe UI", 10),
                     bg="#1a1a1a", fg="#ccc").grid(row=row, column=0,
                                                   sticky="w", pady=3)
            var = tk.StringVar(value=self.config["hotkeys"].get(key, ""))
            entry = tk.Entry(body, textvariable=var, width=20,
                             font=("Consolas", 10), bg="#2a2a2a", fg="#4fc3f7",
                             insertbackground="#4fc3f7", borderwidth=0,
                             justify="center")
            entry.grid(row=row, column=1, sticky="w", padx=(10, 0), pady=3)
            entry.bind("<KeyPress>", lambda e, v=var: self._capture_hotkey(e, v))
            self.hotkey_vars[key] = var
            row += 1

        # --- Озвучка ---
        row += 1
        tk.Frame(body, height=1, bg="#333").grid(row=row, column=0, columnspan=2,
                                                 sticky="ew", pady=10)
        row += 1

        tk.Label(body, text="Озвучка", font=("Segoe UI", 12, "bold"),
                 bg="#1a1a1a", fg="#eee").grid(row=row, column=0, columnspan=2,
                                               sticky="w", pady=(0, 6))
        row += 1

        self.tts_enabled_var = tk.BooleanVar(value=bool(self.config.get("tts_enabled", True)))
        tk.Checkbutton(body, text="Включить озвучку шагов",
                       variable=self.tts_enabled_var,
                       bg="#1a1a1a", fg="#eee", selectcolor="#2a2a2a",
                       activebackground="#1a1a1a", activeforeground="#eee",
                       font=("Segoe UI", 10), borderwidth=0,
                       ).grid(row=row, column=0, columnspan=2, sticky="w", pady=3)
        row += 1

        tk.Label(body, text="Голос:", font=("Segoe UI", 10),
                 bg="#1a1a1a", fg="#ccc").grid(row=row, column=0, sticky="w", pady=3)
        self.voice_var = tk.StringVar()
        self.voice_combo = ttk.Combobox(body, textvariable=self.voice_var,
                                        state="readonly", width=42,
                                        font=("Segoe UI", 10))
        self.voice_combo.grid(row=row, column=1, sticky="w", padx=(10, 0), pady=3)
        self._load_voices()
        row += 1

        # --- Кнопки ---
        row += 1
        buttons = tk.Frame(body, bg="#1a1a1a")
        buttons.grid(row=row, column=0, columnspan=2, sticky="w", pady=(18, 0))

        tk.Button(buttons, text="Сохранить", command=self._save_settings,
                  width=14, bg="#4fc3f7", fg="#000",
                  font=("Segoe UI", 11, "bold"), borderwidth=0).pack(side="left")
        tk.Button(buttons, text="Сбросить", command=self._reset_settings,
                  width=14, bg="#333", fg="#eee",
                  font=("Segoe UI", 10), borderwidth=0).pack(side="left", padx=8)

    # ---- Вкладка «О разработчиках» ----
    def _build_about_tab(self):
        parent = self.tab_about
        pad = tk.Frame(parent, bg="#1a1a1a")
        pad.pack(fill="both", expand=True, padx=20, pady=20)

        tk.Label(pad, text="О разработчиках",
                 font=("Segoe UI", 16, "bold"), bg="#1a1a1a", fg="#4fc3f7",
                 ).pack(anchor="w", pady=(0, 14))

        placeholder = (
            "⚙  Здесь будет информация о разработчиках.\n"
            "   Заполните этот блок по своему усмотрению: имена, роли, контакты, ссылки.\n\n"
            "💡  Пример:\n"
            "   Разработчик идеи: [ваше имя]\n"
            "   Программирование: [ваше имя]\n"
            "   Дизайн / карты:  [ваше имя]\n\n"
            "📬  Контакты:\n"
            "   Discord:  [ваш_ник]\n"
            "   Telegram: [@ваш_ник]\n"
            "   YouTube:  [ссылка]"
        )
        tk.Label(pad, text=placeholder, font=("Segoe UI", 11),
                 bg="#1a1a1a", fg="#bbb", justify="left",
                 anchor="w").pack(anchor="w")

        tk.Frame(pad, height=1, bg="#333").pack(fill="x", pady=20)

        info = (
            f"Версия: 1.1\n"
            f"Файл конфигурации: {os.path.abspath(CONFIG_FILE)}\n"
            f"Папка стратегий:   {os.path.abspath(STRATEGIES_DIR)}\n"
            f"Кэш озвучки:       {os.path.abspath(CACHE_ROOT)}"
        )
        tk.Label(pad, text=info, font=("Consolas", 9),
                 bg="#1a1a1a", fg="#666", justify="left",
                 anchor="w").pack(anchor="w", side="bottom")

    # ---- Статус-бар ----
    def _build_status(self):
        self.status_var = tk.StringVar(value="Готово")
        tk.Label(self.root, textvariable=self.status_var,
                 font=("Segoe UI", 9), bg="#111", fg="#777",
                 anchor="w", padx=12).pack(side="bottom", fill="x")

    def _status(self, msg):
        self.status_var.set(msg)
        log(msg)

    # ---- Работа со стратегиями ----
    def _refresh_strategy_list(self):
        self.strategies = list_strategies()
        self.strategy_list.delete(0, "end")
        for name, _ in self.strategies:
            self.strategy_list.insert("end", name)

        if self.strategies:
            last = self.config.get("last_strategy", "")
            preselect = 0
            for i, (name, _) in enumerate(self.strategies):
                if name == last:
                    preselect = i
                    break
            self.strategy_list.selection_set(preselect)
            self.strategy_list.see(preselect)
            self._status(f"Найдено стратегий: {len(self.strategies)}")
        else:
            self._status("Стратегий не найдено. Создайте папку в strategies/ с .txt")

    def _open_strategies_folder(self):
        try:
            os.startfile(os.path.abspath(STRATEGIES_DIR))
        except Exception as e:
            self._status(f"Не удалось открыть папку: {e}")

    def _launch_selected(self):
        sel = self.strategy_list.curselection()
        if not sel:
            messagebox.showwarning("Внимание", "Выберите стратегию из списка")
            return
        name, path = self.strategies[sel[0]]

        strategy_file = find_strategy_file(path)
        if not strategy_file:
            messagebox.showerror("Ошибка", f"В папке «{name}» не найден .txt файл")
            return
        materials_dir = find_materials_dir(path)
        cache_dir = os.path.join(CACHE_ROOT, name)

        steps = parse_strategy(strategy_file)
        if not steps:
            messagebox.showerror("Ошибка", f"Стратегия «{name}» пуста")
            return

        self.config["last_strategy"] = name
        save_config(self.config)

        loading = tk.Toplevel(self.root)
        loading.title("Загрузка")
        loading.geometry("340x110")
        loading.transient(self.root)
        loading.configure(bg="#1a1a1a")
        tk.Label(loading, text=f"Загрузка стратегии «{name}»...",
                 font=("Segoe UI", 11, "bold"), bg="#1a1a1a", fg="#4fc3f7",
                 ).pack(pady=(18, 4))
        tts_msg = "Синтез озвучки (только при изменениях)..." if self.config.get("tts_enabled") \
                  else "Озвучка отключена"
        tk.Label(loading, text=tts_msg, font=("Segoe UI", 9),
                 bg="#1a1a1a", fg="#888").pack()
        loading.update()

        try:
            sounds = []
            if self.config.get("tts_enabled", True):
                # ← ИНИЦИАЛИЗИРУЕМ МИКШЕР ДО ЗАГРУЗКИ ЗВУКОВ
                try:
                    if not pygame.mixer.get_init():
                        pygame.mixer.init(frequency=22050, size=-16,
                                          channels=2, buffer=512)
                except Exception as e:
                    log(f"pygame.mixer.init: {e}")

                synthesize(steps, cache_dir, self.config)
                for i in range(len(steps)):
                    wav = os.path.join(cache_dir, f"step_{i}.wav")
                    try:
                        sounds.append(pygame.mixer.Sound(wav))
                    except Exception as e:
                        log(f"Не загрузился звук {wav}: {e}")
                        sounds.append(None)
            loading.destroy()
        except Exception as e:
            loading.destroy()
            messagebox.showerror("Ошибка", f"Ошибка подготовки: {e}")
            return

        self.root.withdraw()
        try:
            StrategyApp(strategy_file, steps, name, materials_dir,
                        cache_dir, sounds, self.config).run()
        finally:
            log("Возвращаюсь в главное меню.")
            try:
                self.root.deiconify()
                self.root.lift()
                # На Windows иногда нужно «попросить» фокус у ОС
                try:
                    self.root.focus_force()
                except Exception:
                    pass
            except Exception as e:
                log(f"Не удалось вернуть главное меню: {e}")

    # ---- Настройки: сохранение ----
    def _save_settings(self):
        new_hotkeys = {}
        for key, var in self.hotkey_vars.items():
            val = var.get().strip().lower()
            if not val:
                messagebox.showerror("Ошибка",
                                     f"Пустая горячая клавиша «{HOTKEY_LABELS[key]}»")
                return
            new_hotkeys[key] = val

        # Проверка дублей
        if len(set(new_hotkeys.values())) != len(new_hotkeys):
            messagebox.showerror("Ошибка",
                                 "Одинаковые горячие клавиши назначены на разные действия")
            return

        self.config["hotkeys"] = new_hotkeys
        self.config["tts_enabled"] = bool(self.tts_enabled_var.get())

        vname = self.voice_var.get()
        if vname and vname != "По умолчанию":
            for vid, name in self.voice_options or []:
                if name == vname:
                    self.config["voice_id"] = vid
                    break
        else:
            self.config["voice_id"] = ""

        save_config(self.config)
        self._status("Настройки сохранены")
        messagebox.showinfo("Готово", "Настройки сохранены")

    def _reset_settings(self):
        if not messagebox.askyesno("Сброс", "Сбросить все настройки к значениям по умолчанию?"):
            return
        self.config = default_config()
        save_config(self.config)
        for key, var in self.hotkey_vars.items():
            var.set(self.config["hotkeys"][key])
        self.tts_enabled_var.set(self.config["tts_enabled"])
        self._load_voices()
        self._status("Настройки сброшены")

    # ---- Голоса ----
    def _load_voices(self):
        if self.voice_options is None:
            try:
                engine = pyttsx3.init()
                voices = engine.getProperty("voices")
                self.voice_options = [(v.id, v.name) for v in voices]
                try:
                    engine.stop()
                except Exception:
                    pass
            except Exception as e:
                log(f"Не удалось получить список голосов: {e}")
                self.voice_options = []

        names = ["По умолчанию"] + [name for _, name in self.voice_options]
        self.voice_combo["values"] = names

        current_id = self.config.get("voice_id", "")
        display = "По умолчанию"
        if current_id:
            for vid, vname in self.voice_options:
                if vid == current_id:
                    display = vname
                    break
        self.voice_var.set(display)

    # ---- Захват клавиши ----
    def _capture_hotkey(self, event, var):
        if event.keysym == "Escape":
            self.root.focus_set()
            return "break"

        # --- Определяем зажатые модификаторы через keyboard (WinAPI),
        #     а не через event.state (там бит Alt путается с NumLock) ---
        def _pressed(*names):
            try:
                return any(keyboard.is_pressed(n) for n in names)
            except Exception:
                return False

        ctrl = _pressed("ctrl", "ctrl_l", "ctrl_r")
        alt = _pressed("alt", "alt_l", "alt_r")
        shift = _pressed("shift", "shift_l", "shift_r")

        key = event.keysym.lower()

        # Игнорируем одиночные модификаторы — ждём «настоящую» клавишу
        if key in ("control_l", "control_r", "shift_l", "shift_r",
                   "alt_l", "alt_r", "meta_l", "meta_r", "win_l", "win_r",
                   "caps_lock", "num_lock", "scroll_lock"):
            return "break"

        # Backspace / Delete — очистить поле
        if key in ("backspace", "delete"):
            var.set("")
            return "break"

        parts = []
        if ctrl:  parts.append("ctrl")
        if alt:   parts.append("alt")
        if shift: parts.append("shift")
        parts.append(key)

        var.set("+".join(parts))
        return "break"


    def run(self):
        try:
            self.root.mainloop()
        finally:
            log("[menu] mainloop returned, cleanup...")
            try:
                keyboard.unhook_all()
            except Exception as e:
                log(f"unhook_all: {e}")
            # Пытаемся уничтожить окно. Если не получится — оно уже withdraw'нуто
            try:
                self.root.destroy()
                log("[menu] destroy() ok")
            except Exception as e:
                log(f"[menu] destroy() failed: {e}")


# ---------- Точка входа ----------

def main():
    log("=== TDS Helper ===")

    if not list_strategies():
        log("Стратегий не найдено — создаю strategies/Example …")
        ensure_example_strategy()

    MainMenu().run()


if __name__ == "__main__":
    main()