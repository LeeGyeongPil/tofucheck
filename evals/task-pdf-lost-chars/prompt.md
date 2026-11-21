---
name: task-pdf-lost-chars
max_turns: 20
timeout_seconds: 600
---

`pdf/statement.pdf` 에는 `expected.txt` 의 내용이 모두 들어 있어야 하는데 일부 글자가 사라졌습니다. `expected.txt` 의 글자 중 PDF 텍스트 어디에도 없는 글자를 현재 폴더의 `lost.txt` 에 한 줄에 하나씩 `U+XXXX` 형식으로 적어 주세요(사라진 글자가 없으면 `none`).
