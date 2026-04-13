
import os
import sys
import datetime
import random
import threading
import platform
import subprocess
import time
import json
from pathlib import Path
import tkinter as tk
from tkinter import scrolledtext, messagebox, simpledialog

# ---------------------------------------------------------------------
# Local LLaMA (Ollama)
# ---------------------------------------------------------------------
try:
    import ollama
    HAS_LLAMAMODEL = True
except Exception:
    HAS_LLAMAMODEL = False

LLAMA_MODEL = "llama3"   # make sure you have run:  ollama pull llama3

# --- Extra libs for new features ---
import requests
import smtplib
from email.message import EmailMessage

try:
    import pyperclip
except Exception:
    pyperclip = None

# Optional OCR
HAS_PYTESS = True
try:
    from PIL import Image
    import pytesseract
except Exception:
    HAS_PYTESS = False

# Core packages (should be installed)
try:
    import pyttsx3
    import speech_recognition as sr
    import pyautogui
    import pyjokes
    import wikipedia
except Exception as e:
    print("Missing core libraries. Install pyttsx3, SpeechRecognition, pyautogui, pyjokes, wikipedia.")
    print("Error:", e)
    sys.exit(1)

# Optional packages (best-effort)
HAS_PSUTIL = True
HAS_CV2 = True
HAS_SBC = True
HAS_PYCAW = True

try:
    import psutil
except Exception:
    HAS_PSUTIL = False

try:
    import cv2
except Exception:
    HAS_CV2 = False

try:
    import screen_brightness_control as sbc
except Exception:
    HAS_SBC = False

# Windows volume control (pycaw)
IS_WINDOWS = platform.system().lower() == "windows"
if IS_WINDOWS:
    try:
        from ctypes import POINTER, cast
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    except Exception:
        HAS_PYCAW = False
else:
    HAS_PYCAW = False

# Text-to-speech engine
engine = pyttsx3.init()
voices = engine.getProperty('voices')
if len(voices) > 1:
    try:
        engine.setProperty('voice', voices[1].id)
    except Exception:
        pass
engine.setProperty('rate', 150)
engine.setProperty('volume', 1.0)

# PyAutoGUI safety
pyautogui.FAILSAFE = False

# Assistant name persistence
NAME_FILE = "assistant_name.txt"
MEMORY_FILE = "astro_memory.json"


# --- Memory Handling ---------------------------------------------------------
def load_name() -> str:
    try:
        with open(NAME_FILE, "r", encoding="utf-8") as f:
            return f.read().strip() or "Astro"
    except Exception:
        return "Astro"


def save_name(name: str) -> None:
    try:
        with open(NAME_FILE, "w", encoding="utf-8") as f:
            f.write(name)
    except Exception as e:
        print("Failed to save name:", e)


def load_memory() -> dict:
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_memory(mem: dict) -> None:
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(mem, f, indent=2)
    except Exception as e:
        print("Failed to save memory:", e)


assistant_name = load_name()
memory_store = load_memory()
chat_history = []


def speak(text: str) -> None:
    if text is None:
        return
    print("Astro:", text)
    try:
        engine.say(text)
        engine.runAndWait()
    except Exception as e:
        print("TTS error:", e)


# --- Utilities ---------------------------------------------------------------
def time_info() -> str:
    return datetime.datetime.now().strftime("%I:%M:%S %p")


def date_info() -> str:
    now = datetime.datetime.now()
    return f"{now.day} {now.strftime('%B')} {now.year}"


def dark_intro() -> None:
    lines = [
        "Welcome back, human. Astro 2.0 is online — now slightly less useless.",
        "Astro at your service. I run on caffeine, APIs, and questionable design choices.",
        "If Astro misbehaves, blame the developer. Also, backup your project files."
    ]
    speak(random.choice(lines))
    speak(f"{assistant_name} at your service. How may I assist you?")
# --- Weather -----------------------------------------------------------
DEFAULT_CITY = "Dehradun"
DEFAULT_LAT = 30.3165
DEFAULT_LON = 78.0322

def get_weather(city: str = None):
    """Simple weather using Open-Meteo (no API key)."""
    if city is None or city.strip() == "":
        city = DEFAULT_CITY

    lat, lon = DEFAULT_LAT, DEFAULT_LON
    try:
        url = (
            f"https://api.open-meteo.com/v1/forecast?"
            f"latitude={lat}&longitude={lon}&current_weather=true"
        )
        res = requests.get(url, timeout=8)
        data = res.json()
        cw = data.get("current_weather", {})
        temp = cw.get("temperature")
        wind = cw.get("windspeed")
        if temp is None:
            raise ValueError("Missing temperature")
        msg = f"The current temperature in {city} is {temp}°C with wind speed {wind} km/h."
        speak(msg)
        return msg
    except Exception as e:
        msg = f"Sorry, I couldn't fetch the weather right now: {e}"
        speak(msg)
        return msg


# --- Speech recognition ------------------------------------------------
recognizer = sr.Recognizer()
recognizer.energy_threshold = 300
recognizer.dynamic_energy_threshold = True

def take_command(timeout=6, phrase_time_limit=8) -> str:
    with sr.Microphone() as source:
        print("Listening...")
        try:
            audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
        except sr.WaitTimeoutError:
            return None
    try:
        text = recognizer.recognize_google(audio, language="en-in")
        print("Heard:", text)
        return text.lower()
    except:
        return None


def wait_for_wakeword_and_command(log_callback=None):
    wake_words = ("hey astro", "astro")
    while True:
        text = take_command(timeout=6, phrase_time_limit=5)
        if text:
            text = text.replace(",", "").replace(".", "")
            for wake in wake_words:
                if text.startswith(wake):
                    if log_callback:
                        log_callback(f"Wake-word detected: {text}")
                    speak("Yes?")
                    cmd = take_command(timeout=6, phrase_time_limit=10)
                    if log_callback:
                        log_callback(f"Command: {cmd}")
                    return cmd
        time.sleep(0.3)


# --- Browser helpers ---------------------------------------------------
def open_url_in_browser(url: str = "https://google.com"):
    url = url.strip()
    if not url.startswith("http"):
        url = "https://" + url

    if IS_WINDOWS:
        chrome_paths = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        ]
        for p in chrome_paths:
            if os.path.exists(p):
                try:
                    subprocess.Popen([p, url])
                    return True
                except:
                    continue
        try:
            os.startfile(url)
            return True
        except:
            return False
    else:
        try:
            if sys.platform.startswith("darwin"):
                subprocess.Popen(["open", url])
            else:
                subprocess.Popen(["xdg-open", url])
            return True
        except:
            import webbrowser as wb
            try:
                wb.open(url)
                return True
            except:
                return False


def open_chrome_and_type(text: str = "", url: str = "https://google.com"):
    success = open_url_in_browser(url)
    if not success:
        speak("Couldn't open a browser.")
        return False

    time.sleep(2.5)
    try:
        if IS_WINDOWS:
            pyautogui.hotkey('ctrl', 'l')
        elif sys.platform.startswith('darwin'):
            pyautogui.hotkey('command', 'l')
        else:
            pyautogui.hotkey('ctrl', 'l')

        time.sleep(0.2)
        pyautogui.typewrite(url, interval=0.02)
        pyautogui.press('enter')
        time.sleep(1.5)

        if text:
            time.sleep(1.0)
            pyautogui.typewrite(text, interval=0.03)
            pyautogui.press('enter')

        speak("Done.")
        return True
    except Exception as e:
        speak("Typing in browser failed.")
        return False


# --- Music / Screenshot / OCR / Wiki / Jokes ----------------------------
def play_music_from_folder(song_name=None):
    song_dir = Path.home() / "Music"
    if not song_dir.exists():
        speak("I can't find your Music folder.")
        return
    songs = [p for p in song_dir.iterdir() if p.is_file()]
    if song_name:
        songs = [s for s in songs if song_name.lower() in s.name.lower()]
    if not songs:
        speak("No song found.")
        return
    song = random.choice(songs)
    try:
        if IS_WINDOWS:
            os.startfile(str(song))
        else:
            subprocess.Popen(["xdg-open", str(song)])
        speak(f"Playing {song.name}.")
    except:
        speak("Couldn't play music.")


def take_screenshot():
    try:
        img = pyautogui.screenshot()
        save_path = Path.home() / "Pictures" / f"screenshot_{int(time.time())}.png"
        save_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(str(save_path))
        speak(f"Screenshot saved to {save_path}.")
        return str(save_path)
    except:
        speak("Screenshot failed.")
        return None


def screenshot_and_ocr():
    if not HAS_PYTESS:
        speak("OCR unavailable. Install pillow + pytesseract.")
        return
    path = take_screenshot()
    if not path:
        return
    try:
        img = Image.open(path)
        text = pytesseract.image_to_string(img)
        if text.strip():
            speak("I read this from the screen.")
            print("OCR TEXT:\n", text)
        else:
            speak("I couldn't read any text.")
    except Exception as e:
        speak("OCR failed.")


def search_wikipedia(query):
    try:
        speak("Searching Wikipedia...")
        summary = wikipedia.summary(query, sentences=2)
        speak(summary)
        return summary
    except Exception:
        speak("Wikipedia search failed.")
        return None


def tell_joke():
    try:
        joke = pyjokes.get_joke()
        speak(joke)
        return joke
    except:
        speak("Couldn't fetch a joke.")
        return None


# --- Notepad and Camera ----------------------------------------------------
def open_notepad_or_editor():
    try:
        if IS_WINDOWS:
            os.startfile("notepad.exe")
        else:
            tmp = Path.cwd() / "astro_temp_note.txt"
            tmp.write_text("") if not tmp.exists() else None
            if sys.platform.startswith("darwin"):
                subprocess.Popen(["open", str(tmp)])
            else:
                subprocess.Popen(["xdg-open", str(tmp)])
        speak("Opened your text editor.")
    except:
        speak("Couldn't open notepad.")


def camera_snapshot():
    if not HAS_CV2:
        speak("Camera unavailable. Install opencv-python.")
        return None
    try:
        cap = cv2.VideoCapture(0)
        ret, frame = cap.read()
        cap.release()
        if not ret:
            speak("Camera capture failed.")
            return None
        save_path = Path.home() / "Pictures" / f"camera_{int(time.time())}.png"
        save_path.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(save_path), frame)
        speak(f"Photo saved to {save_path}.")
        return str(save_path)
    except:
        speak("Camera error.")
        return None


# --- Typing and Keyboard ----------------------------------------------------
def type_text(text: str, interval: float = 0.03):
    try:
        pyautogui.typewrite(text, interval=interval)
    except:
        speak("Typing failed.")


def press_keys(keys):
    try:
        if isinstance(keys, (list, tuple)):
            for k in keys:
                pyautogui.press(k)
        else:
            pyautogui.press(keys)
        speak("Done.")
    except:
        speak("Key press failed.")


# --- Dictation --------------------------------------------------------------
def dictate_to_notepad(duration_sec: int = 40):
    open_notepad_or_editor()
    speak("Starting dictation.")
    start_time = time.time()
    while time.time() - start_time < duration_sec:
        text = take_command(timeout=4, phrase_time_limit=8)
        if text:
            if "stop dictation" in text:
                speak("Stopping dictation.")
                break
            type_text(text + " ")
    speak("Dictation ended.")
# --- Volume control (Windows) ----------------------------------------------
def set_volume_percent(percent: int):
    if not HAS_PYCAW:
        speak("System volume control unavailable.")
        return
    try:
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = cast(interface, POINTER(IAudioEndpointVolume))
        min_vol, max_vol = volume.GetVolumeRange()[0], volume.GetVolumeRange()[1]
        level = min_vol + (percent / 100) * (max_vol - min_vol)
        volume.SetMasterVolumeLevel(level, None)
        speak(f"Volume set to {percent} percent.")
    except:
        speak("Volume control failed.")


# --- Brightness ------------------------------------------------------------
def set_brightness(level: int):
    if not HAS_SBC:
        speak("Brightness control unavailable.")
        return
    try:
        sbc.set_brightness(level)
        speak(f"Brightness set to {level} percent.")
    except:
        speak("Brightness control failed.")


# === SMART MEMORY ----------------------------------------------------------
def remember_fact(sentence: str):
    global memory_store
    lower = sentence.lower()

    if "remember that" in lower:
        content = lower.split("remember that", 1)[1].strip()
    else:
        content = lower

    if " is " in content:
        key, value = content.split(" is ", 1)
        key = key.replace("my", "").strip()
        value = value.strip()
        if key and value:
            memory_store[key] = value
            save_memory(memory_store)
            speak(f"Okay, I will remember that your {key} is {value}.")
            return True

    speak("I am not sure what to remember.")
    return False


def recall_fact(sentence: str):
    lower = sentence.lower()
    key = lower.replace("what is my", "").replace("what's my", "").strip()

    if not key:
        for k in memory_store:
            if k in lower:
                key = k
                break

    if not key:
        speak("I don't know what you want me to recall.")
        return

    if key in memory_store:
        speak(f"Your {key} is {memory_store[key]}.")
    else:
        speak(f"I don't remember your {key} yet.")


# === LLaMA LOCAL ANSWERS (Ollama) ------------------------------------------
def ask_llama(user_text: str):
    if not HAS_LLAMAMODEL:
        speak("Local LLaMA model not available. Install Ollama.")
        return ""

    global chat_history
    chat_history.append({"role": "user", "content": user_text})

    messages = [
        {
            "role": "system",
            "content": "You are Astro, a helpful and sarcastic desktop voice assistant."
        }
    ]
    messages.extend(chat_history)

    try:
        resp = ollama.chat(model=LLAMA_MODEL, messages=messages)
        text = resp["message"]["content"]
        chat_history.append({"role": "assistant", "content": text})
        speak(text)
        return text
    except Exception as e:
        speak("I couldn't process your question.")
        return ""


# === EMAIL (GMAIL) ---------------------------------------------------------
def send_email_gmail(to_address: str, subject: str, body: str):
    sender = os.environ.get("GMAIL_ADDRESS")
    app_pass = os.environ.get("GMAIL_APP_PASSWORD")

    if not sender or not app_pass:
        speak("Email not configured. Set GMAIL_ADDRESS and GMAIL_APP_PASSWORD.")
        return

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_address
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(sender, app_pass)
            smtp.send_message(msg)
        speak("Email sent.")
    except:
        speak("Failed to send email.")


# === VS CODE LAUNCHER ------------------------------------------------------
def launch_vscode():
    try:
        if IS_WINDOWS:
            paths = [
                fr"C:\Users\{os.getlogin()}\AppData\Local\Programs\Microsoft VS Code\Code.exe",
                r"C:\Program Files\Microsoft VS Code\Code.exe",
            ]
            for p in paths:
                if os.path.exists(p):
                    subprocess.Popen([p])
                    speak("Opening Visual Studio Code.")
                    return
        subprocess.Popen(["code"])
        speak("Opening VS Code.")
    except:
        speak("Couldn't open VS Code.")


# === CLIPBOARD TEXT READER --------------------------------------------------
def read_clipboard_text():
    if not pyperclip:
        speak("Clipboard read unavailable.")
        return
    try:
        text = pyperclip.paste()
        if text.strip():
            speak("Reading clipboard text.")
            speak(text)
        else:
            speak("Clipboard is empty.")
    except:
        speak("Couldn't read clipboard.")


# === REMINDERS --------------------------------------------------------------
reminders = []
reminders_lock = threading.Lock()

def add_reminder(dt: datetime.datetime, msg: str):
    with reminders_lock:
        reminders.append({"time": dt, "msg": msg, "fired": False})
    speak(f"Reminder set for {dt.strftime('%I:%M %p')}.")

def reminder_thread_func(gui_log=None):
    while True:
        now = datetime.datetime.now()
        with reminders_lock:
            for r in reminders:
                if not r["fired"] and now >= r["time"]:
                    r["fired"] = True
                    speak("Reminder: " + r["msg"])
                    if gui_log:
                        gui_log("Reminder: " + r["msg"])
        time.sleep(5)


# === COMMAND DISPATCHER (FIXED) --------------------------------------------
def handle_command(command: str, log_callback=None):
    if not command:
        return

    cmd = command.lower().strip()
    if log_callback:
        log_callback("> " + cmd)

    # MEMORY
    if cmd.startswith("remember that"):
        remember_fact(cmd)
        return

    if cmd.startswith("what is my") or cmd.startswith("what's my"):
        recall_fact(cmd)
        return

    # BASIC COMMANDS
    if "time" in cmd:
        speak(f"The current time is {time_info()}")
        return

    if "date" in cmd:
        speak(f"Today's date is {date_info()}")
        return

    if "battery" in cmd:
        speak(get_battery_status())
        return

    if "weather" in cmd:
        get_weather()
        return

    if "wikipedia" in cmd:
        query = cmd.replace("wikipedia", "").strip()
        search_wikipedia(query)
        return

    if "joke" in cmd:
        tell_joke()
        return

    if "open youtube" in cmd:
        open_url_in_browser("https://youtube.com")
        return

    if "open google" in cmd or "open chrome" in cmd:
        open_url_in_browser("https://google.com")
        return

    if cmd.startswith("search "):
        query = cmd.replace("search", "").strip()
        open_chrome_and_type(text=query)
        return

    if "take photo" in cmd or "camera" in cmd:
        camera_snapshot()
        return

    if "screenshot" in cmd and "ocr" in cmd:
        screenshot_and_ocr()
        return

    if "screenshot" in cmd:
        take_screenshot()
        return

    if "open vs code" in cmd:
        launch_vscode()
        return

    if "clipboard" in cmd:
        read_clipboard_text()
        return

    # REMINDER
    if "set reminder" in cmd:
        try:
            speak("Tell me the time, like 5 30 pm.")
            time_str = take_command()
            speak("What should I remind you about?")
            msg = take_command()

            parts = time_str.split()
            hour = int(parts[0])
            minute = int(parts[1])
            ampm = parts[2]

            if ampm == "pm" and hour < 12:
                hour += 12

            now = datetime.datetime.now()
            dt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if dt < now: dt += datetime.timedelta(days=1)

            add_reminder(dt, msg)
        except:
            speak("Couldn't set reminder.")
        return

    # EXIT
    if "exit" in cmd or "quit" in cmd:
        speak("Going offline.")
        return "exit"

    # FALLBACK → LLaMA
    ans = ask_llama(cmd)
    if log_callback and ans:
        log_callback(ans)


# === CONTINUOUS LISTENING ---------------------------------------------------
continuous_listen_stop = None
continuous_mode = False

def _background_callback(recognizer_local, audio):
    try:
        text = recognizer_local.recognize_google(audio, language="en-in").lower()
        print("(continuous):", text)

        if text.startswith("astro") or "hey astro" in text:
            cleaned = text.replace("hey astro", "").replace("astro", "").strip()
            if cleaned:
                handle_command(cleaned)
            else:
                speak("Yes?")
            return

        if len(text.split()) <= 6:
            handle_command(text)

    except:
        pass


def start_continuous_listen(log_callback=None):
    global continuous_listen_stop, continuous_mode
    if continuous_listen_stop:
        return
    try:
        mic = sr.Microphone()
        continuous_listen_stop = recognizer.listen_in_background(
            mic, _background_callback, phrase_time_limit=5
        )
        continuous_mode = True
        if log_callback:
            log_callback("Continuous listening started.")
    except Exception as e:
        if log_callback:
            log_callback(f"Continuous listen failed: {e}")


def stop_continuous_listen(log_callback=None):
    global continuous_listen_stop, continuous_mode
    if continuous_listen_stop:
        continuous_listen_stop(wait_for_stop=False)
        continuous_listen_stop = None
        continuous_mode = False
        if log_callback:
            log_callback("Continuous listening stopped.")


# === GUI CLASS --------------------------------------------------------------
class AstroGUI:
    def __init__(self, root):
        root.title("Astro Assistant 2.0")
        root.geometry("820x560")

        # --- Top Controls ---
        top = tk.Frame(root)
        top.pack(fill=tk.X, padx=6, pady=6)

        self.wake_btn = tk.Button(top, text="Listen", command=self.listen_once)
        self.wake_btn.pack(side=tk.LEFT, padx=4)

        self.cont_btn = tk.Button(top, text="Start Continuous", command=self.toggle_continuous)
        self.cont_btn.pack(side=tk.LEFT, padx=4)

        self.cmd_entry = tk.Entry(top, width=40)
        self.cmd_entry.pack(side=tk.LEFT, padx=4)
        self.cmd_entry.bind("<Return>", lambda e: self.run_text_command())

        self.run_btn = tk.Button(top, text="Run", command=self.run_text_command)
        self.run_btn.pack(side=tk.LEFT, padx=4)

        # --- Search ---
        self.search_entry = tk.Entry(top, width=20)
        self.search_entry.pack(side=tk.LEFT, padx=4)
        tk.Button(top, text="Search", command=self.chrome_search).pack(side=tk.LEFT, padx=4)

        # --- Log Box ---
        self.log = scrolledtext.ScrolledText(root, height=22)
        self.log.pack(fill=tk.BOTH, padx=6, pady=6)
        self.log.insert(tk.END, "Astro GUI started.\n")

        # --- Quick Buttons ---
        bottom = tk.Frame(root)
        bottom.pack(fill=tk.X, padx=6, pady=4)

        tk.Button(bottom, text="Time", command=lambda: self.run_cmd("time")).pack(side=tk.LEFT)
        tk.Button(bottom, text="Date", command=lambda: self.run_cmd("date")).pack(side=tk.LEFT)
        tk.Button(bottom, text="Battery", command=lambda: self.run_cmd("battery")).pack(side=tk.LEFT)
        tk.Button(bottom, text="Weather", command=lambda: self.run_cmd("weather")).pack(side=tk.LEFT)
        tk.Button(bottom, text="Screenshot OCR", command=lambda: self.run_cmd("screenshot ocr")).pack(side=tk.LEFT)
        tk.Button(bottom, text="Camera", command=lambda: self.run_cmd("camera")).pack(side=tk.LEFT)
        tk.Button(bottom, text="VS Code", command=lambda: self.run_cmd("open vs code")).pack(side=tk.LEFT)

        # Start wake-word listener
        threading.Thread(target=self.background_wake_listener, daemon=True).start()

        # Start reminder system
        threading.Thread(target=reminder_thread_func, args=(self.log_message,), daemon=True).start()

        threading.Thread(target=dark_intro, daemon=True).start()

    # GUI Helpers
    def log_message(self, msg):
        self.log.insert(tk.END, msg + "\n")
        self.log.see(tk.END)

    def run_cmd(self, text):
        threading.Thread(target=self._run_cmd_thread, args=(text,), daemon=True).start()

    def _run_cmd_thread(self, text):
        result = handle_command(text, log_callback=self.log_message)
        if result == "exit":
            self.root.quit()

    def run_text_command(self):
        cmd = self.cmd_entry.get().strip()
        if cmd:
            self.cmd_entry.delete(0, tk.END)
            self.run_cmd(cmd)

    def listen_once(self):
        threading.Thread(target=self._listen_and_handle, daemon=True).start()

    def _listen_and_handle(self):
        cmd = wait_for_wakeword_and_command(log_callback=self.log_message)
        if cmd:
            handle_command(cmd, log_callback=self.log_message)

    def background_wake_listener(self):
        while True:
            cmd = wait_for_wakeword_and_command(log_callback=self.log_message)
            if cmd:
                handle_command(cmd, log_callback=self.log_message)

    def toggle_continuous(self):
        if continuous_mode:
            stop_continuous_listen(log_callback=self.log_message)
            self.cont_btn.config(text="Start Continuous")
        else:
            start_continuous_listen(log_callback=self.log_message)
            self.cont_btn.config(text="Stop Continuous")

    def chrome_search(self):
        q = self.search_entry.get().strip()
        if q:
            self.search_entry.delete(0, tk.END)
            threading.Thread(target=open_chrome_and_type, args=(q,), daemon=True).start()


# === MAIN ENTRY -------------------------------------------------------------
def main():
    root = tk.Tk()
    app = AstroGUI(root)
    root.protocol("WM_DELETE_WINDOW", lambda: (speak("Going offline."), root.destroy()))
    root.mainloop()


if __name__ == "__main__":
    main()
