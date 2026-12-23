"""Deploy-time slimming of article pages (runs on dist/ only, never on the checkout).

Every article block carries its Chinese and its English text again in data-zh / data-en.
The generators need both, readers do not: the page language comes from the address
(DN.detectLang), and DN.applyTextOnly rewrites an element only when its visible text is the
OTHER language's. Those attributes are more than half of an article's HTML, so the copy
Vercel serves drops them everywhere except on such an element.

/admin/edit exports the page it loaded, so it must never load a slim page: the untouched
page is kept in admin/source/, and a slim page says so on <html> (SLIM_MARK).
"""
from __future__ import annotations

from html.parser import HTMLParser
import re

from _html_scan import attribute_spans

ARTICLE = re.compile(r'(?:(en|zh-hans)/)?blog/([a-z0-9][a-z0-9-]*)\.html')
SLIM_MARK = 'data-dn-slim'
VOID = frozenset('area base br col embed hr img input link meta source track wbr'.split())


def article_language(relative: str) -> str | None:
    """'zh' or 'en' for an article page that carries the bilingual attributes, else None."""
    match = ARTICLE.fullmatch(relative)
    if not match or match.group(2) == 'index':
        return None
    return 'en' if match.group(1) == 'en' else 'zh'


class _Texts(HTMLParser):
    """Collect (offset, start tag, attributes, textContent) of every bilingual element."""

    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.lines = [0]
        for line in html.split('\n'):  # as HTMLParser counts them
            self.lines.append(self.lines[-1] + len(line) + 1)
        self.stack: list[tuple[str, dict | None]] = []
        self.open: list[dict] = []
        self.found: list[dict] = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        names = dict(reversed(attrs))
        entry = None
        if tag not in VOID and ('data-zh' in names or 'data-en' in names):
            line, column = self.getpos()
            entry = {'at': self.lines[line - 1] + column, 'tag': self.get_starttag_text(),
                     'attrs': names, 'text': [], 'closed': False}
            self.open.append(entry)
            self.found.append(entry)
        if tag not in VOID:
            self.stack.append((tag, entry))

    def handle_startendtag(self, tag, attrs):
        pass  # void element, or an SVG leaf without text

    def handle_endtag(self, tag):
        if not any(name == tag for name, _ in self.stack):
            return
        while self.stack:
            name, entry = self.stack.pop()
            if entry is not None:
                self.open.remove(entry)
                # Closed by another element's end tag: the browser's tree may differ, keep it.
                entry['closed'] = name == tag
            if name == tag:
                return

    def handle_data(self, data):
        for entry in self.open:
            entry['text'].append(data)


def _redundant(entry: dict, language: str) -> bool:
    """True when applyTextOnly(language) would leave this element as it is."""
    if not entry['closed']:
        return False

    def plain(key):
        value = entry['attrs'].get(key) or ''
        return ''.join((value if 'data-dn-text-only' in entry['attrs'] else re.sub(r'<[^>]+>', '', value)).split())

    shown = ''.join(''.join(entry['text']).split())
    own, other = ('data-en', 'data-zh') if language == 'en' else ('data-zh', 'data-en')
    return shown == plain(own) or shown != plain(other)


def slim(html: str, language: str) -> str:
    if '\r' in html:
        html = html.replace('\r\n', '\n')
    pieces, last = [], 0
    for entry in _Texts(html).found:
        tag, at = entry['tag'], entry['at']
        if html[at:at + len(tag)] != tag:
            raise ValueError('Start tag offsets do not match the page')
        if not _redundant(entry, language):
            continue
        spans = attribute_spans(tag)
        cuts = sorted((spans[name][0], spans[name][1]) for name in ('data-zh', 'data-en') if name in spans)
        for start, end in cuts:
            while tag[start - 1].isspace():
                start -= 1
            pieces.append(html[last:at + start])
            last = at + end
    if not pieces:
        return html
    result = ''.join(pieces) + html[last:]
    marked, count = re.subn(r'<html\b', f'<html {SLIM_MARK}', result, count=1)
    if count != 1:
        raise ValueError('Page has no <html> tag')
    return marked
