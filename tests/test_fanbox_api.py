import io
import json
import urllib.error
from http.cookiejar import MozillaCookieJar
from pathlib import Path
from typing import Any

import pytest

from auto_gleaner.fanbox_api import FanboxClient, FanboxStop, PostSummary, load_cookies

# 架空の値のみ（実データではない）
COOKIES = (
    "# Netscape HTTP Cookie File\n.fanbox.cc\tTRUE\t/\tTRUE\t0\tFANBOXSESSID\tdummy-session-value\n"
)


class FakeResp:
    def __init__(self, body: bytes, ctype: str = "application/json") -> None:
        self._body = body
        self.headers = {"Content-Type": ctype}

    def __enter__(self) -> "FakeResp":
        return self

    def __exit__(self, *a: object) -> None:
        return None

    def read(self) -> bytes:
        return self._body


def item(pid: str, dt: str, restricted: bool = False) -> dict[str, Any]:
    return {
        "id": pid,
        "title": f"t{pid}",
        "creatorId": "alice",
        "user": {"name": "Alice"},
        "publishedDatetime": dt,
        "isRestricted": restricted,
    }


class Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, s: float) -> None:
        self.slept.append(s)
        self.now += s


def make_client(responses: list[Any], clock: Clock | None = None) -> tuple[FanboxClient, list[str]]:
    urls: list[str] = []
    clock = clock or Clock()

    def opener(req: Any, timeout: float) -> Any:
        urls.append(req.full_url)
        r = responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    c = FanboxClient(
        MozillaCookieJar(), interval=3.0, opener=opener, clock=clock.time, sleep=clock.sleep
    )
    return c, urls


def page(items: list[dict[str, Any]], next_url: str | None) -> FakeResp:
    return FakeResp(json.dumps({"body": {"items": items, "nextUrl": next_url}}).encode())


def test_load_cookies_ok(tmp_path: Path) -> None:
    f = tmp_path / "cookies.txt"
    f.write_text(COOKIES)
    jar = load_cookies(f)
    assert any(c.name == "FANBOXSESSID" for c in jar)


def test_load_cookies_missing_session_does_not_leak_values(tmp_path: Path) -> None:
    f = tmp_path / "cookies.txt"
    f.write_text("# Netscape HTTP Cookie File\n.example.com\tTRUE\t/\tTRUE\t0\tother\tsecret-xyz\n")
    with pytest.raises(FanboxStop) as e:
        load_cookies(f)
    assert "secret-xyz" not in str(e.value)


def test_pagination_and_interval() -> None:
    clock = Clock()
    nxt = "https://api.fanbox.cc/post.listSupporting?limit=2&maxId=2"
    c, urls = make_client(
        [
            page(
                [item("3", "2026-12-03T10:00:00+09:00"), item("2", "2026-12-02T10:00:00+09:00")],
                nxt,
            ),
            page([item("1", "2026-12-01T10:00:00+09:00")], None),
        ],
        clock,
    )
    ids = [p.id for p in c.iter_supporting(limit=2, max_pages=5)]
    assert ids == ["3", "2", "1"]
    assert urls[1] == nxt
    assert clock.slept == [3.0]
    assert c.request_count == 2


def test_max_pages() -> None:
    nxt = "https://api.fanbox.cc/post.listSupporting?maxId=1"
    c, _ = make_client([page([item("2", "2026-12-02T10:00:00+09:00")], nxt)])
    assert [p.id for p in c.iter_supporting(max_pages=1)] == ["2"]
    assert c.request_count == 1


@pytest.mark.parametrize("code", [401, 403, 429])
def test_http_errors_stop(code: int) -> None:
    err = urllib.error.HTTPError("https://api.fanbox.cc/x", code, "x", {}, io.BytesIO())  # type: ignore[arg-type]
    c, _ = make_client([err])
    with pytest.raises(FanboxStop, match=str(code)):
        list(c.iter_supporting())


def test_html_response_stops() -> None:
    c, _ = make_client([FakeResp(b"<html>challenge</html>", "text/html")])
    with pytest.raises(FanboxStop, match="Cloudflare"):
        list(c.iter_supporting())


def test_refuses_other_hosts() -> None:
    c, urls = make_client([])
    with pytest.raises(FanboxStop):
        c.get_json("https://evil.example.com/x")
    assert urls == []


def test_post_summary_url() -> None:
    p = PostSummary.from_item(item("42", "2026-12-01T00:00:00+09:00"))
    assert p.url == "https://www.fanbox.cc/@alice/posts/42"


class FakeStream(FakeResp):
    def __init__(self, body: bytes, ctype: str = "image/png") -> None:
        super().__init__(body, ctype)
        self._buf = io.BytesIO(body)

    def read(self, n: int = -1) -> bytes:  # type: ignore[override]
        return self._buf.read(n)


def test_download_writes_file(tmp_path: Path) -> None:
    c, _ = make_client([FakeStream(b"PNGDATA" * 100)])
    dest = tmp_path / "a.png"
    assert c.download("https://downloads.fanbox.cc/images/post/1/a.png", dest) == 700
    assert dest.read_bytes() == b"PNGDATA" * 100


def test_download_refuses_api_and_other_hosts(tmp_path: Path) -> None:
    c, urls = make_client([])
    for url in ["https://api.fanbox.cc/x", "https://evil.example.com/a.png"]:
        with pytest.raises(FanboxStop):
            c.download(url, tmp_path / "a.png")
    assert urls == []


def test_download_html_stops(tmp_path: Path) -> None:
    c, _ = make_client([FakeStream(b"<html>", "text/html; charset=utf-8")])
    with pytest.raises(FanboxStop, match="Cloudflare"):
        c.download("https://downloads.fanbox.cc/a.png", tmp_path / "a.png")


def test_file_requests_have_no_origin_and_errors_name_the_host(tmp_path: Path) -> None:
    seen: list[Any] = []
    err = urllib.error.HTTPError("https://pixiv.pximg.net/x", 403, "x", {}, io.BytesIO())  # type: ignore[arg-type]

    def opener(req: Any, timeout: float) -> Any:
        seen.append(req)
        raise err

    c = FanboxClient(MozillaCookieJar(), opener=opener, sleep=lambda s: None)
    with pytest.raises(FanboxStop) as e:
        c.download("https://pixiv.pximg.net/fanbox/cover/a.jpeg?secret=1", tmp_path / "a")
    assert "pixiv.pximg.net/fanbox/cover/a.jpeg" in str(e.value)
    assert "secret" not in str(e.value)
    assert seen[0].get_header("Origin") is None
    assert seen[0].get_header("Referer") == "https://www.fanbox.cc/"
