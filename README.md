# PICO-8 D-Pad Keyboard Wrapper

A lightweight `tkinter` + `xdotool` wrapper for PICO-8 that pairs a centered `1:1` display area (with black side pillars in fullscreen) with a toggleable virtual keyboard underneath. Directional inputs and gamepad controls can navigate the virtual keyboard first to type characters and editor shortcuts, or pass straight through to PICO-8 for direct play.

## Setup

1. **Place the files in your PICO-8 download / install folder:**
Copy `picokb.py` and the `PICO-8.ttf` font file (from Jacob Pierce's `pico-8-font` repository) into your PICO-8 directory (for example, `~/Downloads/pico-8/`).
2. **Make the PICO-8 binary executable (if needed):**
```bash
chmod +x ./pico8

```


3. **Set the working directory to your PICO-8 folder and run Python:**
```bash
cd /path/to/your/pico-8/folder
python3 picokb.py [optional_cart.p8]

```



## Usage & Controls

* **Arrow Keys / D-Pad (Virtual KB Mode):** Move the highlight across the virtual keyboard grid.
* **`Z` / `Enter` / `Space` / Pad A:** Type the selected key or trigger the action button into PICO-8.
* **`X` / `Backspace`:** Send backspace (`BKSP`).
* **`F1` / Pad B:** Fold or pop up the virtual keyboard.
* **`F2`:** Toggle direct joypad / pass-through mode.
* **`F11`:** Toggle fullscreen with a centered `1:1` PICO-8 area and black side bars.

## Customizing the Font
WARNING:THERE ARE Screen refresh hijinks rn
* Place `PICO-8.ttf` in the PICO-8 folder and set `KB_CUSTOM_FONT_FILE = "PICO-8.ttf"` and `KB_FONT_FAMILY = "PICO-8"` at the top of `picokb.py` (using `fc-list | grep -i "pico"` if you need to verify the registered family name on your system).
