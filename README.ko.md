# tofucheck

[English](README.md) | **한국어**

차트·이미지·PDF 에 두부(tofu) 네모가 찍히는 일을 막는 에이전트 스킬입니다. 한글·한자·일본어·이모지가 빈 네모로 나올 때, 에이전트가 설치된 글꼴의 cmap(문자 매핑 표)을 읽는 스크립트를 돌려 글자를 실제로 그릴 수 있는 글꼴을 고르고, matplotlib·Pillow·reportlab·fpdf2 용 설정 코드를 정확히 만들어 주고, 완성된 PDF 나 로그에서 빠진 글자와 빈 상자를 확인합니다.

![fontcover.py 가 reportlab 용 대체 체인과 어떤 글꼴도 그리지 못하는 두 글자를 찾아낸 화면](docs/images/coverage-reportlab.ko.png)
*연습용 "브랜드" 글꼴로 한 reportlab 점검: 두 글꼴이 함께 글자를 덮고, CFF 글꼴 하나는 빠지며, U+203B 와 U+20000 은 그릴 수 없습니다.*

## "tofu" 가 뭔가요?

두부(tofu)는 글꼴에 글리프가 없는 글자를 렌더러가 빈 네모(□)로 그린 것입니다. 인쇄소의 활자함을 떠올리면 쉽습니다. 인쇄 전에 필요한 글자가 활자함에 다 있는지 대조하고, 인쇄 후에 빈칸이 없는지 교정을 봅니다. 이 스킬은 그 두 가지를 글꼴 파일에서 사실을 읽어서 합니다(이름으로 추측하지 않습니다).

아래에서 쓰는 용어입니다.

- **cmap**: 글꼴 파일 안에서 코드 포인트(예: 매 = `U+B9E4`)를 글리프에 이어 주는 표. 항목이 없으면 글리프 0 이 됩니다.
- **글리프 0(`.notdef`)**: 글꼴이 갖고 있지 않은 글자에 대해 그리는 빈 상자.
- **`.ttc`**: 글꼴 여러 개("face")를 묶은 모음 파일. face 번호는 0, 1, 2 … 입니다.
- **LastResort**: 거의 모든 글자를 "가진" 것처럼 보이지만 상자만 그리는 자리 표시 글꼴.

## 왜 스킬인가

스크립트 없이 에이전트가 하면 흔히 네 가지 함정에 빠집니다. 스크립트가 각각을 대신 처리합니다.

1. **글꼴 이름으로 추측.** "Brand Sans" 라는 이름은 한글이 있는지 알려 주지 않습니다. cmap 만 압니다. `fontcover.py` 가 읽습니다.
2. **`.ttc` 의 face 오류.** face 0 이 틀린 경우가 많고 숨김 시스템 face 도 있습니다. `chain[].face` 가 맞는 번호를 담습니다.
3. **렌더러가 못 쓰는 글꼴.** reportlab 은 CFF(`.otf`) 외곽선을 못 읽고, LastResort 는 다 덮는 척하며 상자를 그립니다. `--renderer` 가 그런 글꼴을 체인에서 뺍니다. 또 reportlab 은 글꼴의 cmap 표 중 하나(마지막 Windows 표)만 읽어서, `(0,4)` 표에만 있는 글자는 Pillow 에서는 그려져도 reportlab 에서는 빠질 수 있습니다. `--renderer reportlab` 이 같은 표를 읽고 그 글꼴을 `held_by` 에 이유 `reportlab_cmap` 으로 알려 줍니다.
4. **"텍스트가 복사되니 PDF 는 정상이다."** PDF 는 텍스트 층에 글자를 남긴 채 글리프 0 을 그리거나 글자를 조용히 지울 수 있습니다. `verify.py pdf` 는 실제로 그려진 것을 봅니다.

## 설치

**Claude Code**

```
/plugin marketplace add LeeGyeongPil/tofucheck
/plugin install tofucheck@tofucheck-skill
```

**Agent Skills 표준을 읽는 다른 에이전트** — `skills/tofucheck` 폴더를 에이전트의 스킬 폴더(예: 프로젝트의 `.agents/skills/`)에 복사합니다.

스크립트는 Python 3.9 이상과 표준 라이브러리만 있으면 됩니다(macOS 에 기본으로 들어 있는 `python3` 도 됩니다). 글꼴 표는 내장 파서가, PDF 는 내장 리더가 읽습니다. 그 밖의 것은 import 하지 않으므로 순수 `python3` 은 설치도 네트워크도 필요 없습니다(`uv run` 도 됩니다. uv 설치: `curl -LsSf https://astral.sh/uv/install.sh | sh`). 스크립트는 설치된 글꼴만 읽습니다.

## 빠르게 시작하기

에이전트에게 평소 말투로 요청하면 됩니다. 이런 요청에서 스킬이 시작됩니다.

- "My matplotlib chart shows empty boxes instead of the Korean axis labels. Fix it." (matplotlib 차트의 한글 축 라벨이 빈 네모로 나와요. 고쳐 줘.)
- "The PDF I made with fpdf2 is missing some Hangul characters — find out which ones." (fpdf2 로 만든 PDF 에서 한글이 빠졌어요. 어떤 글자인지 찾아 줘.)
- "fpdf2로 만든 PDF에서 빠진 글자가 있는지 검사해 줘."

스크립트를 직접 써 보려면 이 레포를 clone 해서 레포 루트에서 실행합니다. `tests/fixtures/brand` 폴더에는 이름만 봐서는 내용을 알 수 없는 연습용 글꼴이 있어 어느 컴퓨터에서나 같은 결과가 나옵니다(실제 사용에서는 OS 글꼴을 훑습니다). 설명을 한국어로 보려면 `--lang ko` 를 붙입니다.

```
python3 skills/tofucheck/scripts/fontcover.py --font-dir tests/fixtures/brand --text "매출 ① ＡＢ ㎡ ※ № 𠀀" --renderer reportlab --format text --lang ko
```

```
tofucheck 커버리지 — 렌더러: reportlab
점검한 글자: 9개 (무시: 1개)
전부 덮는 글꼴: 없음
대체 체인(먼저 맞는 글꼴이 그림):
  1. Brand Gothic [glyf] face 0 — …/tests/fixtures/brand/BrandGothic-Regular.ttf — 담당 U+2116 U+2460 U+B9E4 U+CD9C
  2. Brand Pack Text [glyf] face 0 — …/tests/fixtures/brand/BrandPack.ttc — 담당 U+33A1 U+FF21 U+FF22
쓸 수 있는 글꼴이 없는 글자:
  U+203B ※ REFERENCE MARK — 쓸 수 없는 글꼴만 가지고 있음: Brand Sans (cff_outlines), LastResort (last_resort)
  U+20000 𠀀 CJK UNIFIED IDEOGRAPH-20000 — 쓸 수 없는 글꼴만 가지고 있음: LastResort (last_resort)
결과: 누락 — 2개 글자를 그릴 수 없습니다.
```

(경로는 줄여 적었습니다. 실제 출력에는 절대 경로가 나옵니다. 종료 코드는 1 입니다.) 출력의 뜻은 이렇습니다.

- 모든 글자를 가진 글꼴이 하나도 없어서 체인이 두 글꼴로 이루어집니다. 글자는 그것을 가진 첫 글꼴이 그립니다.
- `※`(U+203B)는 reportlab 이 못 읽는 CFF 글꼴 Brand Sans 와 LastResort 에만 있어서 "덮였다"가 아니라 누락으로 보고됩니다.
- `𠀀`(U+20000)는 LastResort 에만 있습니다. 한자 확장 B 를 포함한 글꼴을 설치해야 해결됩니다. 스킬은 글꼴을 내려받지 않습니다.
- 같은 폴더에 `--renderer pil` 을 주면 체인이 달라집니다. Pillow 는 CFF 글꼴을 쓸 수 있기 때문입니다. 어떤 글꼴이 인정되는지는 렌더러가 정합니다.

종료 코드는 0 이 모두 덮임, 1 이 누락 있음, 2 가 입력을 쓸 수 없음입니다.

## 작업 흐름

```mermaid
flowchart LR
  A[에이전트가 SKILL.md 읽기] --> B[fontcover.py]
  B -->|읽기| C[(설치된 글꼴: cmap, 외곽선, face)]
  B --> D[coverage.json: 체인 + 미커버]
  D --> E[snippet.py: 설정 코드]
  E --> F[차트·PDF 그리기]
  F --> G[verify.py: PDF·로그 검사]
  G -->|exit 1| B
```

1. `SKILL.md` 가 에이전트에게 언제 시작할지 알려 줍니다. 첫 절 "Quick path" 가 질문 하나를 명령 하나에 이어 줍니다. 에이전트는 그 명령을 돌리고 출력으로 답하며 디스크를 뒤지지 않습니다. 이름 붙은 파일이 없으면 `error: file not found:` 줄을 인용하고 경로를 묻습니다. 긴 함정 목록은 `skills/tofucheck/references/pitfalls.md` 에 있고 필요할 때만 읽습니다.
2. `fontcover.py`(내부에서 `fontindex.py` 사용)가 모든 글꼴 face 의 cmap 을 읽고 글자를 덮는 글꼴이나 체인을 찾습니다.
3. `snippet.py` 가 그 결과를 선택한 렌더러용 코드(정확한 경로와 face 번호 포함)로 바꿉니다.
4. 그린 뒤 `verify.py` 가 PDF 나 로그를 검사합니다. exit 1 이면 에이전트가 실패한 글자를 가지고 2번으로 돌아갑니다.

**스크립트를 실행하는 위치.** 사용자의 프로젝트 폴더에서, 스크립트의 절대 경로로 실행합니다.

```
python3 /abs/path/to/skills/tofucheck/scripts/snippet.py --renderer pil --font-dir fonts --text "매출 ① ＡＢ" --out draw_setup.py
```

```
wrote: /…/project/draw_setup.py
```

`snippet.py --font-dir DIR --text TEXT` 는 `fontcover.py` 와 같은 규칙으로 체인을 고르고 한 번에 코드를 씁니다. 그릴 수 없는 글자가 남아도 코드는 쓰고, stderr 에 경고를 찍고 exit 1 로 끝납니다. 두 단계로 나눈 방법도 바이트까지 같은 코드를 내며, 확인용으로 `coverage.json` 이 남습니다.

```
python3 /abs/path/to/skills/tofucheck/scripts/fontcover.py --font-dir fonts --text "매출 ① ＡＢ" --renderer pil --out coverage.json
python3 /abs/path/to/skills/tofucheck/scripts/snippet.py --renderer pil --from coverage.json --out draw_setup.py
```

```
wrote: /…/project/coverage.json
wrote: /…/project/draw_setup.py
```

`--out FILE` 을 쓰면 스크립트가 stderr 에 `wrote: <절대 경로>` 한 줄을 찍어 파일이 어디에 생겼는지 알려 줍니다. 스킬 폴더 안에서 스크립트를 시작하면 `fonts`·`report.json` 같은 상대 경로가 스킬 폴더를 가리키게 되므로, 스크립트는 실행을 거부합니다(exit 2, 아무것도 쓰지 않음).

![스킬 폴더에서 스크립트를 실행하면 exit 2 로 멈추고 올바른 명령 형태를 보여 주는 화면](docs/images/wrong-folder.ko.png)
*가드 메시지가 해결법을 알려 줍니다: 프로젝트 폴더로 `cd` 하고 스크립트의 절대 경로를 쓰세요. 한국어 줄 다음에 같은 오류의 영어 줄이 이어집니다.*

`.ttc` 에서는 face 번호가 중요합니다. 여기서 `BrandType.ttc` 는 face 0 "Brand Type Text", 숨김 face 1, 한글을 가진 face 2 "Brand Type Display" 로 이루어져 있고, `snippet.py` 가 그 번호를 코드에 적어 줍니다.

![snippet.py 가 BrandType.ttc 의 face 번호 2 를 Pillow 설정 코드에 적은 화면](docs/images/ttc-face.ko.png)
*생성된 `FONTS` 목록: `('…/BrandType.ttc', 2)`. Pillow 에는 `index=face` 로 전달됩니다.*

## Quick path

`SKILL.md` 의 첫 절입니다. 질문 하나를 명령 하나에 이어 줍니다. 에이전트는 표에서 맞는 행을 골라 그 명령을 한 번 돌리고, 출력으로 답하며, 디스크를 뒤지거나 같은 결과를 다른 도구로 다시 확인하지 않습니다. 이름 붙은 파일이 없으면 `error: file not found:` 줄을 인용하고 경로를 묻습니다. 대부분의 질문은 세 단계(스킬 불러오기, 명령 하나, 답)로 끝납니다. 긴 함정 목록은 `skills/tofucheck/references/pitfalls.md` 에 있고 필요할 때만 읽습니다.

## PDF 확인하기

완성된 PDF 는 텍스트 추출이 가려 주거나 다르게 보여 주는 두 가지 방식으로 틀어질 수 있습니다.

**텍스트 층은 멀쩡한데 글리프 0(빈 상자).** 쓰는 쪽이 코드 0 을 그렸지만 텍스트에는 맞는 글자를 남겼기 때문에 복사해 보면 정상입니다.

```
python3 skills/tofucheck/scripts/verify.py pdf tests/fixtures/brand/pdf/boxes.pdf --format text --lang ko
```

![verify.py 가 PDF 텍스트는 멀쩡한데 글리프 0 으로 그려진 글자를 보고한 화면](docs/images/verify-notdef.ko.png)
*Exit 1: 1쪽의 `출`(U+CD9C)이 빈 상자로 그려졌습니다.*

```
tofucheck PDF 검사 — tests/fixtures/brand/pdf/boxes.pdf (1쪽)
  1쪽: BrandGothic (Type0, 내장)
글리프 0(빈 상자)으로 그려진 글자(텍스트 복사는 멀쩡할 수 있음) — 1쪽, BrandGothic, 1번: U+CD9C 출
결과: 문제 있음 — 위 내용을 확인하세요.
```

**지워진 글자.** fpdf2 는 그릴 수 없는 글자를 지웁니다. PDF 에 있어야 할 텍스트를 `--expect-text` 로 넘깁니다.

```
python3 skills/tofucheck/scripts/verify.py pdf tests/fixtures/brand/pdf/brand_dropped.pdf --expect-text "매출 2026 ① ＡＢ ※ №" --format text --lang ko
```

![verify.py 가 fpdf2 가 PDF 에서 지운 글자를 나열한 화면](docs/images/verify-dropped.ko.png)
*Exit 1: `※`, `Ａ`, `Ｂ` 가 있어야 하는데 PDF 텍스트에 없습니다.*

```
tofucheck PDF 검사 — tests/fixtures/brand/pdf/brand_dropped.pdf (1쪽)
  1쪽: BrandGothic (Type0, 내장)
있어야 하는데 PDF 텍스트에 없는 글자: U+203B ※ U+FF21 Ａ U+FF22 Ｂ
결과: 문제 있음 — 위 내용을 확인하세요.
```

글리프 0 검출 범위: Identity-H 또는 Identity-V 인코딩의 Type0(CID) 글꼴이며, fpdf2 와 `pdf.fonttype: 42` 의 matplotlib 이 이 형식을 씁니다. matplotlib 3.11.2 와 `pdf.fonttype: 42` 로 한 테스트에서, 글꼴에 없는 글자는 글리프 0 으로 그려지는데 텍스트 층에는 남았고, 그래서 `notdef_glyphs` 에서만 문제가 보였습니다. 1바이트 글꼴(reportlab TrueType, matplotlib `pdf.fonttype: 3`)은 검사하지 않고 `notes` 에 이름을 적습니다. 그리기 전에는 `fontcover.py`, 그린 뒤에는 `--expect-text` 를 쓰세요.

실행 로그는 `verify.py log run.log`(표준 입력이면 `-`)가 matplotlib·fpdf2 의 "missing glyph" 경고를 코드 포인트로 바꿔 줍니다. Pillow 는 경고 없이 상자를 그리므로 그리기 전에 `fontcover.py` 를 쓰세요.

## 렌더러별 메모

| 렌더러 | 체인에서 빠지는 글꼴 | `snippet.py` 가 쓰는 것 |
|---|---|---|
| `matplotlib` | LastResort, 숨김, 컬러 비트맵, 외곽선 없음, face 0 이후의 `.ttc` face | 파일마다 `addfont`, `font.family` 목록, 3.11+ 에서 `font.enable_last_resort = False` |
| `pil` | LastResort, 숨김, 컬러 비트맵, 외곽선 없음 | (경로, face) 의 `FONTS` 목록, `draw_runs()` |
| `reportlab` | 위 전부와 모든 CFF 글꼴 | `TTFont(..., subfontIndex=face)`, `draw_runs()`, `paragraph_markup()` |
| `fpdf2` | 위 전부와 EBDT/EBLC 비트맵 표가 있는 face | `add_font` 와 `set_fallback_fonts` 를 하는 `configure(pdf)` |

reportlab cmap 함정 예시, `evals/fixtures/task-names-reportlab/` 에서(`fonts/Ilse-Sans.ttf` 는 U+29E3D 를 `(0,4)` 표에만 갖고 있습니다):

```
python3 skills/tofucheck/scripts/fontcover.py --file evals/fixtures/task-names-reportlab/customers.csv --renderer reportlab --font-dir evals/fixtures/task-names-reportlab/fonts --format uncovered
```

```
U+246C
U+321C
U+3231
U+FA11
U+29E3D
```

`--renderer pil` 이면 같은 명령이 `none` 을 내고 종료 코드 0 입니다. `--format text --lang en` 에서는 목록 마지막 줄이 `U+29E3D 𩸽 … only held by fonts that cannot be used: Ilse Sans (reportlab_cmap), LastResort (last_resort)` 형태입니다.

자세한 내용은 `skills/tofucheck/references/renderers.md` 와 `pitfalls.md` 에 있습니다.

## 스크립트 레퍼런스

모든 스크립트는 `--lang en|ko`, `--format json|text`(`snippet.py` 는 `text` 가 코드), `--out FILE` 을 받습니다. 기본은 JSON 이고 같은 입력은 바이트까지 같은 JSON 을 냅니다.

| 스크립트 | 하는 일 | JSON 의 주요 키 |
|---|---|---|
| `fontindex.py [--font-dir DIR] [--format unreadable]` | 모든 face 와 코드 포인트·플래그 나열, 또는 읽을 수 없는 파일 | `hidden`, `last_resort`, 외곽선 종류가 붙은 face, `errors[].path` |
| `fontcover.py --text/--file/--stdin [--renderer R] [--font-dir DIR] [--font PATH[:FACE]]` | 텍스트를 덮는 글꼴, 대체 체인, 못 그리는 글자 | `chain[].path`, `chain[].face`, `uncovered[].cp`, `uncovered[].reason`, `errors`, `notes` |
| `snippet.py --renderer R (--from coverage.json \| --font-dir DIR --text TEXT)` | 정확한 경로·face 번호가 든 설정 코드 | 표준 출력에 코드, 또는 `--format json` |
| `verify.py pdf FILE [--expect-text TEXT]` | 내장 글꼴, LastResort 사용, 빠진 텍스트, 글리프 0 | `last_resort_fonts`, `missing_in_text[].cp`, `notdef_glyphs[].chars[].cp`, `notes` |
| `verify.py log FILE` | 글리프 누락 경고 해석 | `missing[]` |

종료 코드: 0 문제 없음, 1 문제 발견, 2 입력을 쓸 수 없음. `--out` 으로 쓴 결과 파일은 stderr 의 `wrote: <절대 경로>` 줄로 알려 줍니다.

**답 하나에 명령 하나.** 일부 `--format` 값은 스크립트가 답 자체를 한 줄에 값 하나씩 출력합니다(없으면 `none`). JSON 에서 값을 손으로 옮겨 적을 필요가 없습니다. `--out FILE` 을 주면 같은 줄들을 파일에 씁니다.

| 질문 | 명령 | 출력 |
|---|---|---|
| 어떤 글꼴(과 face 번호)이 글자를 그리나? | `fontcover.py … --format fonts` | 줄마다 `<글꼴 파일> <face>`, 체인 순서 |
| 쓸 수 있는 어떤 글꼴도 그리지 못하는 글자는? | `fontcover.py … --format uncovered` | 줄마다 `U+XXXX` |
| 혼자서 텍스트 전체를 그릴 수 있는 글꼴은? | `fontcover.py … --format full` | 줄마다 `<글꼴 파일> <face>` (`--top` 무시, 없으면 `none`) |
| 아예 읽을 수 없는 글꼴 파일은? | `fontindex.py --font-dir DIR --format unreadable` | 줄마다 파일 하나, 모두 읽히면 `none` (exit 0) |
| 주어진 글꼴이 이 텍스트(또는 텍스트 파일)를 그릴 수 있나? | `fontcover.py --font FILE --text … --format verdict` (파일이면 `--file TEXTFILE`) | `yes` 또는 `no`, 이어서 이유 줄(`--lang` 따름) |
| 있어야 할 글자 중 PDF 에서 빠진 것은? | `verify.py pdf FILE --expect-text … --format missing` | 줄마다 `U+XXXX` (`--expect-text`·`--expect-file` 이 없으면 exit 2) |
| 글리프 0 으로 그려진 글자는? | `verify.py pdf FILE --format boxes` | 줄마다 `U+XXXX` |
| 있어야 할 글자 중 인쇄물에 안 보이는 것(빠졌거나 빈 상자)은? | `verify.py pdf FILE --expect-text … --format unprinted` | 줄마다 `U+XXXX`, 코드 포인트 순 (`--expect-text`·`--expect-file` 이 없으면 exit 2) |

```
python3 skills/tofucheck/scripts/fontcover.py --font-dir tests/fixtures/brand --text "매출 ① ＡＢ" --renderer reportlab --format fonts
```

```
tests/fixtures/brand/BrandGothic-Regular.ttf 0
tests/fixtures/brand/BrandPack.ttc 0
```

```
python3 skills/tofucheck/scripts/fontcover.py --font-dir tests/fixtures/brand --text "매출 ① ＡＢ ㎡ ※ № 𠀀" --renderer reportlab --format uncovered
```

```
U+203B
U+20000
```

```
python3 skills/tofucheck/scripts/fontcover.py --font tests/fixtures/brand/BrandGothic-Regular.ttf --text "매출 ＡＢ" --format verdict --lang ko
```

```
no
쓸 수 있는 글꼴이 그리지 못하는 글자: U+FF21 U+FF22
```

```
python3 skills/tofucheck/scripts/verify.py pdf tests/fixtures/brand/pdf/boxes.pdf --format boxes
```

```
U+CD9C
```

답 두 가지를 더 봅니다. `evals/fixtures/` 아래 연습 폴더에서 실행했습니다. `--format full` 은 혼자서 텍스트 전체를 그리는 글꼴을 렌더러별로 모두 나열합니다(reportlab 에는 `Quill.ttc 1` 과 CFF 글꼴 `Sable-Text.ttf` 가 맞는 답이 아닙니다. `--renderer pil` 을 주면 같은 폴더에서 두 글꼴도 목록에 나옵니다).

```
python3 skills/tofucheck/scripts/fontcover.py --text "봄 한정 𠮷野家 ② 5㎡ ＡＢ" --renderer reportlab --font-dir evals/fixtures/task-faces-reportlab/fonts --format full
```

```
evals/fixtures/task-faces-reportlab/fonts/Orrin.ttc 2
evals/fixtures/task-faces-reportlab/fonts/Tovah-Regular.otf 0
```

```
python3 skills/tofucheck/scripts/fontindex.py --font-dir evals/fixtures/task-error-broken-fonts/fonts --format unreadable
```

```
evals/fixtures/task-error-broken-fonts/fonts/Halden-Light.ttf
evals/fixtures/task-error-broken-fonts/fonts/Odile-Medium.ttf
evals/fixtures/task-error-broken-fonts/fonts/Vesna-Regular.ttf
evals/fixtures/task-error-broken-fonts/fonts/Wren-Medium.otf
```

![fontindex.py 가 읽을 수 없는 글꼴 파일 네 개를 나열한다](docs/images/broken-fonts.png)
*`--format unreadable`: 잘린 파일 둘(하나는 `cmap`, 하나는 `glyf` 안에서 잘림)과 헤더가 잘못된 파일 둘. `Odile-Medium.ttf` 는 `fc-query`·Pillow 에서 열리지만 글자를 하나도 못 그립니다.*

텍스트가 파일(CSV, 문서)에 있으면 `--text` 대신 `--file customers.csv` 를 넘깁니다.

입력 파일이 없으면 첫 번째에서 멈추지 않고 없는 파일을 한 줄에 모두 알립니다(exit 2). 한 번만 돌려도 무엇이 없는지 알 수 있습니다.

```
python3 skills/tofucheck/scripts/fontcover.py --font NotoSans-Regular.ttf --file customers.csv --format verdict --lang en
```

```
error: file not found: customers.csv, NotoSans-Regular.ttf
```

종료 코드는 그대로입니다(결과에 따라 0 또는 1). `boxes` 에서 LastResort 글꼴을 썼거나, 그려진 코드를 PDF 의 ToUnicode 표가 모르거나(`unknown (…)` 으로 표시), 1바이트 글꼴이라 검사하지 못했으면 `none` 대신 그 사실을 한 줄로 알려 줍니다. 그런 경우 "아무것도 못 찾았다"는 틀린 단정이 되기 때문입니다. `--format verdict` 에서 글꼴 파일을 읽을 수 없으면 오류(exit 2)입니다. 표준 출력은 비고, `--out FILE` 을 쓰면 파일에 `no` 와 오류 줄이 쓰입니다. `--out` 과 함께 스크립트가 실패(exit 2)하면 답 파일에 옛 답이 남지 않고 오류 줄이 쓰입니다.

**스크립트가 실패할 때(exit 2).** 표준 출력은 비고 stderr 의 마지막 줄이 영어 `error:` 줄입니다. 예를 들어 빈 입력은 "OK" 가 아니라 오류입니다(`--text ""` 또는 공백만). 손상된 글꼴은 이렇게 멈춥니다.

```
python3 skills/tofucheck/scripts/fontcover.py --font tests/fixtures/brand-damaged/BrandGothic-Regular.ttf --text "매출"
error: not a font file: …/tests/fixtures/brand-damaged/BrandGothic-Regular.ttf (table 'cmap' lies outside the file (truncated?)) — it is not a TrueType/OpenType font or it is damaged; pass a .ttf, .otf or .ttc file
```

암호화된 PDF 나 지원하지 않는 스트림 필터는 `error: cannot read the PDF: …` 를 냅니다. `--out FILE` 과 JSON 출력이면 실패 시 옛 결과를 남기지 않고 그 파일에 `{"schema": "tofucheck.error/1", "error": {"code", "message", "details"}}` 를 씁니다. 영어가 아닌 로캘에서는 번역된 줄이 먼저, 같은 영어 줄이 이어서 나옵니다.

`fontcover.py --font-dir` 가 글꼴이 아닌 파일을 만나면 건너뛰고 JSON 의 `errors` 에(텍스트 출력에는 "글꼴로 읽지 못해 건너뜀" 으로) 나열합니다.

## 언어

`--lang en|ko` 를 쓰거나 `TOFUCHECK_LANG=ko` 를 설정합니다. 우선순위는 `--lang`, `TOFUCHECK_LANG`, `LC_ALL`/`LC_MESSAGES`/`LANG` 순이며 `ko` 로 시작하면 한국어, 그 외는 영어입니다. JSON 키와 값은 언어와 무관합니다. Python 이 만드는 `usage:`/`options:` 제목은 영어로 남습니다.

다른 설정: `TOFUCHECK_CACHE_DIR` 은 글꼴 색인 캐시 폴더입니다(기본은 OS 캐시 폴더, 쓰기 권한이 없으면 캐시 없이 실행).

## 한계

- 검사는 cmap 만 읽습니다. 합자·ZWJ 이모지 시퀀스·변형 선택자·조합형 한글 자모는 여전히 합쳐지지 않을 수 있고, 그런 글자가 있으면 결과에 안내가 붙습니다.
- 글꼴을 설치·변환·서브셋하지 않으며 아무것도 내려받지 않습니다.
- PNG 픽셀은 보지 않습니다. 상자가 찍힌 이미지는 검출되지 않으니 그리기 전에 `fontcover.py` 로 텍스트를 확인하세요.
- 글리프 0 은 1바이트 간단 글꼴과 CMap 이 내장된 글꼴에서는 검사하지 않습니다("PDF 확인하기" 참고).
- 범위 밖: 웹·앱 글꼴 스택, 텍스트 인코딩(깨진 글자), 파일 이름의 유니코드 정규화, 비슷하게 생긴 글자.

## 검증된 동작

<!-- skill-eval:start -->
| 확인 | 결과 |
|---|---|
| 필요할 때 불림 | 14/14 |
| 필요 없을 때 안 불림 | 14/14 |
| 스킬로 푼 작업 | 6/6 |
| 스킬 없이 푼 작업(기준선) | 3/6 |
| 평균 점수 차이(Δ) | +0.38 |
| 가짜 스크립트를 잡아낸 비율 | 6/6 |
| Codex CLI | 미검증 |

Claude Code 2.1.332 · sonnet · 케이스마다 3회 · 2026-11-27 측정 · codex-cli 0.154.0
<!-- skill-eval:end -->


## 언제 쓰나

생성한 차트·이미지·PDF 에 한중일 글자나 이모지가 있고, 글꼴을 데이터로 고른 뒤 그린 결과까지 확인하고 싶을 때 씁니다. 글꼴 서브셋·변환은 [fontTools](https://github.com/fonttools/fonttools) 를, 각 라이브러리의 그리기 규칙은 해당 공식 문서를 보세요.

## 개발

```
uv sync && uv run pytest
```

`pyproject.toml` 에 이미 `-q` 가 들어 있어 `uv run pytest` 만 실행해도 마지막에 `474 passed` 같은 줄이 나옵니다. `-q` 를 또 붙이면(`-qq`) 이 줄이 사라집니다.

`evals/` 폴더에 발동 14개·미발동 14개·작업 6개 케이스(작업마다 서로 독립인 함정 여럿, 정확 일치로 채점. `task-pdf-lost-chars` 는 인쇄물에 안 보이는 글자 10개, `task-error-broken-fonts` 는 읽을 수 없는 파일 4개, `task-memo-reportlab` 은 이름·확장자·표만 보면 쓸 수 있을 듯하거나 없을 듯한 글꼴 폴더로 reportlab 이 그리지 못하는 메모 글자 5개를 묻습니다)와 픽스처가 `claude plugin eval` 형식으로 들어 있습니다. 픽스처는 `uv run python tests/make_fixtures.py` 로 만듭니다.

## 라이선스

MIT
