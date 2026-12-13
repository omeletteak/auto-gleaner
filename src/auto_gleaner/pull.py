"""手元にない新着投稿を探して保存する。"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from .fanbox_api import FanboxStop, PostSummary
from .local_index import LocalIndex
from .post_files import SaveOptions, file_name, plan_files


@dataclass
class PullPlan:
    new: list[PostSummary] = field(default_factory=list)
    restricted: list[PostSummary] = field(default_factory=list)
    owned_seen: int = 0
    reached_since: bool = False


def plan(posts: Iterable[PostSummary], local: LocalIndex, since: date | None) -> PullPlan:
    """新しい順の投稿列を、基準日より前に達するまで読み、未所持のものを集める。

    基準日と同じ日の投稿は ID で判定するので取りこぼさない。
    """
    result = PullPlan()
    for post in posts:
        if since is not None and post.published.date() < since:
            result.reached_since = True
            break
        if local.has(post.id):
            result.owned_seen += 1
        elif post.restricted:
            result.restricted.append(post)
        else:
            result.new.append(post)
    return result


@dataclass
class SavedPost:
    post_id: str
    files: int
    skipped: int
    bytes: int


class _Downloader(Protocol):
    def get_post(self, post_id: str) -> dict[str, Any]: ...
    def download(self, url: str, dest: Path) -> int: ...


def save_post(client: _Downloader, root: Path, post_id: str, opts: SaveOptions) -> SavedPost:
    """1 投稿ぶんを保存する。

    途中で止まっても「所持済み」に見えないよう、全ファイルを `.part` で受け取ってから
    最後にまとめて本来の名前へ変える（走査は `.part` を無視する）。
    """
    post = client.get_post(post_id)
    planned = plan_files(post, opts)
    root_resolved = root.resolve()
    staged: list[tuple[Path, Path]] = []
    result = SavedPost(post_id, 0, 0, 0)
    try:
        for f in planned:
            dest = root / file_name(post, f, opts)
            if not dest.resolve().is_relative_to(root_resolved):
                raise FanboxStop(f"保存先がフォルダの外になるため止めました: {dest.name}")
            if dest.exists():
                result.skipped += 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".part")
            staged.append((tmp, dest))
            if f.text is not None:
                data = f.text.encode("utf-8")
                tmp.write_bytes(data)
                result.bytes += len(data)
            elif f.url:
                result.bytes += client.download(f.url, tmp)
    except BaseException:
        for tmp, _ in staged:
            tmp.unlink(missing_ok=True)
        raise
    for tmp, dest in staged:
        tmp.replace(dest)
        result.files += 1
    return result
