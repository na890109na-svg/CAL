#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""webcalchub — 영어 페이지에 계산 결과를 미리 채워 넣는다.

1) Node 로 값을 계산한다 (assets/js/divicalc-core.js 를 그대로 require):
       node tools/prerender_en.js /tmp/prerender-en.json
2) 이 스크립트가 그 값을 HTML 의 해당 id 안에 넣는다.

    python3 tools/prerender_en.py            # node 실행 + 주입
    python3 tools/prerender_en.py --check    # 주입하지 않고 어긋난 페이지만 보고

중첩 태그(#lots 처럼 div 안에 div)가 있는 칸도 깨지지 않도록 태그 깊이를 세어
닫는 위치를 찾는다. 결과: JS 를 실행하지 않는 크롤러·미리보기·JS 꺼진 방문자도
$0 이 아니라 실제 계산 결과와 연도별 표를 본다. 브라우저에서 JS 가 뜨면 같은
값으로 다시 그리므로 숫자가 튀지 않는다.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = Path("/workspace/.local/lib/python3.12/site-packages/playwright/driver/node")


def node_binary() -> str:
    if NODE.exists():
        return str(NODE)
    for name in ("node", "nodejs"):
        from shutil import which

        found = which(name)
        if found:
            return found
    raise SystemExit("node 실행 파일을 찾지 못했습니다 (tools/prerender_en.js 실행에 필요).")


def set_inner(html: str, element_id: str, inner: str) -> tuple[str, bool]:
    """id 요소의 내용만 바꾼다. 같은 태그가 안에 있어도 깊이를 세어 닫는다."""
    open_re = re.compile(
        r"<(?P<tag>[a-zA-Z][\w-]*)\b[^>]*\bid=\"" + re.escape(element_id) + r"\"[^>]*>"
    )
    m = open_re.search(html)
    if not m:
        return html, False

    tag = m.group("tag")
    inner_start = m.end()
    depth = 1
    token = re.compile(r"<(/?)" + re.escape(tag) + r"\b[^>]*>", re.I)
    pos = inner_start
    while True:
        t = token.search(html, pos)
        if not t:
            return html, False
        if t.group(1):
            depth -= 1
            if depth == 0:
                return html[:inner_start] + inner + html[t.start():], True
        else:
            depth += 1
        pos = t.end()


def main() -> int:
    check_only = "--check" in sys.argv
    out = Path(tempfile.gettempdir()) / "prerender-en.json"
    subprocess.run([node_binary(), str(ROOT / "tools" / "prerender_en.js"), str(out)], check=True)
    pages = json.loads(out.read_text(encoding="utf-8"))

    problems: list[str] = []
    filled = 0
    for name, values in sorted(pages.items()):
        path = ROOT / name
        html = path.read_text(encoding="utf-8")
        original = html
        missing = []
        for element_id, inner in values.items():
            html, ok = set_inner(html, element_id, inner)
            if not ok:
                missing.append(element_id)
            else:
                filled += 1
        if missing:
            problems.append(f"{name}: 주입 실패 {', '.join(missing)}")
        if html != original and not check_only:
            path.write_text(html, encoding="utf-8")

    if problems:
        print("\n".join(problems))
        return 1
    print(("checked" if check_only else "prerendered") + f" {len(pages)} English pages, {filled} values")
    return 0


if __name__ == "__main__":
    sys.exit(main())
