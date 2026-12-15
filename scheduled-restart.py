#!/usr/bin/env python3
"""
Scheduled Restart + Desktop Folder Cleanup (macOS)

- Shows a live countdown popup WARN_MINUTES before the restart time.
- Deletes the Desktop folders you list, then restarts the Mac.
- Runs every day while the script is running.
"""

import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from typing import List

# ====== EDIT THESE SETTINGS ======
RESTART_TIMES = ["09:30", "16:00", "21:00"]   # 3 shifts, 24-hour HH:MM
FOLDERS_TO_DELETE = ["~/RFSAC"]              # "~/RFSAC" = home folder path; a plain name = Desktop folder
PERMANENT_DELETE = True                      # True = delete forever (no Trash), False = move to Trash
WARN_MINUTES = 5                             # popup appears this many minutes before
SOUND_ENABLED = True                         # beep every second near the end of the countdown
SOUND_LAST_SECONDS = 60                      # sound starts N seconds before restart
TEST_NOW = False                             # True = safe popup test (never deletes/restarts)
TEST_SECONDS = 30                            # countdown length for the quick test
DRY_RUN = False                              # LIVE: really deletes and restarts
# =================================

DESKTOP = Path.home() / "Desktop"
LOG_FILE = Path.home() / "scheduled_restart.log"


def log(message):
    """Print and also save to ~/scheduled_restart.log (an app has no Terminal)."""
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {message}"
    print(line)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def get_restart_targets() -> List[datetime]:
    targets: List[datetime] = []
    for t in RESTART_TIMES:
        hour, minute = map(int, t.split(":"))
        targets.append(datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0))
    targets.sort()
    return targets


def play_sound(root):
    """Play a warning sound on Mac, Windows, or fall back to the Tk bell."""
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"])
        elif sys.platform.startswith("win"):
            import winsound

            def _beep():
                try:
                    winsound.Beep(1000, 400)      # 1000 Hz for 0.4 sec (direct beep)
                except (RuntimeError, OSError):
                    winsound.PlaySound("SystemExclamation", winsound.SND_ALIAS)

            threading.Thread(target=_beep, daemon=True).start()
        else:
            root.bell()
    except (OSError, RuntimeError, ImportError, tk.TclError) as e:
        log(f"[sound error] {e}")
        try:
            root.bell()
        except tk.TclError:
            pass


# ---------- Popup design ----------
BG = "#0f172a"        # window background (dark navy)
CARD = "#1e293b"      # card background
TRACK = "#334155"     # progress bar track
TEXT = "#f8fafc"      # main text
MUTED = "#94a3b8"     # secondary text
GREEN, ORANGE, RED = "#22c55e", "#f59e0b", "#ef4444"
WIN_W = 460


def rounded_rect(canvas, x1, y1, x2, y2, r, **kw):
    """Draw a rounded rectangle on a canvas."""
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


def make_button(parent, text, fill, hover, fg, command, outline=None):
    """A rounded, clickable button with a hover effect."""
    w, h = 170, 46
    cv = tk.Canvas(parent, width=w, height=h, bg=CARD, highlightthickness=0, cursor="hand2")
    shape = rounded_rect(cv, 2, 2, w - 2, h - 2, 16, fill=fill,
                         outline=outline or fill, width=2)
    cv.create_text(w // 2, h // 2, text=text, fill=fg, font=("Helvetica", 13, "bold"))
    cv.bind("<Enter>", lambda _e: cv.itemconfig(shape, fill=hover))
    cv.bind("<Leave>", lambda _e: cv.itemconfig(shape, fill=fill))
    cv.bind("<Button-1>", lambda _e: command())
    return cv


def countdown_popup(target):
    """Show a styled live countdown. Returns 'restart' or 'cancel'."""
    result = {"value": "restart"}
    total = max(int((target - datetime.now()).total_seconds()), 1)

    root = tk.Tk()
    root.title("Scheduled Restart")
    root.configure(bg=BG)
    root.attributes("-topmost", True)
    root.resizable(False, False)

    card = tk.Frame(root, bg=CARD)
    card.pack(fill="both", expand=True, padx=16, pady=16)

    tk.Label(card, text="\u26A0", bg=CARD, fg=ORANGE,
             font=("Helvetica", 30)).pack(pady=(14, 0))
    tk.Label(card, text="Scheduled Restart", bg=CARD, fg=TEXT,
             font=("Helvetica", 20, "bold")).pack()
    tk.Label(card, text="Your Mac will restart in", bg=CARD, fg=MUTED,
             font=("Helvetica", 13)).pack(pady=(2, 0))

    timer = tk.Label(card, text="", bg=CARD, fg=GREEN, font=("Helvetica", 46, "bold"))
    timer.pack()

    bar_w = 360
    bar = tk.Canvas(card, width=bar_w, height=12, bg=CARD, highlightthickness=0)
    bar.pack(pady=(0, 8))
    rounded_rect(bar, 0, 0, bar_w, 12, 6, fill=TRACK, outline=TRACK)

    tk.Label(card, text="Please save your work now", bg=CARD, fg=MUTED,
             font=("Helvetica", 12)).pack(pady=(0, 10))

    def finish(value):
        result["value"] = value
        root.destroy()

    buttons = tk.Frame(card, bg=CARD)
    buttons.pack(pady=(4, 22), padx=16)
    make_button(buttons, "Cancel Restart", CARD, "#334155", TEXT,
                lambda: finish("cancel"), outline=MUTED).pack(side="left", padx=6)
    make_button(buttons, "Restart Now", RED, "#dc2626", "#ffffff",
                lambda: finish("restart")).pack(side="left", padx=6)

    def tick():
        remaining = int((target - datetime.now()).total_seconds())
        if remaining <= 0:
            finish("restart")
            return
        colour = GREEN if remaining > 120 else ORANGE if remaining > 60 else RED
        timer.config(text=f"{remaining // 60}:{remaining % 60:02d}", fg=colour)
        bar.delete("fill")            # remove the old progress bar fill
        width = max(int(bar_w * remaining / total), 12)
        rounded_rect(bar, 0, 0, width, 12, 6, fill=colour, outline=colour, tags="fill")
        if SOUND_ENABLED and remaining <= SOUND_LAST_SECONDS:
            play_sound(root)          # beeps every second only in the last minute
        root.after(1000, tick)

    root.update_idletasks()
    win_w = max(root.winfo_reqwidth(), WIN_W)
    win_h = root.winfo_reqheight()
    x = (root.winfo_screenwidth() - win_w) // 2
    y = (root.winfo_screenheight() - win_h) // 3
    root.geometry(f"{win_w}x{win_h}+{x}+{y}")

    tick()
    root.protocol("WM_DELETE_WINDOW", lambda: None)  # block closing via X
    root.mainloop()
    return result["value"]


def resolve_folder(entry):
    """Turn an entry into a full path. A plain name means a folder on the Desktop."""
    entry = entry.strip()
    if not entry:
        return None
    if entry.startswith(("~", "/")):
        path = Path(entry).expanduser()
    elif "/" in entry or ".." in entry:
        return None
    else:
        path = DESKTOP / entry
    path = path.resolve()
    # safety: never delete the home folder, Desktop, root, or anything outside the home folder
    home = Path.home().resolve()
    if path in (home, DESKTOP.resolve(), Path("/")) or home not in path.parents:
        log(f"[blocked] Refusing unsafe path: {path}")
        return None
    return path


def delete_folders():
    for entry in FOLDERS_TO_DELETE:
        path = resolve_folder(entry)
        if path is None:
            continue
        if not path.is_dir():
            log(f"[skip] {path} not found")
            continue
        if DRY_RUN:
            log(f"[DRY RUN] Would delete: {path}")
            continue
        try:
            if PERMANENT_DELETE:
                shutil.rmtree(path)
            else:
                script = f'tell application "Finder" to delete POSIX file "{path}"'
                subprocess.run(["osascript", "-e", script], check=True)
            log(f"Deleted: {path}")
        except (OSError, subprocess.SubprocessError, shutil.Error) as e:
            log(f"Could not delete {path}: {e}")


def restart_mac():
    if DRY_RUN:
        log("[DRY RUN] Would restart the Mac now.")
        return
    # 1) Passwordless restart (needs the one-time sudoers rule, see setup steps)
    result = subprocess.run(["sudo", "-n", "/sbin/shutdown", "-r", "now"],
                            stderr=subprocess.DEVNULL, check=False)
    if result.returncode == 0:
        return
    # 2) Fallback: normal restart (may ask for a password if other users are logged in)
    subprocess.run(["osascript", "-e", 'tell application "System Events" to restart'],
                   check=False)


def run_quick_test():
    """Open the popup right now with a short countdown. Never deletes or restarts."""
    global DRY_RUN  # pylint: disable=global-statement
    DRY_RUN = True
    target = datetime.now() + timedelta(seconds=TEST_SECONDS)
    log(f"QUICK TEST: popup with a {TEST_SECONDS}-second countdown. Nothing will be deleted.")
    if countdown_popup(target) == "restart":
        delete_folders()
        restart_mac()
        log("Quick test finished. Nothing was deleted or restarted.")
    else:
        log("Quick test: restart was cancelled.")


def main():
    if TEST_NOW or "--test" in sys.argv:
        run_quick_test()
        return
    mode = "TEST MODE (dry run)" if DRY_RUN else "LIVE MODE"
    if not DRY_RUN:
        log(f"App started in LIVE mode. Shifts: {', '.join(RESTART_TIMES)}")
    log(f"{mode}. Restarts scheduled daily at {', '.join(RESTART_TIMES)}. Press Ctrl+C to stop.")
    done = set()  # (date, "HH:MM") already handled
    while True:
        now = datetime.now()
        for target in get_restart_targets():
            key = (now.date(), target.strftime("%H:%M"))
            secs_left = (target - now).total_seconds()
            if key not in done and 0 < secs_left <= WARN_MINUTES * 60:
                done.add(key)
                if countdown_popup(target) == "restart":
                    log(f"{key[1]} shift: deleting folders and restarting")
                    delete_folders()
                    restart_mac()
                    if not DRY_RUN:
                        return
                    log("Dry run finished. Nothing was deleted or restarted.")
                else:
                    log(f"The {key[1]} restart was cancelled.")
        time.sleep(15)


if __name__ == "__main__":
    main()
