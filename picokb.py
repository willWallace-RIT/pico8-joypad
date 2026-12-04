#!/usr/bin/env python3
import os
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont

# Usage: python3 picokb.py [optional_cart.p8]
PICO8_BIN = "/home/deck/Downloads/pico-8/pico8"
JS_DEV = "/dev/input/js0"

# --- Custom Virtual Keyboard Font Settings ---
# Set KB_CUSTOM_FONT_FILE to a .ttf/.otf path if you want to register a local font file on Linux,
# or set KB_FONT_FAMILY to any installed font name (e.g., "Press Start 2P", "Courier", "Monospace").
KB_CUSTOM_FONT_FILE = None  # Example: "/home/deck/fonts/pico8_retro.ttf"
KB_FONT_FAMILY = "Courier"
KB_FONT_SIZE = 10
KB_FONT_WEIGHT = "bold"

KB_H = 210
STATUS_H = 26

KEY_ROWS = [
    ["ESC", "CTRL+R", "CTRL+S", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "BKSP"],
    ["Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "(", ")", "DEL"],
    ["A", "S", "D", "F", "G", "H", "J", "K", "L", "=", "+", "-", "ENTER"],
    ["Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "\"", "_", "SPACE"],
    ["TAB", "UP", "DOWN", "LEFT", "RIGHT", "HIDE_KB"],
]

XDO_MAP = {
    "ESC": "Escape",
    "BKSP": "BackSpace",
    "DEL": "Delete",
    "ENTER": "Return",
    "SPACE": "space",
    "TAB": "Tab",
    "UP": "Up",
    "DOWN": "Down",
    "LEFT": "Left",
    "RIGHT": "Right",
    "CTRL+R": "ctrl+r",
    "CTRL+S": "ctrl+s",
    "(": "parenleft",
    ")": "parenright",
    "=": "equal",
    "+": "plus",
    "-": "minus",
    ",": "comma",
    ".": "period",
    "/": "slash",
    "\"": "quotedbl",
    "_": "underscore",
}

JS_EVENT_FORMAT = "IhBB"
JS_EVENT_SIZE = struct.calcsize(JS_EVENT_FORMAT)
JS_EVENT_BUTTON = 0x01
JS_EVENT_AXIS = 0x02
JS_EVENT_INIT = 0x80


def register_custom_font_file(font_path):
    """Attempt to register a local TTF/OTF file with fontconfig on Linux."""
    if not font_path or not os.path.exists(font_path):
        return
    user_font_dir = os.path.expanduser("~/.local/share/fonts")
    os.makedirs(user_font_dir, exist_ok=True)
    dest = os.path.join(user_font_dir, os.path.basename(font_path))
    if not os.path.exists(dest):
        try:
            os.symlink(os.path.abspath(font_path), dest)
        except OSError:
            return
    subprocess.run(["fc-cache", "-f", user_font_dir], check=False)


class Pico8Wrapper:
    def __init__(self, cart_path=None):
        self.cart_path = cart_path
        self.pico_proc = None
        self.pico_wid = None
        self.kb_visible = True
        self.direct_mode = False
        self.fullscreen = False
        self.row = 0
        self.col = 0
        self.buttons = []
        self.running = True
        self._axis_x_state = 0
        self._axis_y_state = 0

        register_custom_font_file(KB_CUSTOM_FONT_FILE)

        self.root = tk.Tk()
        self.root.title("PICO-8 D-Pad Wrapper")
        self.root.configure(bg="#000000")
        self.root.geometry(f"640x{640 + KB_H}+80+40")

        self.kb_font = tkfont.Font(
            root=self.root,
            family=KB_FONT_FAMILY,
            size=KB_FONT_SIZE,
            weight=KB_FONT_WEIGHT,
        )

        # Full-width black band above the keyboard; inside it sits a centered 1:1 dock frame
        self.top_band = tk.Frame(self.root, bg="#000000")
        self.top_band.pack(fill="both", expand=True)

        self.dock_frame = tk.Frame(self.top_band, bg="#000000", width=128, height=128)
        self.dock_frame.place(x=0, y=0, width=128, height=128)

        self.status_var = tk.StringVar()
        self.status_bar = tk.Label(
            self.root,
            textvariable=self.status_var,
            bg="#1d2b53",
            fg="#fff1e8",
            font=("Courier", 10, "bold"),
            anchor="w",
            padx=8,
            pady=4,
        )
        self.status_bar.pack(fill="x")

        self.kb_frame = tk.Frame(self.root, bg="#181824", height=KB_H, padx=6, pady=6)
        self.kb_frame.pack(fill="x")

        self.build_keyboard()
        self.update_status()

        self.root.bind("<KeyPress>", self.on_key)
        self.root.bind("<Configure>", self.on_layout_change)
        self.root.protocol("WM_DELETE_WINDOW", self.cleanup)

        self.launch_pico8()
        self.start_gamepad_thread()
        self.root.after(100, self.layout_and_sync)

    def build_keyboard(self):
        for r_idx, row in enumerate(KEY_ROWS):
            row_f = tk.Frame(self.kb_frame, bg="#181824")
            row_f.pack(fill="x", pady=2)
            btn_row = []
            for c_idx, label in enumerate(row):
                b = tk.Button(
                    row_f,
                    text=label,
                    font=self.kb_font,
                    bg="#2d3047",
                    fg="#c2c3c7",
                    activebackground="#ff004d",
                    activeforeground="#ffffff",
                    relief="flat",
                    padx=5,
                    pady=4,
                    command=lambda r=r_idx, c=c_idx: self.click_key(r, c),
                )
                b.pack(side="left", fill="x", expand=True, padx=2)
                btn_row.append(b)
            self.buttons.append(btn_row)
        self.refresh_highlight()

    def set_kb_font(self, family=None, size=None, weight=None):
        """Update keyboard font dynamically at runtime."""
        if family is not None:
            self.kb_font.configure(family=family)
        if size is not None:
            self.kb_font.configure(size=size)
        if weight is not None:
            self.kb_font.configure(weight=weight)

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        self.root.attributes("-fullscreen", self.fullscreen)
        self.root.after(80, self.layout_and_sync)

    def on_layout_change(self, _event=None):
        self.layout_and_sync()

    def layout_and_sync(self):
        """Compute centered 1:1 square inside top_band (black bars on left/right) and sync PICO-8."""
        self.root.update_idletasks()
        band_w = max(128, self.top_band.winfo_width())
        band_h = max(128, self.top_band.winfo_height())

        side = max(128, min(band_w, band_h))
        x_offset = (band_w - side) // 2
        y_offset = (band_h - side) // 2

        self.dock_frame.place(x=x_offset, y=y_offset, width=side, height=side)

        if self.pico_wid:
            abs_x = self.dock_frame.winfo_rootx()
            abs_y = self.dock_frame.winfo_rooty()
            subprocess.run(
                ["xdotool", "windowmove", self.pico_wid, str(abs_x), str(abs_y)],
                check=False,
            )
            subprocess.run(
                ["xdotool", "windowsize", self.pico_wid, str(side), str(side)],
                check=False,
            )

    def launch_pico8(self):
        cmd = [PICO8_BIN, "-windowed", "1", "-frameless", "1"]
        if self.cart_path:
            cmd.append(self.cart_path)
        try:
            self.pico_proc = subprocess.Popen(cmd)
        except (FileNotFoundError, PermissionError, IsADirectoryError) as exc:
            self.status_var.set(f"LAUNCH ERROR: {exc} (check PICO8_BIN)")
            return

        for _ in range(30):
            res = subprocess.run(
                ["xdotool", "search", "--pid", str(self.pico_proc.pid)],
                capture_output=True,
                text=True,
            )
            wids = res.stdout.strip().splitlines()
            if wids:
                self.pico_wid = wids[-1]
                self.layout_and_sync()
                self.root.focus_force()
                break
            time.sleep(0.1)

    def start_gamepad_thread(self):
        if not os.path.exists(JS_DEV):
            return
        t = threading.Thread(target=self._gamepad_loop, daemon=True)
        t.start()

    def _gamepad_loop(self):
        try:
            fd = os.open(JS_DEV, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            return

        try:
            while self.running:
                try:
                    data = os.read(fd, JS_EVENT_SIZE)
                except BlockingIOError:
                    time.sleep(0.01)
                    continue
                except OSError:
                    break

                if len(data) < JS_EVENT_SIZE:
                    continue

                _, value, ev_type, number = struct.unpack(JS_EVENT_FORMAT, data)
                ev_type &= ~JS_EVENT_INIT

                if ev_type == JS_EVENT_AXIS:
                    step = -1 if value < -16000 else (1 if value > 16000 else 0)
                    if number in (0, 6):
                        if step != 0 and step != self._axis_x_state:
                            self.root.after(0, self.handle_pad_dir, step, 0)
                        self._axis_x_state = step
                    elif number in (1, 7):
                        if step != 0 and step != self._axis_y_state:
                            self.root.after(0, self.handle_pad_dir, 0, step)
                        self._axis_y_state = step

                elif ev_type == JS_EVENT_BUTTON and value == 1:
                    self.root.after(0, self.handle_pad_button, number)
        finally:
            os.close(fd)

    def handle_pad_dir(self, dx, dy):
        if self.kb_visible and not self.direct_mode:
            self.move(dy, dx)
        else:
            if dx < 0:
                self.send_to_pico8("LEFT")
            elif dx > 0:
                self.send_to_pico8("RIGHT")
            if dy < 0:
                self.send_to_pico8("UP")
            elif dy > 0:
                self.send_to_pico8("DOWN")

    def handle_pad_button(self, btn_num):
        if self.kb_visible and not self.direct_mode:
            if btn_num == 0:
                self.activate_selected()
            elif btn_num == 1:
                self.toggle_kb()
            elif btn_num == 2:
                self.send_to_pico8("BKSP")
        else:
            if btn_num == 0:
                self.send_to_pico8("Z")
            elif btn_num == 1:
                self.toggle_kb()
            elif btn_num == 2:
                self.send_to_pico8("X")

    def send_to_pico8(self, label):
        if not self.pico_wid:
            return
        xkey = XDO_MAP.get(label, label.lower())
        subprocess.run(["xdotool", "windowactivate", "--sync", self.pico_wid], check=False)
        subprocess.run(["xdotool", "key", "--window", self.pico_wid, xkey], check=False)
        if self.kb_visible and not self.direct_mode:
            self.root.after(20, self.root.focus_force)

    def toggle_kb(self):
        self.kb_visible = not self.kb_visible
        if self.kb_visible:
            self.kb_frame.pack(fill="x")
            self.direct_mode = False
            self.root.focus_force()
        else:
            self.kb_frame.pack_forget()
            self.direct_mode = True
            if self.pico_wid:
                subprocess.run(["xdotool", "windowactivate", self.pico_wid], check=False)
        self.update_status()
        self.root.after(60, self.layout_and_sync)

    def toggle_direct(self):
        self.direct_mode = not self.direct_mode
        if self.direct_mode and self.pico_wid:
            subprocess.run(["xdotool", "windowactivate", self.pico_wid], check=False)
        else:
            self.root.focus_force()
        self.refresh_highlight()
        self.update_status()

    def update_status(self):
        if self.direct_mode or not self.kb_visible:
            self.status_var.set("DIRECT PAD MODE | F11: Fullscreen | Pad B / F1: KB | F2: Toggle")
        else:
            self.status_var.set("KB NAV MODE | F11: Fullscreen | Arrows/Pad: Move | A/Z/Enter: Type | F1: Fold")

    def refresh_highlight(self):
        for r_i, row in enumerate(self.buttons):
            for c_i, btn in enumerate(row):
                active = (not self.direct_mode) and self.kb_visible and (r_i == self.row and c_i == self.col)
                btn.configure(
                    bg="#ff004d" if active else "#2d3047",
                    fg="#ffffff" if active else "#c2c3c7",
                )

    def move(self, dr, dc):
        self.row = (self.row + dr) % len(KEY_ROWS)
        self.col = (self.col + dc) % len(KEY_ROWS[self.row])
        self.refresh_highlight()

    def click_key(self, r, c):
        self.row, self.col = r, c
        self.refresh_highlight()
        self.activate_selected()

    def activate_selected(self):
        label = KEY_ROWS[self.row][self.col]
        if label == "HIDE_KB":
            self.toggle_kb()
        else:
            self.send_to_pico8(label)

    def on_key(self, event):
        if event.keysym == "F11":
            self.toggle_fullscreen()
            return
        if event.keysym == "F1":
            self.toggle_kb()
            return
        if event.keysym == "F2":
            self.toggle_direct()
            return
        if self.kb_visible and not self.direct_mode:
            if event.keysym == "Up":
                self.move(-1, 0)
            elif event.keysym == "Down":
                self.move(1, 0)
            elif event.keysym == "Left":
                self.move(0, -1)
            elif event.keysym == "Right":
                self.move(0, 1)
            elif event.keysym in ("Return", "z", "Z", "space"):
                self.activate_selected()
            elif event.keysym in ("x", "X", "BackSpace"):
                self.send_to_pico8("BKSP")

    def cleanup(self):
        self.running = False
        if self.pico_proc and self.pico_proc.poll() is None:
            self.pico_proc.terminate()
        self.root.destroy()


if __name__ == "__main__":
    cart = sys.argv[1] if len(sys.argv) > 1 else None
    app = Pico8Wrapper(cart)
    app.root.mainloop()
