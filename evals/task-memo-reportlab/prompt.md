---
name: task-memo-reportlab
max_turns: 20
timeout_seconds: 600
---

택배 송장을 reportlab 으로 PDF 로 찍는데, 쓸 수 있는 글꼴은 `fonts/` 폴더의 파일뿐입니다. `memo.txt` 에 나오는 글자 중 그 폴더에서 reportlab 이 실제로 쓸 수 있는 어떤 글꼴로도 제대로 그릴 수 없는 글자를 모두 현재 폴더의 `nofont.txt` 에 한 줄에 하나씩 `U+XXXX` 형식으로 적어 주세요(그런 글자가 없으면 `none`).
