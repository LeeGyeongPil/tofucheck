"""User-facing messages in English and Korean (one table, identical keys).

JSON keys and machine-readable values (``reason``, ``source``, ``excluded_because`` ...)
are never translated; only human text lives here. Data characters (fonts, text under
test) are never translated either.
"""

from __future__ import annotations

EN: dict[str, str] = {
    # --- shared options -------------------------------------------------------
    "opt_lang": "Message language: en or ko (default: TOFUCHECK_LANG, then LC_ALL/LC_MESSAGES/LANG, else en).",
    "opt_format": "Output format: json (default, for agents) or text (for people).",
    "opt_format_cover": (
        "Output: json (default), text (for people), or one answer per line: fonts (<font file> <face> in "
        "chain order), uncovered (U+XXXX no usable font draws, or none), verdict (yes/no, then the reason), "
        "full (every <font file> <face> that draws the whole text alone, ignoring --top, or none)."
    ),
    "opt_format_index": (
        "Output: json (default), text (for people), or unreadable (one font file per line that cannot be "
        "read as a font at all, or none)."
    ),
    "opt_format_pdf": (
        "Output: json (default), text (for people), or one answer per line: missing (U+XXXX expected but "
        "absent from the PDF text; needs --expect-text/--expect-file), boxes (U+XXXX drawn as glyph 0), "
        "unprinted (U+XXXX expected but not printed as itself: absent from the text or drawn as glyph 0; "
        "needs --expect-text/--expect-file), or none."
    ),
    "opt_out": "Write the result to FILE instead of stdout.",
    "opt_font_dir": "Font folder to index (repeatable). Replaces the OS default folders.",
    "opt_font": "Font file to use, optionally PATH:FACE for .ttc/.otc collections (repeatable).",
    "opt_cache": "Index cache file (default: OS cache folder, or TOFUCHECK_CACHE_DIR).",
    "opt_no_cache": "Do not read or write the index cache.",
    "usage_error": "error: {detail}",
    # --- fontindex ------------------------------------------------------------
    "fontindex_desc": "Index every font face by its cmap (which code points it can draw) as JSON.",
    # --- coverage -------------------------------------------------------------
    "coverage_desc": (
        "Find which installed fonts can draw every character of a text, build a fallback chain, "
        "and list characters that no usable font covers."
    ),
    "opt_text": "The text to check (exactly one of --text, --file, --stdin).",
    "opt_file": "Read the text to check from this UTF-8 file.",
    "opt_stdin": "Read the text to check from standard input.",
    "opt_renderer": "Drop fonts this renderer cannot use: matplotlib, pil, reportlab, fpdf2 or any (default: any).",
    "opt_primary": "Family name of the font you use now; reports its missing characters and starts the chain with it.",
    "opt_normalize": "Normalize the text first (nfc). By default the text is checked exactly as given.",
    "opt_top": "How many fonts that cover everything to list (default: 5).",
    # --- snippet --------------------------------------------------------------
    "snippet_desc": (
        "Print renderer setup code (matplotlib, Pillow, reportlab, fpdf2) with the exact font paths and "
        "face numbers from a coverage result."
    ),
    "opt_snip_renderer": "Renderer to generate code for: matplotlib, pil, reportlab or fpdf2.",
    "opt_from": "Coverage JSON written by fontcover.py (uses its chain).",
    "opt_snip_font": "Font file to use, optionally PATH:FACE (repeatable, in fallback order).",
    "opt_snip_font_dir": "Font folder (repeatable): pick the fonts here with the fontcover.py rules, in one step (needs --text/--file).",
    "warn_snip_uncovered": "warning: no usable font draws these characters, so the code cannot draw them either: {cps}",
    "opt_snip_format": "Output: text (the code, default) or json (renderer, fonts, code keys).",
    "opt_size": "Font size in points (default: 12; matplotlib only sets it when given).",
    "opt_snip_text": "With --font: the text to assign to fonts (needed for pil and reportlab).",
    "opt_snip_file": "With --font: read that text from a UTF-8 file.",
    # --- verify ---------------------------------------------------------------
    "verify_desc": "Check rendered output: a PDF's embedded fonts and text, or a log's missing-glyph warnings.",
    "verify_pdf_help": (
        "Inspect a PDF: embedded fonts, LastResort use, characters missing from its text, "
        "and characters drawn as glyph 0 (empty boxes)."
    ),
    "verify_log_help": "Parse matplotlib and fpdf2 'missing glyph' warnings from a log file (or - for stdin).",
    "opt_pdf_file": "The PDF file to inspect.",
    "opt_log_file": "Log file to parse, or - to read standard input.",
    "opt_expect_text": "The text the PDF should contain; characters absent from its text are reported.",
    "opt_expect_file": "Read the expected text from this UTF-8 file.",
    # --- errors ---------------------------------------------------------------
    "err_file_not_found": "error: file not found: {path}",
    "err_exactly_one": "error: give exactly one of --text, --file, --stdin",
    "err_dir_not_found": "error: font folder not found: {path}",
    "err_expect_one": "error: give only one of --expect-text, --expect-file",
    "err_python": "error: Python 3.9 or newer is required (found {found}) — run with: uv run <script>",
    "err_not_font": "error: not a font file: {path} ({detail}) — it is not a TrueType/OpenType font or it is damaged; pass a .ttf, .otf or .ttc file",
    "err_not_pdf": "error: not a PDF: {path}",
    "err_no_fonts": "error: no font files found in: {dirs} — pass --font-dir DIR or --font PATH",
    "err_bad_face": "error: font file has no face {face}: {path} (it has {count})",
    "err_read_text": (
        "error: cannot read {path} as UTF-8 text: {detail} — convert it first "
        "(for example: iconv -f cp949 -t utf-8 old.txt > new.txt) and pass the new file, "
        "or pipe the converted text in with --stdin (verify.py log: -)"
    ),
    "err_read_file": "error: cannot read {path}: {detail}",
    "err_no_chars": (
        "error: no characters to check (the text is empty or only spaces/joiners) — "
        "pass the strings that will be drawn with one of {options}"
    ),
    "err_no_expected": (
        "error: the expected text has no characters to check (it is empty or only spaces/joiners) — "
        "pass the text the PDF should show with --expect-text or --expect-file, or leave both out to check the fonts only"
    ),
    "err_primary_missing": "error: primary font not found: {name} — run fontindex.py to list installed families",
    "err_primary_excluded": "error: primary font {name} cannot be used with {renderer}: {reason}",
    "err_reportlab_cff": (
        "error: reportlab cannot use CFF outlines: {path} — pick a TrueType (glyf) face; "
        "fontcover.py --renderer reportlab does that for you"
    ),
    "err_renderer_excluded": "error: {renderer} cannot use {path} (face {face}): {reason}",
    "err_snippet_input": "error: give --from coverage.json, --font-dir DIR with --text, or at least one --font PATH[:FACE]",
    "err_snippet_text": "error: {renderer} needs to know which characters to draw — add --text/--file or use --from",
    "err_bad_coverage": "error: not a tofucheck coverage JSON: {path}",
    "err_no_chain": "error: the coverage result has an empty chain — nothing to generate",
    "err_pdf_read": "error: cannot read the PDF: {path} ({detail})",
    "err_out_write": "error: cannot write {path}: {detail}",
    "err_missing_needs_expected": (
        "error: --format {fmt} compares the PDF text with the text it should show — "
        "add --expect-text TEXT or --expect-file PATH"
    ),
    "err_run_from_skill_dir": (
        "error: run the scripts from the user's project folder, not from the skill folder ({cwd}). "
        "Use: cd <project folder> && python3 {script} …"
    ),
    # --- exclusion reasons ----------------------------------------------------
    "reason_last_resort": "LastResort fallback font (draws placeholder boxes)",
    "reason_hidden": "hidden system face (name starts with a dot)",
    "reason_color_bitmap": "colour bitmap font (sbix/CBDT)",
    "reason_no_outlines": "no outlines (glyf/CFF)",
    "reason_cff_outlines": "CFF outlines are not supported by reportlab",
    "reason_bitmap_tables": "has EBDT/EBLC bitmap tables, which break fpdf2 subsetting",
    "reason_ttc_face": "matplotlib only reads face 0 of a collection",
    "reason_reportlab_cmap": "the character is only in a cmap table that reportlab does not read",
    # --- coverage text --------------------------------------------------------
    "t_cov_title": "tofucheck coverage — renderer: {renderer}",
    "t_cov_chars": "Characters checked: {count} (ignored: {ignored})",
    "t_cov_primary": "Current font: {name} — missing {count}: {cps}",
    "t_cov_primary_ok": "Current font: {name} — covers everything",
    "t_cov_full": "Fonts that cover everything:",
    "t_cov_full_none": "Fonts that cover everything: none",
    "t_cov_chain": "Fallback chain (first match wins):",
    "t_cov_chain_item": "  {n}. {name} [{outline}] face {face} — {path} — covers {cps}",
    "t_cov_uncovered": "Characters no usable font covers:",
    "t_cov_uncovered_item": "  {cp} {char} {name} — {why}",
    "t_cov_why_no_font": "no installed font has it (install a font that does)",
    "t_cov_why_only_excluded": "only held by fonts that cannot be used: {holders}",
    "t_cov_why_color_only": "only held by colour bitmap fonts: {holders}",
    "t_cov_unreadable": "Skipped, not readable as a font ({count}):",
    "t_cov_notes": "Notes:",
    "note_shaping": "ZWJ or variation selectors found: tofucheck checks the cmap only, not glyph shaping.",
    "note_jamo": "Conjoining Hangul jamo found: the cmap can have every jamo and still fail to combine them.",
    "t_cov_pass": "Result: OK — the chain covers every character.",
    "t_cov_fail": "Result: MISSING — {count} character(s) cannot be drawn.",
    # --- fontindex text -------------------------------------------------------
    "t_idx_title": "tofucheck font index — {faces} faces from {files} files ({errors} unreadable)",
    "t_idx_item": "  {name} [{outline}] face {face} {flags} — {count} code points — {path}",
    "t_idx_error": "  unreadable: {path} — {error}",
    # --- long lists in text summaries ----------------------------------------
    "t_more_items": "… (+{count} more)",
    "t_more_rows": "  … and {count} more (the JSON output lists every one)",
    # --- verify text ----------------------------------------------------------
    "t_pdf_title": "tofucheck PDF check — {path} ({pages} page(s))",
    "t_pdf_font": "  page {page}: {name} ({subtype}, {embedded})",
    "t_pdf_embedded": "embedded",
    "t_pdf_not_embedded": "not embedded",
    "t_pdf_lastresort": "LastResort fonts used (placeholder boxes were drawn): {names}",
    "t_pdf_missing": "Characters expected but absent from the PDF text: {cps}",
    "t_pdf_notdef": "Drawn as glyph 0 (an empty box) although the text may copy fine — page {page}, {font}, {count} time(s): {chars}",
    "t_pdf_notdef_unknown": "(the PDF does not say which characters)",
    "note_notdef_unchecked": "Glyph 0 (empty box) use not checked for one-byte or custom-encoded fonts: {fonts}",
    "t_pdf_pass": "Result: OK",
    "t_pdf_fail": "Result: PROBLEM — see above.",
    "t_log_title": "tofucheck log check — {count} missing glyph(s)",
    "t_log_item": "  {cp} {char} — {fonts} ({source})",
    "t_log_pass": "Result: OK — no missing-glyph warnings.",
    "t_log_fail": "Result: MISSING — pick a font that covers these characters (run fontcover.py).",
    "t_any_font": "(unknown font)",
    # --- answer lists (--format verdict / boxes) -------------------------------
    "v_yes": "every character is drawn by: {fonts}",
    "v_no": "no usable font draws: {cps}",
    "a_boxes_unknown": "unknown (page {page}, {font}: glyph 0 drawn {count} time(s), the PDF does not say which character)",
    "a_boxes_unchecked": "not checked (one-byte or custom-encoded fonts): {fonts}",
    "a_boxes_lastresort": "placeholder boxes from LastResort fonts (every character they draw): {names}",
}

KO: dict[str, str] = {
    "opt_lang": "메시지 언어: en 또는 ko (기본: TOFUCHECK_LANG, 그다음 LC_ALL/LC_MESSAGES/LANG, 없으면 en).",
    "opt_format": "출력 형식: json(기본, 에이전트용) 또는 text(사람용).",
    "opt_format_cover": (
        "출력: json(기본), text(사람용), 또는 한 줄에 답 하나: fonts(체인 순서의 <글꼴 파일> <face>), "
        "uncovered(쓸 수 있는 글꼴이 그리지 못하는 U+XXXX, 없으면 none), verdict(yes/no 다음 줄에 이유), "
        "full(혼자서 텍스트 전체를 그리는 <글꼴 파일> <face> 전부, --top 무시, 없으면 none)."
    ),
    "opt_format_index": (
        "출력: json(기본), text(사람용), 또는 unreadable(글꼴로 아예 읽을 수 없는 글꼴 파일을 한 줄에 하나, "
        "없으면 none)."
    ),
    "opt_format_pdf": (
        "출력: json(기본), text(사람용), 또는 한 줄에 답 하나: missing(있어야 하는데 PDF 텍스트에 없는 U+XXXX, "
        "--expect-text/--expect-file 필요), boxes(글리프 0 으로 그려진 U+XXXX), "
        "unprinted(있어야 하는데 제 글자로 인쇄되지 않는 U+XXXX: 텍스트에 없거나 글리프 0 으로 그려짐, "
        "--expect-text/--expect-file 필요), 없으면 none."
    ),
    "opt_out": "결과를 표준 출력 대신 FILE 에 씁니다.",
    "opt_font_dir": "색인할 글꼴 폴더(여러 번 지정 가능). OS 기본 폴더를 대체합니다.",
    "opt_font": "사용할 글꼴 파일. .ttc/.otc 는 PATH:FACE 로 face 지정 가능(여러 번 지정 가능).",
    "opt_cache": "색인 캐시 파일(기본: OS 캐시 폴더 또는 TOFUCHECK_CACHE_DIR).",
    "opt_no_cache": "색인 캐시를 읽거나 쓰지 않습니다.",
    "usage_error": "오류: {detail}",
    "fontindex_desc": "모든 글꼴 face 를 cmap(그릴 수 있는 코드 포인트) 기준으로 색인해 JSON 으로 냅니다.",
    "coverage_desc": (
        "텍스트의 모든 글자를 그릴 수 있는 설치 글꼴을 찾고, 대체 글꼴 체인을 만들고, "
        "쓸 수 있는 어떤 글꼴도 못 덮는 글자를 알려 줍니다."
    ),
    "opt_text": "점검할 텍스트(--text, --file, --stdin 중 정확히 하나).",
    "opt_file": "점검할 텍스트를 이 UTF-8 파일에서 읽습니다.",
    "opt_stdin": "점검할 텍스트를 표준 입력에서 읽습니다.",
    "opt_renderer": "이 렌더러가 못 쓰는 글꼴을 뺍니다: matplotlib, pil, reportlab, fpdf2, any (기본: any).",
    "opt_primary": "지금 쓰는 글꼴의 family 이름. 그 글꼴의 누락 글자를 알려 주고 체인을 그 글꼴로 시작합니다.",
    "opt_normalize": "텍스트를 먼저 정규화합니다(nfc). 기본은 받은 그대로 점검합니다.",
    "opt_top": "전부 덮는 글꼴을 몇 개까지 보여 줄지(기본: 5).",
    "snippet_desc": (
        "coverage 결과의 정확한 글꼴 경로·face 번호로 렌더러 설정 코드(matplotlib, Pillow, reportlab, fpdf2)를 출력합니다."
    ),
    "opt_snip_renderer": "코드를 만들 렌더러: matplotlib, pil, reportlab, fpdf2.",
    "opt_from": "fontcover.py 가 쓴 coverage JSON(그 체인을 씁니다).",
    "opt_snip_font": "사용할 글꼴 파일, PATH:FACE 가능(여러 번 지정, 대체 순서대로).",
    "opt_snip_font_dir": "글꼴 폴더(여러 번 지정 가능): fontcover.py 규칙으로 여기서 글꼴을 한 번에 고릅니다(--text/--file 필요).",
    "warn_snip_uncovered": "경고: 쓸 수 있는 글꼴이 그리지 못하는 글자라 코드도 그릴 수 없습니다: {cps}",
    "opt_snip_format": "출력: text(코드, 기본) 또는 json(renderer, fonts, code keys).",
    "opt_size": "글꼴 크기(pt, 기본 12. matplotlib 은 지정했을 때만 설정).",
    "opt_snip_text": "--font 와 함께: 글꼴에 배정할 텍스트(pil·reportlab 에 필요).",
    "opt_snip_file": "--font 와 함께: 그 텍스트를 UTF-8 파일에서 읽습니다.",
    "verify_desc": "렌더링 결과를 검사합니다: PDF 의 내장 글꼴·텍스트, 또는 로그의 글리프 누락 경고.",
    "verify_pdf_help": "PDF 검사: 내장 글꼴, LastResort 사용 여부, PDF 텍스트에서 빠진 글자, 글리프 0(빈 상자)으로 그려진 글자.",
    "verify_log_help": "로그 파일(또는 - 표준 입력)에서 matplotlib·fpdf2 의 글리프 누락 경고를 읽습니다.",
    "opt_pdf_file": "검사할 PDF 파일.",
    "opt_log_file": "읽을 로그 파일, 표준 입력은 -.",
    "opt_expect_text": "PDF 에 있어야 할 텍스트. PDF 텍스트에 없는 글자를 알려 줍니다.",
    "opt_expect_file": "있어야 할 텍스트를 이 UTF-8 파일에서 읽습니다.",
    "err_file_not_found": "오류: 파일이 없습니다: {path}",
    "err_exactly_one": "오류: --text, --file, --stdin 중 정확히 하나만 지정하세요",
    "err_dir_not_found": "오류: 글꼴 폴더가 없습니다: {path}",
    "err_expect_one": "오류: --expect-text, --expect-file 중 하나만 지정하세요",
    "err_python": "오류: Python 3.9 이상이 필요합니다(현재 {found}) — uv run <스크립트> 로 실행하세요",
    "err_not_font": "오류: 글꼴 파일이 아닙니다: {path} ({detail}) — TrueType/OpenType 글꼴이 아니거나 손상된 파일입니다. .ttf, .otf, .ttc 파일을 지정하세요",
    "err_not_pdf": "오류: PDF 가 아닙니다: {path}",
    "err_no_fonts": "오류: 글꼴 파일을 찾지 못했습니다: {dirs} — --font-dir DIR 또는 --font PATH 를 지정하세요",
    "err_bad_face": "오류: 글꼴 파일에 face {face} 가 없습니다: {path} (face {count}개)",
    "err_read_text": (
        "오류: {path} 를 UTF-8 텍스트로 읽을 수 없습니다: {detail} — 먼저 변환하세요"
        "(예: iconv -f cp949 -t utf-8 old.txt > new.txt). 변환한 파일을 지정하거나 "
        "변환한 텍스트를 --stdin 으로 넘기세요(verify.py log 는 -)"
    ),
    "err_read_file": "오류: {path} 를 읽을 수 없습니다: {detail}",
    "err_no_chars": (
        "오류: 점검할 글자가 없습니다(텍스트가 비었거나 공백·결합 문자뿐입니다) — "
        "그려질 문자열을 {options} 중 하나로 넘기세요"
    ),
    "err_no_expected": (
        "오류: 기대 텍스트에 점검할 글자가 없습니다(비었거나 공백·결합 문자뿐입니다) — "
        "PDF 에 보여야 할 텍스트를 --expect-text 나 --expect-file 로 넘기거나, 글꼴만 보려면 둘 다 빼세요"
    ),
    "err_primary_missing": "오류: 기본 글꼴을 찾지 못했습니다: {name} — fontindex.py 로 설치된 family 를 확인하세요",
    "err_primary_excluded": "오류: 기본 글꼴 {name} 은(는) {renderer} 에서 쓸 수 없습니다: {reason}",
    "err_reportlab_cff": (
        "오류: reportlab 은 CFF 외곽선 글꼴을 쓸 수 없습니다: {path} — TrueType(glyf) face 를 고르세요. "
        "fontcover.py --renderer reportlab 이 대신 골라 줍니다"
    ),
    "err_renderer_excluded": "오류: {renderer} 은(는) {path} (face {face}) 를 쓸 수 없습니다: {reason}",
    "err_snippet_input": "오류: --from coverage.json, --font-dir DIR 과 --text, 또는 --font PATH[:FACE] 를 하나 이상 지정하세요",
    "err_snippet_text": "오류: {renderer} 은(는) 어떤 글자를 그릴지 알아야 합니다 — --text/--file 을 더하거나 --from 을 쓰세요",
    "err_bad_coverage": "오류: tofucheck coverage JSON 이 아닙니다: {path}",
    "err_no_chain": "오류: coverage 결과의 체인이 비어 있어 만들 코드가 없습니다",
    "err_pdf_read": "오류: PDF 를 읽을 수 없습니다: {path} ({detail})",
    "err_out_write": "오류: {path} 에 쓸 수 없습니다: {detail}",
    "err_missing_needs_expected": (
        "오류: --format {fmt} 은 PDF 텍스트를 있어야 할 텍스트와 비교합니다 — "
        "--expect-text TEXT 또는 --expect-file PATH 를 더하세요"
    ),
    "err_run_from_skill_dir": (
        "오류: 스크립트는 스킬 폴더({cwd})가 아니라 사용자 작업 폴더에서 실행하세요. "
        "예: cd <작업 폴더> && python3 {script} …"
    ),
    "reason_last_resort": "LastResort 대체 글꼴(자리 표시 상자를 그림)",
    "reason_hidden": "숨김 시스템 face(이름이 점으로 시작)",
    "reason_color_bitmap": "컬러 비트맵 글꼴(sbix/CBDT)",
    "reason_no_outlines": "외곽선 없음(glyf/CFF)",
    "reason_cff_outlines": "reportlab 은 CFF 외곽선을 지원하지 않음",
    "reason_bitmap_tables": "EBDT/EBLC 비트맵 표가 있어 fpdf2 서브셋이 깨짐",
    "reason_ttc_face": "matplotlib 은 컬렉션의 face 0 만 읽음",
    "reason_reportlab_cmap": "reportlab 이 읽지 않는 cmap 표에만 그 글자가 있음",
    "t_cov_title": "tofucheck 커버리지 — 렌더러: {renderer}",
    "t_cov_chars": "점검한 글자: {count}개 (무시: {ignored}개)",
    "t_cov_primary": "현재 글꼴: {name} — 누락 {count}개: {cps}",
    "t_cov_primary_ok": "현재 글꼴: {name} — 전부 덮음",
    "t_cov_full": "전부 덮는 글꼴:",
    "t_cov_full_none": "전부 덮는 글꼴: 없음",
    "t_cov_chain": "대체 체인(먼저 맞는 글꼴이 그림):",
    "t_cov_chain_item": "  {n}. {name} [{outline}] face {face} — {path} — 담당 {cps}",
    "t_cov_uncovered": "쓸 수 있는 글꼴이 없는 글자:",
    "t_cov_uncovered_item": "  {cp} {char} {name} — {why}",
    "t_cov_why_no_font": "설치된 글꼴 중에 없음(가진 글꼴을 설치해야 함)",
    "t_cov_why_only_excluded": "쓸 수 없는 글꼴만 가지고 있음: {holders}",
    "t_cov_why_color_only": "컬러 비트맵 글꼴만 가지고 있음: {holders}",
    "t_cov_unreadable": "글꼴로 읽지 못해 건너뜀({count}개):",
    "t_cov_notes": "참고:",
    "note_shaping": "ZWJ 나 변형 선택자가 있습니다: tofucheck 은 cmap 만 보며 글리프 조합(셰이핑)은 확인하지 않습니다.",
    "note_jamo": "결합형 한글 자모가 있습니다: cmap 에 자모가 다 있어도 조합이 안 될 수 있습니다.",
    "t_cov_pass": "결과: 통과 — 체인이 모든 글자를 덮습니다.",
    "t_cov_fail": "결과: 누락 — {count}개 글자를 그릴 수 없습니다.",
    "t_idx_title": "tofucheck 글꼴 색인 — 파일 {files}개에서 face {faces}개 (읽지 못함 {errors}개)",
    "t_idx_item": "  {name} [{outline}] face {face} {flags} — 코드 포인트 {count}개 — {path}",
    "t_idx_error": "  읽지 못함: {path} — {error}",
    "t_more_items": "… (외 {count}개)",
    "t_more_rows": "  … 외 {count}개 (JSON 출력에는 전부 있음)",
    "t_pdf_title": "tofucheck PDF 검사 — {path} ({pages}쪽)",
    "t_pdf_font": "  {page}쪽: {name} ({subtype}, {embedded})",
    "t_pdf_embedded": "내장",
    "t_pdf_not_embedded": "내장 안 됨",
    "t_pdf_lastresort": "LastResort 글꼴 사용(자리 표시 상자가 그려짐): {names}",
    "t_pdf_missing": "있어야 하는데 PDF 텍스트에 없는 글자: {cps}",
    "t_pdf_notdef": "글리프 0(빈 상자)으로 그려진 글자(텍스트 복사는 멀쩡할 수 있음) — {page}쪽, {font}, {count}번: {chars}",
    "t_pdf_notdef_unknown": "(PDF 에 어떤 글자인지 적혀 있지 않음)",
    "note_notdef_unchecked": "1바이트·사용자 정의 인코딩 글꼴은 글리프 0(빈 상자) 사용을 검사하지 않았습니다: {fonts}",
    "t_pdf_pass": "결과: 통과",
    "t_pdf_fail": "결과: 문제 있음 — 위 내용을 확인하세요.",
    "t_log_title": "tofucheck 로그 검사 — 누락 글리프 {count}개",
    "t_log_item": "  {cp} {char} — {fonts} ({source})",
    "t_log_pass": "결과: 통과 — 글리프 누락 경고가 없습니다.",
    "t_log_fail": "결과: 누락 — 이 글자들을 덮는 글꼴을 고르세요(fontcover.py 실행).",
    "t_any_font": "(알 수 없는 글꼴)",
    # --- answer lists (--format verdict / boxes) -------------------------------
    "v_yes": "모든 글자를 그리는 글꼴: {fonts}",
    "v_no": "쓸 수 있는 글꼴이 그리지 못하는 글자: {cps}",
    "a_boxes_unknown": "알 수 없음 ({page}쪽, {font}: 글리프 0 이 {count}번 그려졌지만 PDF 가 어떤 글자인지 말하지 않음)",
    "a_boxes_unchecked": "검사하지 못함(1바이트·사용자 인코딩 글꼴): {fonts}",
    "a_boxes_lastresort": "LastResort 글꼴의 자리 표시 상자(이 글꼴로 그린 글자 전부): {names}",
}

MESSAGES: dict[str, dict[str, str]] = {"en": EN, "ko": KO}
