"""
TDS Strategy Player (multi-strategy + hot reload)
Горячие клавиши:
    F5  — обновить стратегию (перечитать .txt + досинтезировать изменённое)
    c   — следующий шаг
    r   — повторить текущий
    y   — предыдущий
    F9  — сброс (в начало)
    F10 — вкл/выкл «поверх всех окон»
"""
import os
import sys
import json
import queue
import hashlib
import threading
import tkinter as tk

try:
    from PIL import Image, ImageTk
    import pygame
    import pyttsx3
    import keyboard
except ImportError as e:
    print("Установите зависимости: pip install pillow pygame pyttsx3 keyboard")
    print("Ошибка:", e)
    sys.exit(1)


# ============ НАСТРОЙКИ ============
STRATEGIES_DIR     = "strategies"
CACHE_ROOT         = "tts_cache"
LAST_STRATEGY_FILE = ".tds_last_strategy"

MATERIALS_FOLDER         = "materials"   # создаётся по умолчанию
ACCEPTED_MATERIALS_NAMES = ("materials", "images", "media", "assets")

HOTKEY_REFRESH = "f5"
HOTKEY_NEXT    = "c"
HOTKEY_REPEAT  = "r"
HOTKEY_PREV    = "y"
HOTKEY_RESET   = "f9"
HOTKEY_TOPMOST = "f10"

TTS_RATE   = 200
TTS_VOLUME = 1.0

WINDOW_W, WINDOW_H = 1000, 700
ALWAYS_ON_TOP = True
# ===================================


def log(msg):
    print(msg, flush=True)


# ---------- Поиск .txt в папке стратегии ----------

def _txt_files_in(dirpath):
    try:
        return sorted(
            n for n in os.listdir(dirpath)
            if n.lower().endswith(".txt")
            and os.path.isfile(os.path.join(dirpath, n))
        )
    except OSError:
        return []


def has_strategy_file(dirpath):
    return len(_txt_files_in(dirpath)) > 0


def find_strategy_file(dirpath):
    """Приоритет: strategy.txt > единственный .txt > первый по алфавиту (с предупреждением)."""
    txt = _txt_files_in(dirpath)
    if not txt:
        return None
    for name in txt:
        if name.lower() == "strategy.txt":
            return os.path.join(dirpath, name)
    if len(txt) == 1:
        return os.path.join(dirpath, txt[0])
    log(f"ВНИМАНИЕ: в «{os.path.basename(dirpath)}» несколько .txt: {txt}")
    log(f"          Использую «{txt[0]}». Переименуйте в strategy.txt для однозначности.")
    return os.path.join(dirpath, txt[0])


# ---------- Поиск и подготовка стратегий ----------

def ensure_example_strategy():
    """Создаёт пример стратегии, если в strategies/ ничего нет."""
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
    """Возвращает [(name, path), ...] для всех папок, содержащих хотя бы один .txt."""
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


def load_last_strategy():
    if os.path.exists(LAST_STRATEGY_FILE):
        try:
            with open(LAST_STRATEGY_FILE, "r", encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            pass
    return None


def save_last_strategy(name):
    try:
        with open(LAST_STRATEGY_FILE, "w", encoding="utf-8") as f:
            f.write(name)
    except OSError as e:
        log(f"Не удалось сохранить последний выбор: {e}")


def ask_strategy(strategies):
    """Окно выбора стратегии (открывается ДО игры, не во время)."""
    if len(strategies) == 1:
        return strategies[0]

    last = load_last_strategy()

    root = tk.Tk()
    root.title("TDS — выбор стратегии")
    root.geometry("420x480")
    root.configure(bg="#1e1e1e")
    root.attributes("-topmost", True)

    tk.Label(
        root, text="Выберите стратегию:", font=("Segoe UI", 13, "bold"),
        bg="#1e1e1e", fg="#eee",
    ).pack(pady=10)

    lb = tk.Listbox(
        root, font=("Segoe UI", 11), activestyle="none",
        bg="#2a2a2a", fg="#eee", selectbackground="#4fc3f7",
        selectforeground="#000", borderwidth=0, highlightthickness=0,
    )
    lb.pack(fill="both", expand=True, padx=20)

    for name, _ in strategies:
        lb.insert("end", name)

    preselect = 0
    if last:
        for i, (name, _) in enumerate(strategies):
            if name == last:
                preselect = i
                break
    lb.selection_set(preselect)
    lb.see(preselect)

    result = {"choice": None}

    def on_ok(_=None):
        sel = lb.curselection()
        if sel:
            result["choice"] = strategies[sel[0]]
            root.destroy()

    def on_cancel():
        root.destroy()

    row = tk.Frame(root, bg="#1e1e1e")
    row.pack(pady=10)
    tk.Button(row, text="Запустить", command=on_ok, width=14,
              bg="#4fc3f7", fg="#000", font=("Segoe UI", 11, "bold"),
              borderwidth=0).pack(side="left", padx=5)
    tk.Button(row, text="Отмена", command=on_cancel, width=10,
              bg="#333", fg="#eee", font=("Segoe UI", 11),
              borderwidth=0).pack(side="left", padx=5)

    lb.bind("<Double-Button-1>", on_ok)
    lb.bind("<Return>", on_ok)
    root.bind("<Escape>", lambda e: on_cancel())

    root.mainloop()
    return result["choice"]


# ---------- Разбор strategy.txt ----------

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


# ---------- Синтез с пошаговой инвалидацией ----------

def synthesize(steps, cache_dir):
    os.makedirs(cache_dir, exist_ok=True)
    manifest_file = os.path.join(cache_dir, "manifest.json")

    old_manifest = {}
    if os.path.exists(manifest_file):
        try:
            with open(manifest_file, "r", encoding="utf-8") as f:
                old_manifest = json.load(f)
        except Exception:
            old_manifest = {}

    new_manifest = {}
    pending = []

    for i, (text, _) in enumerate(steps):
        h = hashlib.md5(text.encode("utf-8")).hexdigest()
        new_manifest[str(i)] = h
        wav = os.path.join(cache_dir, f"step_{i}.wav")
        need = (
            not os.path.exists(wav)
            or os.path.getsize(wav) == 0
            or old_manifest.get(str(i)) != h
        )
        if need:
            pending.append((i, text, wav))

    # удаляем wav-ы для шагов, которых больше нет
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
        voices = engine.getProperty('voices')
        for voice in voices:
            if 'zira' in voice.name.lower() or 'zira' in voice.id.lower():
                engine.setProperty('voice', voice.id)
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


# ---------- Основное окно ----------

class StrategyApp:
    def __init__(self, strategy_path, steps, strategy_name, materials_dir, cache_dir):
        self.strategy_path = strategy_path
        self.steps = steps
        self.strategy_name = strategy_name
        self.materials_dir = materials_dir
        self.cache_dir = cache_dir
        self.current = -1
        self.events = queue.Queue()
        self.current_photo = None
        self.topmost = ALWAYS_ON_TOP
        self.refreshing = False

        self.root = tk.Tk()
        self.root.title(f"TDS Strategy — {strategy_name}")
        self.root.geometry(f"{WINDOW_W}x{WINDOW_H}")
        self.root.configure(bg="#111")
        self.root.attributes("-topmost", self.topmost)

        self.counter = tk.Label(
            self.root, text=f"Шаг: -/{len(steps)}",
            font=("Segoe UI", 14, "bold"), bg="#111", fg="#4fc3f7",
        )
        self.counter.pack(side="top", fill="x", pady=4)

        self.image_label = tk.Label(self.root, bg="#000")
        self.image_label.pack(expand=True, fill="both", padx=8, pady=4)

        self.text_label = tk.Label(
            self.root, text="", font=("Segoe UI", 13),
            bg="#111", fg="#eee", wraplength=WINDOW_W - 20, justify="left",
        )
        self.text_label.pack(side="bottom", fill="x", padx=10, pady=6)

        hint = (
            f"{HOTKEY_REFRESH.upper()}=обновить  "
            f"{HOTKEY_NEXT.upper()}=вперёд  "
            f"{HOTKEY_REPEAT.upper()}=повтор  "
            f"{HOTKEY_PREV.upper()}=назад  "
            f"{HOTKEY_RESET.upper()}=сброс  "
            f"{HOTKEY_TOPMOST.upper()}=поверх"
        )
        tk.Label(self.root, text=hint, font=("Segoe UI", 9),
                 bg="#111", fg="#777").pack(side="bottom", fill="x", pady=2)

        # ---- Аудио ----
        pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
        self.sounds = []
        for i in range(len(steps)):
            wav = os.path.join(cache_dir, f"step_{i}.wav")
            try:
                self.sounds.append(pygame.mixer.Sound(wav))
            except Exception as e:
                log(f"Не загрузился звук {wav}: {e}")
                self.sounds.append(None)

        self._register_hotkeys()
        self.root.after(20, self._tick)

    def _register_hotkeys(self):
        try:
            keyboard.add_hotkey(HOTKEY_REFRESH, lambda: self.events.put("refresh"))
            keyboard.add_hotkey(HOTKEY_NEXT,    lambda: self.events.put("next"))
            keyboard.add_hotkey(HOTKEY_REPEAT,  lambda: self.events.put("repeat"))
            keyboard.add_hotkey(HOTKEY_PREV,    lambda: self.events.put("prev"))
            keyboard.add_hotkey(HOTKEY_RESET,   lambda: self.events.put("reset"))
            keyboard.add_hotkey(HOTKEY_TOPMOST, lambda: self.events.put("topmost"))
        except Exception as e:
            log(f"Ошибка регистрации горячих клавиш: {e}")
            log("Попробуйте запустить от имени администратора.")

    def _tick(self):
        try:
            while True:
                item = self.events.get_nowait()
                if isinstance(item, tuple):
                    self._handle_async(item)
                elif item == "refresh":
                    self._start_refresh()
                else:
                    self._handle(item)
        except queue.Empty:
            pass
        self.root.after(15, self._tick)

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
        elif action == "reset":
            self.current = -1
            self._stop_audio()
            self.image_label.config(image="")
            self.current_photo = None
            self.counter.config(text=f"Шаг: -/{len(self.steps)}")
            self.text_label.config(text="")
        elif action == "topmost":
            self.topmost = not self.topmost
            self.root.attributes("-topmost", self.topmost)

    # -------- Обновление стратегии --------
    def _start_refresh(self):
        if self.refreshing:
            log("Обновление уже идёт...")
            return
        self.refreshing = True
        self.counter.config(text="⟳ Обновление стратегии...")
        threading.Thread(target=self._do_refresh, daemon=True).start()

    def _do_refresh(self):
        # pyttsx3/SAPI на Windows требует CoInitialize в фоновом потоке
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

            synthesize(new_steps, self.cache_dir)

            new_sounds = []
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
            photo = ImageTk.PhotoImage(pil)
            self.image_label.config(image=photo)
            self.current_photo = photo
        except Exception as e:
            log(f"Ошибка изображения {path}: {e}")

    def _play(self, idx):
        self._stop_audio()
        snd = self.sounds[idx] if 0 <= idx < len(self.sounds) else None
        if snd is not None:
            snd.play()

    def _stop_audio(self):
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


# ---------- Точка входа ----------

def main():
    log("=== TDS Strategy Player ===")

    strategies = list_strategies()
    if not strategies:
        log("Стратегий не найдено — создаю strategies/Example …")
        ensure_example_strategy()
        strategies = list_strategies()
        if not strategies:
            log("Не удалось создать пример стратегии.")
            sys.exit(1)

    chosen = ask_strategy(strategies)
    if not chosen:
        log("Отменено пользователем.")
        sys.exit(0)

    name, path = chosen
    save_last_strategy(name)

    strategy_file = find_strategy_file(path)
    if not strategy_file:
        log(f"В папке «{name}» нет .txt.")
        sys.exit(1)
    materials_dir = find_materials_dir(path)
    cache_dir     = os.path.join(CACHE_ROOT, name)

    steps = parse_strategy(strategy_file)
    if not steps:
        log(f"Стратегия «{name}» пуста (нет валидных строк).")
        sys.exit(1)

    log(f"Стратегия: {name}  ({len(steps)} шагов)")
    log(f"Файл:      {strategy_file}")
    log(f"Материалы: {materials_dir}")
    log(f"Кэш:       {cache_dir}")

    synthesize(steps, cache_dir)
    StrategyApp(strategy_file, steps, name, materials_dir, cache_dir).run()


if __name__ == "__main__":
    main()