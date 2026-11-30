from __future__ import annotations

from pathlib import Path

from picturelock import gallery


def test_add_dedupes_by_content_and_merges_tags(tmp_path: Path) -> None:
    rec, new = gallery.add_bytes(b"img-a", "jpg", {"title": "Ordos city", "tags": ["ciudad"]}, tmp_path)
    assert new and (tmp_path / rec.file).read_bytes() == b"img-a"
    again, new2 = gallery.add_bytes(b"img-a", "jpg", {"title": "dup", "tags": ["fantasma"]}, tmp_path)
    assert not new2 and again.id == rec.id
    (only,) = gallery.load(tmp_path)
    assert only.tags == ["ciudad", "fantasma"] and only.title == "Ordos city"


def test_search_ranks_tags_over_text_and_unused_first(tmp_path: Path) -> None:
    a, _ = gallery.add_bytes(b"a", "jpg", {"title": "Torre vacía", "tags": ["torre"], "height": 3000}, tmp_path)
    b, _ = gallery.add_bytes(b"b", "jpg", {"title": "Casa", "query": "torre abandonada", "height": 3000}, tmp_path)
    c, _ = gallery.add_bytes(b"c", "jpg", {"title": "Torre", "tags": ["torre"], "height": 1000}, tmp_path)
    gallery.mark_used([a.id], "burbuja", root=tmp_path)
    ids = [r.id for _, r in gallery.search("torre", root=tmp_path, min_height=2000)]
    assert ids == [a.id, b.id]  # tag hit beats text hit; c filtered by height
    ids_all = [r.id for _, r in gallery.search("torre", root=tmp_path)]
    assert ids_all[:2] == [c.id, a.id]  # equal score: the unused one first


def test_credits_lines(tmp_path: Path) -> None:
    rec, _ = gallery.add_bytes(b"x", "jpg", {"title": "Ordos city.jpg", "author": "Uday Phalgun",
                                             "license": "CC BY 2.0", "page_url": "https://c/x"}, tmp_path)
    assert gallery.credits([rec.id], root=tmp_path) == "- Ordos city.jpg — Uday Phalgun — CC BY 2.0 — https://c/x"


def _add_one(args: tuple[str, str]) -> None:
    root, payload = args
    gallery.add_bytes(payload.encode(), "jpg", {"title": payload, "tags": ["race"]}, Path(root))


def test_concurrent_adds_keep_every_record(tmp_path: Path) -> None:
    """Five fetch-commons at once (2026-10-31) lost records and tore lines:
    every process did load → append → save on the same index.jsonl."""
    from multiprocessing import Pool

    payloads = [(str(tmp_path), f"img-{i:03d}") for i in range(40)]
    with Pool(8) as pool:
        pool.map(_add_one, payloads)
    records = gallery.load(tmp_path)
    assert len(records) == 40
    assert len({r.id for r in records}) == 40
    assert not list(tmp_path.glob("index.jsonl.*.tmp"))
