from datetime import date
from pathlib import Path

from auto_gleaner.local_index import parse_file_name, scan


def test_parse_file_name_basic() -> None:
    assert parse_file_name("someone-2026-12-01-Title-1234567-001.png") == (
        "1234567",
        date(2026, 12, 1),
    )


def test_parse_file_name_title_with_hyphens_and_digits() -> None:
    assert parse_file_name("a-b-2025-01-31-vol-2-99-7654321-000.txt") == (
        "7654321",
        date(2025, 1, 31),
    )


def test_parse_file_name_not_matching() -> None:
    assert parse_file_name("random.png") is None
    assert parse_file_name("title-001.png") is None


def _touch(p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"")


def test_scan(tmp_path: Path) -> None:
    d = tmp_path / "Alice-PixivFanbox"
    _touch(d / "Alice-2026-11-01-foo-111-000.txt")
    _touch(d / "Alice-2026-11-01-foo-111-001.jpg")
    _touch(d / "Alice-2026-11-20-bar-222-001.png")
    _touch(tmp_path / "other" / "x-2026-12-31-z-999-001.png")  # 対象外フォルダ
    _touch(d / "notes.md")
    idx = scan(tmp_path)
    assert set(idx.posts) == {"111", "222"}
    assert idx.posts["111"].files == 2
    assert idx.newest_date() == date(2026, 11, 20)
