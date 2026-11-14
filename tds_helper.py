"""
TDS Strategy TTS Player
- Читает стратегию голосом, показывает картинку для шага
- Горячие клавиши (глобальные, работают когда фокус в Roblox):
    F6  — следующий шаг
    F7  — повторить текущий
    F8  — предыдущий
    F9  — сброс (в начало)
    F10 — вкл/выкл «поверх всех окон»
"""
import os
import sys
import queue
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
STRATEGY_FILE = "strategy.txt"
IMAGES_DIR    = "images"
CACHE_DIR     = "tts_cache"

HOTKEY_NEXT    = "c"
HOTKEY_REPEAT  = "r"
HOTKEY_PREV    = "y"
HOTKEY_RESET   = "f9"
HOTKEY_TOPMOST = "f10"

TTS_RATE   = 200     # скорость речи (слов/мин)
TTS_VOLUME = 1.5

WINDOW_W, WINDOW_H = 1000, 700
ALWAYS_ON_TOP = True
# ===================================


def log(msg):
    print(msg, flush=True)


def parse_strategy(path):
    """Парсит файл. Формат строки: 'текст | картинка.png' или просто 'текст'."""
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write("# Стратегия для TDS\n")
            f.write("# Формат: текст шага | имя_картинки.png\n")
            f.write("Пример шага без картинки\n")
            f.write("Пример шага с картинкой | example.png\n")
        log(f"Создан шаблон: {path}. Заполните и запустите снова.")
        sys.exit(0)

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


def synthesize(steps):
    """Синтезирует WAV для всех шагов, у которых нет кэша."""
    os.makedirs(CACHE_DIR, exist_ok=True)

    pending = []
    for i, (text, _) in enumerate(steps):
        wav = os.path.join(CACHE_DIR, f"step_{i}.wav")
        if not os.path.exists(wav) or os.path.getsize(wav) == 0:
            pending.append((i, text, wav))

    if not pending:
        log(f"Кэш TTS актуален ({len(steps)} файлов).")
        return

    log(f"Синтез {len(pending)} шагов (один раз, потом быстро)...")
    engine = pyttsx3.init()
    engine.setProperty("rate", TTS_RATE)
    engine.setProperty("volume", TTS_VOLUME)

    for i, text, wav in pending:
        log(f"  [{i + 1}/{len(steps)}] {text[:60]}")
        engine.save_to_file(text, wav)
    engine.runAndWait()
    log("Синтез завершён.")


class StrategyApp:
    def __init__(self, steps):
        self.steps = steps
        self.current = -1
        self.events = queue.Queue()
        self.current_photo = None
        self.topmost = ALWAYS_ON_TOP

        self.root = tk.Tk()
        self.root.title("TDS Strategy")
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
            bg="#111", fg="#eee", wraplength=WINDOW_W - 20,
            justify="left",
        )
        self.text_label.pack(side="bottom", fill="x", padx=10, pady=6)

        hint = (
            f"{HOTKEY_NEXT.upper()}=вперёд  "
            f"{HOTKEY_REPEAT.upper()}=повтор  "
            f"{HOTKEY_PREV.upper()}=назад  "
            f"{HOTKEY_RESET.upper()}=сброс  "
            f"{HOTKEY_TOPMOST.upper()}=поверх окон"
        )
        tk.Label(self.root, text=hint, font=("Segoe UI", 9),
                 bg="#111", fg="#777").pack(side="bottom", fill="x", pady=2)

        # ---- Аудио: низкая задержка, все звуки в памяти ----
        pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
        self.sounds = []
        for i in range(len(steps)):
            wav = os.path.join(CACHE_DIR, f"step_{i}.wav")
            try:
                self.sounds.append(pygame.mixer.Sound(wav))
            except Exception as e:
                log(f"Не загрузился звук {wav}: {e}")
                self.sounds.append(None)

        self._register_hotkeys()
        self.root.after(20, self._tick)

    # -------- Горячие клавиши (глобальные) --------
    def _register_hotkeys(self):
        try:
            keyboard.add_hotkey(HOTKEY_NEXT,    lambda: self.events.put("next"))
            keyboard.add_hotkey(HOTKEY_REPEAT,  lambda: self.events.put("repeat"))
            keyboard.add_hotkey(HOTKEY_PREV,    lambda: self.events.put("prev"))
            keyboard.add_hotkey(HOTKEY_RESET,   lambda: self.events.put("reset"))
            keyboard.add_hotkey(HOTKEY_TOPMOST, lambda: self.events.put("topmost"))
        except Exception as e:
            log(f"Ошибка регистрации горячих клавиш: {e}")
            log("Попробуйте запустить скрипт от имени администратора.")

    def _tick(self):
        try:
            while True:
                self._handle(self.events.get_nowait())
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

    # -------- Отрисовка + звук --------
    def _show_current(self, play):
        text, img = self.steps[self.current]

        # Звук СНАЧАЛА — минимальная задержка
        if play:
            self._play(self.current)

        # Потом визуал
        self.counter.config(text=f"Шаг: {self.current + 1}/{len(self.steps)}")
        self.text_label.config(text=text)
        self._show_image(img)

    def _show_image(self, img):
        if not img:
            self.image_label.config(image="")
            self.current_photo = None
            return
        path = img if os.path.isabs(img) else os.path.join(IMAGES_DIR, img)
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
            self.current_photo = photo  # держим ссылку от GC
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


def main():
    log("=== TDS Strategy Player ===")
    steps = parse_strategy(STRATEGY_FILE)
    if not steps:
        log("Файл стратегии пуст.")
        sys.exit(1)
    log(f"Загружено шагов: {len(steps)}")

    synthesize(steps)

    StrategyApp(steps).run()


if __name__ == "__main__":
    main()