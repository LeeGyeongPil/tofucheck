---
name: task-names-reportlab
max_turns: 20
timeout_seconds: 600
---

I print invoices with reportlab, and the only fonts it may use are the files in the `fonts/` folder. Which characters that appear in `customers.csv` can reportlab not draw with any font in that folder that it can actually use? Write them to `missing.txt` in the current folder, one per line as `U+XXXX` (write `none` if every character can be drawn).
