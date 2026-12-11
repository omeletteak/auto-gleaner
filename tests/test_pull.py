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
