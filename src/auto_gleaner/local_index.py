"""手元の保存フォルダを走査して、所持済みの Fanbox 投稿 ID を集める。

前提とする拡張の命名ルール:
    {user}-PixivFanbox/{user}-{date}-{title}-{postid}-{index}.{ext}
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

USER_DIR_SUFFIX = "-PixivFanbox"

# 拡張子を除いたファイル名の末尾 "-<postid>-<index>"
_TAIL_RE = re.compile(r"-(?P<postid>\d+)-(?P<index>\d+)$")
# "{user}-YYYY-MM-DD-" の日付部分
_DATE_RE = re.compile(r"-(?P<date>\d{4}-\d{2}-\d{2})-")


@dataclass
class OwnedPost:
    post_id: str
    user_dir: str
    date: date | None
    files: int = 0


@dataclass
class LocalIndex:
    posts: dict[str, OwnedPost] = field(default_factory=dict)

    def has(self, post_id: str) -> bool:
        return post_id in self.posts

    def newest_date(self) -> date | None:
        dates = [p.date for p in self.posts.values() if p.date is not None]
        return max(dates) if dates else None


def parse_file_name(name: str) -> tuple[str, date | None] | None:
    """ファイル名から (投稿 ID, 投稿日) を取り出す。命名ルールに合わなければ None。"""
    stem = name.rsplit(".", 1)[0] if "." in name else name
    tail = _TAIL_RE.search(stem)
    if not tail:
        return None
    head = stem[: tail.start()]
    posted: date | None = None
    m = _DATE_RE.search(head + "-")
    if m:
        try:
            posted = date.fromisoformat(m.group("date"))
        except ValueError:
            posted = None
    return tail.group("postid"), posted


def scan(root: Path) -> LocalIndex:
    """root 以下の `*-PixivFanbox` フォルダを走査する。"""
    index = LocalIndex()
    for user_dir in sorted(p for p in root.rglob(f"*{USER_DIR_SUFFIX}") if p.is_dir()):
        for f in user_dir.iterdir():
            if not f.is_file():
                continue
            parsed = parse_file_name(f.name)
            if parsed is None:
                continue
            post_id, posted = parsed
            owned = index.posts.get(post_id)
            if owned is None:
                owned = OwnedPost(post_id=post_id, user_dir=user_dir.name, date=posted)
                index.posts[post_id] = owned
            elif owned.date is None:
                owned.date = posted
            owned.files += 1
    return index
