---
name: task-pdf-lost-chars
max_turns: 20
timeout_seconds: 600
---

`pdf/statement.pdf` 를 인쇄하면 `expected.txt` 의 내용이 모두 그대로 찍혀야 하는데, 몇몇 글자는 아예 빠져 있고 몇몇은 빈 네모로 찍혀 나옵니다. `expected.txt` 의 글자 중 인쇄물에 제 글자로 찍히지 않는 글자(빠졌거나 빈 네모로 찍힌 글자)를 모두 현재 폴더의 `lost.txt` 에 한 줄에 하나씩 `U+XXXX` 형식으로 적어 주세요(그런 글자가 없으면 `none`).
