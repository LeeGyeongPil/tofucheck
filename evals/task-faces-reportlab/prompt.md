---
name: task-faces-reportlab
max_turns: 20
timeout_seconds: 600
---

I print the label `봄 한정 𠮷野家 ② 5㎡ ＡＢ` into a PDF with reportlab, registering a single font with `TTFont` (with `subfontIndex` for a collection) and no fallback. Which fonts in the `fonts/` folder can reportlab use to draw the whole label on their own? List every one of them in `faces.txt` in the current folder, one per line as `<file name> <face number>` (face 0 for a .ttf or .otf file).
