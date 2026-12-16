"""HTML documents that automatic site builders may inspect and rewrite.

Public and utility pages live directly in these deployed source roots. Do not
recurse into audit evidence, draft exports, package output or nested backups.
Discover the entire ordinary-file inventory before any caller starts writing.
"""
from pathlib import Path


SOURCE_ROOTS = ((), ('blog',), ('admin',), ('exam',))
ENGLISH_ROOTS = (('en',), ('en', 'blog'), ('en', 'exam'))
# Generated Korean pages: the exam section (DECISIONS D-28, _gen_exam.py) and
# the site pages (D-29, _gen_ko_pages.py); with the translated trees, they are
# included whenever the English mirror is.
KOREAN_ROOTS = (('ko',), ('ko', 'blog'), ('ko', 'exam'))
# Generated Japanese pages, from the same two generators (DECISIONS D-30).
JAPANESE_ROOTS = (('ja',), ('ja', 'blog'), ('ja', 'exam'))
# Generated zh-Hans mirror (DECISIONS D-24, _gen_hans_pages.py).
HANS_ROOTS = (('zh-hans',), ('zh-hans', 'blog'), ('zh-hans', 'exam'))


def _linked(path: Path) -> bool:
    return path.is_symlink() or getattr(path, 'is_junction', lambda: False)()


def site_html_files(root: str | Path, *, include_en: bool = True, include_hans: bool = True) -> list[Path]:
    """Return deterministic ordinary .html sources; reject linked source roots."""
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError('Site source root is not a directory')
    files = []
    for parts in SOURCE_ROOTS + (ENGLISH_ROOTS + KOREAN_ROOTS + JAPANESE_ROOTS if include_en else ()) + (HANS_ROOTS if include_hans else ()):
        directory = root
        for part in parts:
            directory = directory / part
            if _linked(directory):
                raise ValueError(f'Linked site source directory: {directory}')
        if not directory.exists():
            continue
        if not directory.is_dir():
            raise ValueError(f'Site source directory is not a directory: {directory}')
        for path in directory.glob('*.html'):
            if not path.name.endswith('.html'):
                continue
            if _linked(path) or not path.is_file():
                raise ValueError(f'Site HTML source is not an ordinary file: {path}')
            files.append(path)
    return sorted(files, key=lambda path: path.relative_to(root).as_posix())
