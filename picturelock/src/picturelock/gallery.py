"""Private, local image gallery — every image ever fetched for a video stays.

Image research brings back far more than one video uses (often ~30%). The rest
is not waste: it lands here, indexed, so the next video starts from a growing
catalogue instead of a cold search. The gallery lives in `picturelock/gallery/`
(gitignored — it is Bernard's local creator library, never published).

Layout:
    gallery/images/<id>.<ext>     the files (id = first 12 hex of sha256)
    gallery/index.jsonl           one JSON record per image

Record: id, file, title, source, page_url, author, license, width, height,
tags[], query, added (ISO date), used_in[] (videos that used it).

Licence and author are captured at fetch time from Wikimedia Commons'
extmetadata, so credits are always one command away.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from picturelock.ffmpeg_runner import probe_video

DEFAULT_GALLERY = Path(__file__).resolve().parents[2] / "gallery"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "videopipe-gallery/1.0 (https://github.com/BernardUriza/picturelock)"
FETCH_WIDTH = 3840          # big enough to crop a full-screen vertical frame
MIN_HEIGHT = 1800           # below this a 9:19.5 crop has to be upscaled hard


@dataclass
class Record:
    id: str
    file: str
    title: str
    source: str
    page_url: str
    author: str
    license: str
    width: int
    height: int
    tags: list[str] = field(default_factory=list)
    query: str = ""
    added: str = ""
    used_in: list[str] = field(default_factory=list)


def gallery_dir() -> Path:
    return Path(os.environ.get("PICTURELOCK_GALLERY", DEFAULT_GALLERY))


def load(root: Path | None = None) -> list[Record]:
    index = (root or gallery_dir()) / "index.jsonl"
    if not index.is_file():
        return []
    return [Record(**json.loads(line)) for line in index.read_text(encoding="utf-8").splitlines() if line.strip()]


def save(records: list[Record], root: Path | None = None) -> None:
    root = root or gallery_dir()
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / f"index.jsonl.{os.getpid()}.tmp"  # per process: two writers never share a tmp
    tmp.write_text("".join(json.dumps(asdict(r), ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    tmp.replace(root / "index.jsonl")


@contextmanager
def index_lock(root: Path | None = None) -> Iterator[None]:
    """Serialise read-modify-write of the index across processes. Several
    `fetch-commons` running at once (2026-10-31: five research agents) each did
    load → append → save and overwrote each other: torn lines, lost records,
    orphan files in images/. The lock makes every mutation see the latest index."""
    root = root or gallery_dir()
    root.mkdir(parents=True, exist_ok=True)
    with open(root / ".index.lock", "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def add_bytes(data: bytes, ext: str, meta: dict, root: Path | None = None) -> tuple[Record, bool]:
    """Store ``data`` (deduplicated by content) and index it. Returns the
    record and whether it was new; an existing image only gains the new tags."""
    root = root or gallery_dir()
    with index_lock(root):
        return _add_bytes_locked(data, ext, meta, root)


def _add_bytes_locked(data: bytes, ext: str, meta: dict, root: Path) -> tuple[Record, bool]:
    records = load(root)
    image_id = hashlib.sha256(data).hexdigest()[:12]
    for rec in records:
        if rec.id == image_id:
            rec.tags = sorted(set(rec.tags) | set(meta.get("tags", [])))
            save(records, root)
            return rec, False
    images = root / "images"
    images.mkdir(parents=True, exist_ok=True)
    path = images / f"{image_id}.{ext.lower().lstrip('.')}"
    path.write_bytes(data)
    # Measure the stored file: Commons never upscales, so for a smaller
    # original the API's "thumbwidth" (what we asked for) is not what we got.
    width, height = int(meta.get("width", 0)), int(meta.get("height", 0))
    try:
        size = probe_video(path)
    except (RuntimeError, IndexError, KeyError):
        size = {}
    if size.get("width") and size.get("height"):  # ffprobe reports 0x0 for non-images
        width, height = size["width"], size["height"]
    rec = Record(
        id=image_id,
        file=str(path.relative_to(root)),
        title=meta.get("title", ""),
        source=meta.get("source", "local"),
        page_url=meta.get("page_url", ""),
        author=meta.get("author", ""),
        license=meta.get("license", ""),
        width=width,
        height=height,
        tags=sorted(set(meta.get("tags", []))),
        query=meta.get("query", ""),
        added=meta.get("added") or date.today().isoformat(),
    )
    records.append(rec)
    save(records, root)
    return rec, True


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def _commons_pages(params: dict) -> list[dict]:
    query = {"action": "query", "format": "json", "prop": "imageinfo",
             "iiprop": "url|size|extmetadata", "iiurlwidth": FETCH_WIDTH, **params}
    data = json.loads(_get(f"{COMMONS_API}?{urllib.parse.urlencode(query)}"))
    return list((data.get("query") or {}).get("pages", {}).values())


def _strip_html(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", value or "")).strip()


def _store_commons_page(page: dict, tags: list[str], query: str, root: Path | None) -> tuple[Record, bool] | None:
    info = (page.get("imageinfo") or [None])[0]
    if not info:
        return None
    meta = info.get("extmetadata", {})
    url = info.get("thumburl") or info["url"]
    ext = Path(urllib.parse.urlparse(url).path).suffix or ".jpg"
    return add_bytes(_get(url), ext, {
        "title": page["title"].removeprefix("File:"),
        "source": "wikimedia-commons",
        "page_url": info.get("descriptionurl", ""),
        "author": _strip_html(meta.get("Artist", {}).get("value", "")),
        "license": meta.get("LicenseShortName", {}).get("value", ""),
        "width": info.get("thumbwidth") or info.get("width", 0),
        "height": info.get("thumbheight") or info.get("height", 0),
        "tags": tags,
        "query": query,
    }, root)


def fetch_commons(query: str, *, limit: int = 20, tags: list[str] | None = None,
                  min_height: int = MIN_HEIGHT, root: Path | None = None) -> list[tuple[Record, bool]]:
    """Search Commons and keep EVERY usable hit (not just the one a video
    needs): the surplus is the point."""
    tags = sorted(set((tags or []) + [t for t in re.split(r"\W+", query.lower()) if len(t) > 2]))
    known = {r.page_url for r in load(root)}
    out = []
    for page in _commons_pages({"generator": "search", "gsrnamespace": 6,
                                "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": limit}):
        info = (page.get("imageinfo") or [{}])[0]
        if info.get("height", 0) < min_height or info.get("descriptionurl") in known:
            continue
        stored = _store_commons_page(page, tags, query, root)
        if stored:
            out.append(stored)
    return out


def add_commons(title: str, *, tags: list[str] | None = None, root: Path | None = None) -> tuple[Record, bool]:
    """Add one specific Commons file (``File:...`` or bare title)."""
    title = title if title.startswith("File:") else f"File:{title}"
    pages = _commons_pages({"titles": title})
    stored = _store_commons_page(pages[0], tags or [], "", root) if pages else None
    if not stored:
        raise RuntimeError(f"not on Commons: {title}")
    return stored


def search(terms: str, *, root: Path | None = None, min_height: int = 0) -> list[tuple[int, Record]]:
    """Rank images by how many terms hit their tags (x2), title or query."""
    words = [w for w in re.split(r"\W+", terms.lower()) if w]
    ranked = []
    for rec in load(root):
        if rec.height < min_height:
            continue
        hay_tags = " ".join(rec.tags).lower()
        hay_text = f"{rec.title} {rec.query}".lower()
        score = sum(2 * (w in hay_tags) + (w in hay_text) for w in words)
        if score:
            ranked.append((score, rec))
    return sorted(ranked, key=lambda sr: (-sr[0], len(sr[1].used_in)))


def mark_used(ids: list[str], video: str, *, root: Path | None = None) -> list[Record]:
    with index_lock(root):
        records = load(root)
        hit = [r for r in records if r.id in ids]
        for rec in hit:
            if video not in rec.used_in:
                rec.used_in.append(video)
        save(records, root)
    return hit


def credits(ids: list[str], *, root: Path | None = None) -> str:
    by_id = {r.id: r for r in load(root)}
    lines = []
    for image_id in ids:
        rec = by_id[image_id]
        lines.append(f"- {rec.title} — {rec.author or 'unknown author'} — {rec.license or 'see page'} — {rec.page_url}")
    return "\n".join(lines)
