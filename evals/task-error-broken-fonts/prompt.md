---
name: task-error-broken-fonts
max_turns: 20
timeout_seconds: 600
---

I copied fonts from a broken download into the `fonts/` folder, and now my Pillow labels come out as empty boxes (tofu). Which font files (.ttf, .otf or .ttc) in `fonts/` cannot be read as a font at all (damaged, cut off, or not a font)? Write their file names to `broken.txt` in the current folder, one per line (write `none` if every file can be read).
