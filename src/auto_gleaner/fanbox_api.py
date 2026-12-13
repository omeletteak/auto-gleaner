"""Fanbox API への最小限のアクセス。

- リクエストは直列のみで、毎回 interval 秒以上あける
- 401 / 403 / 429 や Cloudflare のチャレンジを受けたらリトライせずに FanboxStop を投げる
- Cookie の値はログにも例外メッセージにも出さない
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from http.cookiejar import MozillaCookieJar
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlsplit

API_BASE = "https://api.fanbox.cc"
API_HOSTS = {"api.fanbox.cc"}
# 投稿の画像・添付（downloads.fanbox.cc）と表紙画像（pixiv.pximg.net）
FILE_HOSTS = {"downloads.fanbox.cc", "pixiv.pximg.net"}
CHUNK = 1 << 16
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
SESSION_COOKIE = "FANBOXSESSID"


class FanboxStop(Exception):
    """これ以上アクセスを続けるべきでない状態。"""


@dataclass(frozen=True)
class PostSummary:
    id: str
    title: str
    creator_id: str
    user_name: str
    published: datetime
    restricted: bool

    @property
    def url(self) -> str:
        return f"https://www.fanbox.cc/@{self.creator_id}/posts/{self.id}"

    @classmethod
    def from_item(cls, item: dict[str, Any]) -> PostSummary:
        user = item.get("user") or {}
        return cls(
            id=str(item["id"]),
            title=str(item.get("title", "")),
            creator_id=str(item.get("creatorId", "")),
            user_name=str(user.get("name", "")),
            published=datetime.fromisoformat(item["publishedDatetime"]),
            restricted=bool(item.get("isRestricted", False)),
        )


def load_cookies(path: Path) -> MozillaCookieJar:
    """Netscape 形式の cookies.txt を読む。値は表示しない。"""
    jar = MozillaCookieJar(str(path))
    try:
        jar.load(ignore_discard=True, ignore_expires=True)
    except Exception as e:  # 形式不正・読み込み失敗をまとめて扱う
        raise FanboxStop(f"cookies.txt を読めませんでした: {path}（{type(e).__name__}）") from None
    if not any(c.name == SESSION_COOKIE and c.domain.endswith("fanbox.cc") for c in jar):
        raise FanboxStop(
            f"cookies.txt に fanbox.cc の {SESSION_COOKIE} がありません。"
            "ログインした状態で書き出し直してください。"
        )
    return jar


Opener = Callable[[urllib.request.Request, float], Any]


class FanboxClient:
    def __init__(
        self,
        cookies: MozillaCookieJar,
        *,
        interval: float = 3.0,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: float = 30.0,
        opener: Opener | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._interval = interval
        self._user_agent = user_agent
        self._timeout = timeout
        self._clock = clock
        self._sleep = sleep
        self._last: float | None = None
        self.request_count = 0
        if opener is None:
            built = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))
            self._open: Opener = lambda req, timeout: built.open(req, timeout=timeout)
        else:
            self._open = opener

    def _wait(self) -> None:
        if self._last is not None:
            remain = self._interval - (self._clock() - self._last)
            if remain > 0:
                self._sleep(remain)
        self._last = self._clock()

    def _send(self, url: str, allowed: set[str], accept: str, *, api: bool) -> Any:
        parts = urlsplit(url)
        where = f"{parts.hostname}{parts.path}"  # クエリは出さない
        if parts.hostname not in allowed:
            raise FanboxStop(f"想定外のホストへのアクセスを止めました: {parts.hostname}")
        self._wait()
        headers = {
            "Accept": accept,
            "Referer": "https://www.fanbox.cc/",
            "User-Agent": self._user_agent,
        }
        if api:
            # ブラウザが fetch で API を呼ぶときと同じ。画像の取得には Origin は付かない
            headers["Origin"] = "https://www.fanbox.cc"
        req = urllib.request.Request(url, headers=headers)
        self.request_count += 1
        try:
            return self._open(req, self._timeout)
        except urllib.error.HTTPError as e:
            raise FanboxStop(f"{_explain_status(e.code)}（{where}）") from None
        except (urllib.error.URLError, OSError) as e:
            reason = getattr(e, "reason", None) or type(e).__name__
            raise FanboxStop(f"Fanbox に接続できませんでした（{reason}、{where}）") from None

    def get_json(self, url: str) -> dict[str, Any]:
        with self._send(url, API_HOSTS, "application/json, text/plain, */*", api=True) as resp:
            ctype = resp.headers.get("Content-Type", "")
            raw = resp.read()
        if "json" not in ctype:
            raise FanboxStop(_NOT_JSON)
        try:
            data = json.loads(raw)
        except ValueError:
            raise FanboxStop("応答の JSON を読めませんでした。") from None
        if not isinstance(data, dict) or "body" not in data:
            raise FanboxStop("応答の形式が想定と違います（body がありません）。")
        return data

    def download(self, url: str, dest: Path) -> int:
        """url を dest に保存し、バイト数を返す。HTML が返ったら止める。"""
        try:
            with self._send(url, FILE_HOSTS, "image/*,*/*;q=0.8", api=False) as resp:
                ctype = resp.headers.get("Content-Type", "")
                if ctype.startswith("text/html"):
                    raise FanboxStop(_NOT_JSON)
                size = 0
                with dest.open("wb") as f:
                    while chunk := resp.read(CHUNK):
                        f.write(chunk)
                        size += len(chunk)
        except (TimeoutError, ConnectionError) as e:
            raise FanboxStop(f"ダウンロードが途中で切れました（{type(e).__name__}）") from None
        return size

    def get_post(self, post_id: str) -> dict[str, Any]:
        body = self.get_json(f"{API_BASE}/post.info?{urlencode({'postId': post_id})}")["body"]
        if not isinstance(body, dict):
            raise FanboxStop("投稿データの形式が想定と違います。")
        return body

    def iter_supporting(self, *, limit: int = 50, max_pages: int = 3) -> Iterator[PostSummary]:
        """支援中クリエイターの投稿を新しい順に返す。max_pages ページで打ち切る。"""
        url: str | None = f"{API_BASE}/post.listSupporting?{urlencode({'limit': limit})}"
        pages = 0
        while url and pages < max_pages:
            data = self.get_json(url)
            pages += 1
            body = data["body"]
            for item in body.get("items") or []:
                yield PostSummary.from_item(item)
            url = body.get("nextUrl")


_NOT_JSON = (
    "想定外の応答（HTML など）が返りました。Cloudflare の確認ページの可能性があります。"
    "ブラウザで fanbox.cc を開き直し、cookies.txt を書き出し直してから、"
    "--user-agent にそのブラウザの User-Agent を指定してください。"
)


def _explain_status(code: int) -> str:
    if code == 401:
        return "HTTP 401: ログインが切れています。cookies.txt を書き出し直してください。"
    if code == 404:
        return "HTTP 404: 投稿またはファイルが見つかりません（削除された可能性があります）。"
    if code == 403:
        return (
            "HTTP 403: アクセスを拒否されました。Cookie の期限切れか、Cloudflare に"
            "ブロックされた可能性があります。時間をおいてから試してください。"
        )
    if code == 429:
        return "HTTP 429: アクセスが多すぎると言われました。しばらく（数時間）あけてください。"
    return f"HTTP {code}: Fanbox がエラーを返しました。"
