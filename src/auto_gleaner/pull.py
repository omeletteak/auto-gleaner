"""手元にない新着投稿を探す（F1 は一覧表示のみ）。"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from .fanbox_api import PostSummary
from .local_index import LocalIndex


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
