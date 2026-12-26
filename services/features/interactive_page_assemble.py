"""Assemble planned lesson pages into one self-contained HTML document."""

from __future__ import annotations

import html
import re

_HTML = re.compile(r"<html[\s>]", re.IGNORECASE)
_SHELL_STYLE = """
html,body{margin:0;height:100%;font-family:sans-serif;background:#f6f3ea;color:#1b2430}
.deck{height:100%;display:flex;flex-direction:column}
.bar{display:flex;justify-content:space-between;align-items:center;padding:12px 16px;background:#1f4080;color:#fff}
.bar button{border:0;border-radius:8px;padding:8px 12px;font-size:16px}
.page{display:none;border:0;width:100%;flex:1;background:#fff}
.page.on{display:block}
""".strip()
_SHELL_SCRIPT = """
(function(){
  var pages=[].slice.call(document.querySelectorAll('.page'));
  var label=document.getElementById('mg-page-label');
  var index=0;
  function show(next){
    index=Math.max(0,Math.min(pages.length-1,next));
    pages.forEach(function(page,i){page.classList.toggle('on',i===index);});
    if(label) label.textContent=(index+1)+' / '+pages.length;
  }
  document.getElementById('mg-prev').onclick=function(){show(index-1);};
  document.getElementById('mg-next').onclick=function(){show(index+1);};
  show(0);
})();
""".strip()


def _page_document(heading: str, raw: str) -> str:
    """Keep a full page document, or wrap a fragment so the iframe can run it."""
    text = raw.strip()
    if _HTML.search(text):
        return text
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(heading)}</title></head><body>{text}</body></html>"
    )


def assemble_lesson_pages(title: str, language: str, titles: list[str], sections: dict[int, str]) -> str:
    """Build one navigable document. Each lesson page stays isolated in its own frame."""
    pages: list[str] = []
    for index, heading in enumerate(titles, start=1):
        document = _page_document(heading, sections.get(index, ""))
        pages.append(
            f'<iframe class="page" data-page="{index}" title="{html.escape(heading, quote=True)}" '
            f'srcdoc="{html.escape(document, quote=True)}"></iframe>'
        )
    previous, following = ("上一页", "下一页") if language.startswith("zh") else ("Previous", "Next")
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title><style>{_SHELL_STYLE}</style></head>"
        "<body><div class='deck'><div class='bar'>"
        f"<button type='button' id='mg-prev'>{previous}</button>"
        "<span id='mg-page-label'></span>"
        f"<button type='button' id='mg-next'>{following}</button>"
        f"</div>{''.join(pages)}</div><script>{_SHELL_SCRIPT}</script></body></html>"
    )
