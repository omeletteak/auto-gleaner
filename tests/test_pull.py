from datetime import date, datetime

from auto_gleaner.fanbox_api import PostSummary
from auto_gleaner.local_index import LocalIndex, OwnedPost
from auto_gleaner.pull import plan


def post(pid: str, day: int, restricted: bool = False) -> PostSummary:
    return PostSummary(
        id=pid,
        title="t",
        creator_id="alice",
        user_name="Alice",
        published=datetime.fromisoformat(f"2026-12-{day:02d}T12:00:00+09:00"),
        restricted=restricted,
    )


def test_plan_stops_before_since_and_keeps_same_day() -> None:
    local = LocalIndex({"10": OwnedPost("10", "Alice-PixivFanbox", date(2026, 12, 5))})
    consumed: list[str] = []

    def gen():  # type: ignore[no-untyped-def]
        for p in [
            post("13", 7),
            post("12", 6, restricted=True),
            post("11", 5),
            post("10", 5),
            post("9", 4),
            post("8", 3),
        ]:
            consumed.append(p.id)
            yield p

    r = plan(gen(), local, since=date(2026, 12, 5))
    assert [p.id for p in r.new] == ["13", "11"]
    assert [p.id for p in r.restricted] == ["12"]
    assert r.owned_seen == 1
    assert r.reached_since
    assert "8" not in consumed  # 基準日より前に達したら先を読まない


def test_plan_without_since_reads_all() -> None:
    r = plan([post("2", 2), post("1", 1)], LocalIndex(), since=None)
    assert [p.id for p in r.new] == ["2", "1"]
    assert not r.reached_since


# --- save_post ---
import time  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

import pytest  # noqa: E402

from auto_gleaner.fanbox_api import FanboxStop  # noqa: E402
from auto_gleaner.local_index import scan  # noqa: E402
from auto_gleaner.post_files import SaveOptions  # noqa: E402
from auto_gleaner.pull import save_post  # noqa: E402


class FakeClient:
    def __init__(self, post: dict[str, Any], fail_on: str | None = None) -> None:
        self.post = post
        self.fail_on = fail_on
        self.downloaded: list[str] = []

    def get_post(self, post_id: str) -> dict[str, Any]:
        return self.post

    def download(self, url: str, dest: Path) -> int:
        if self.fail_on and url.endswith(self.fail_on):
            raise FanboxStop("HTTP 429")
        self.downloaded.append(url)
        dest.write_bytes(b"x" * 10)
        return 10


def _post() -> dict[str, Any]:
    return {
        "id": "555",
        "title": "t",
        "type": "image",
        "creatorId": "a",
        "user": {"name": "A"},
        "publishedDatetime": "2026-12-02T12:00:00+09:00",
        "coverImageUrl": None,
        "body": {
            "text": "",
            "images": [
                {"id": "1", "extension": "png", "originalUrl": "https://downloads.fanbox.cc/1.png"},
                {"id": "2", "extension": "png", "originalUrl": "https://downloads.fanbox.cc/2.png"},
            ],
        },
    }


@pytest.fixture(autouse=True)
def jst(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    time.tzset()


def test_save_post_writes_files_and_is_owned_after(tmp_path: Path) -> None:
    r = save_post(FakeClient(_post()), tmp_path, "555", SaveOptions())
    assert (r.files, r.skipped, r.bytes) == (2, 0, 20)
    assert scan(tmp_path).has("555")
    assert not list(tmp_path.rglob("*.part"))


def test_save_post_skips_existing(tmp_path: Path) -> None:
    save_post(FakeClient(_post()), tmp_path, "555", SaveOptions())
    c = FakeClient(_post())
    r = save_post(c, tmp_path, "555", SaveOptions())
    assert (r.files, r.skipped) == (0, 2)
    assert c.downloaded == []


def test_save_post_failure_leaves_nothing(tmp_path: Path) -> None:
    with pytest.raises(FanboxStop):
        save_post(FakeClient(_post(), fail_on="2.png"), tmp_path, "555", SaveOptions())
    assert not scan(tmp_path).has("555")
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []
