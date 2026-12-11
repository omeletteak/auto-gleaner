"""コマンドラインの入口。"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from . import __version__
from .fanbox_api import DEFAULT_USER_AGENT, FanboxClient, FanboxStop, load_cookies
from .local_index import scan
from .pull import plan

MIN_INTERVAL = 2.0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="auto-gleaner",
        description="Fanbox 投稿の .txt から Privatter+ の原寸画像を保存します。",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="ルートフォルダを走査して処理する")
    run.add_argument("root", type=Path, help="PixivFanboxDownloader の保存先フォルダ")
    run.add_argument("--dry-run", action="store_true", help="抽出結果と保存予定パスを表示するだけ")
    run.add_argument("--verbose", "-v", action="store_true", help="詳細ログを表示する")
    run.add_argument("--config", type=Path, help="config.toml のパス")

    pull = sub.add_parser("pull", help="支援中クリエイターの新着のうち、手元にない投稿を探す")
    pull.add_argument("root", type=Path, help="PixivFanboxDownloader の保存先フォルダ")
    pull.add_argument("--cookies", type=Path, required=True, help="Netscape 形式の cookies.txt")
    pull.add_argument(
        "--dry-run", action="store_true", help="新着の一覧を表示するだけ（F1 では必須）"
    )
    pull.add_argument(
        "--since",
        type=date.fromisoformat,
        help="この日付（YYYY-MM-DD）より前の投稿は見ない。既定は手元で一番新しい投稿の日付",
    )
    pull.add_argument("--max-pages", type=int, default=3, help="一覧を何ページまで読むか（既定 3）")
    pull.add_argument("--limit", type=int, default=50, help="1 ページの件数（既定 50）")
    pull.add_argument(
        "--interval",
        type=float,
        default=3.0,
        help=f"リクエスト間隔の秒数（既定 3.0、{MIN_INTERVAL} 未満は {MIN_INTERVAL} に切り上げ）",
    )
    pull.add_argument("--user-agent", default=DEFAULT_USER_AGENT, help="送信する User-Agent")
    return parser


def cmd_pull(args: argparse.Namespace) -> int:
    if not args.dry_run:
        print("ダウンロードはまだ実装されていません（F2 で実装予定）。--dry-run を付けてください。")
        return 2
    if not args.root.is_dir():
        print(f"フォルダが見つかりません: {args.root}")
        return 1

    local = scan(args.root)
    since = args.since or local.newest_date()
    print(f"手元の投稿: {len(local.posts)} 件 / 基準日: {since or 'なし（--max-pages まで読む）'}")

    try:
        jar = load_cookies(args.cookies)
        client = FanboxClient(
            jar,
            interval=max(args.interval, MIN_INTERVAL),
            user_agent=args.user_agent,
        )
        result = plan(
            client.iter_supporting(limit=args.limit, max_pages=max(args.max_pages, 1)),
            local,
            since,
        )
    except FanboxStop as e:
        print(f"中断しました: {e}")
        return 1

    for post in result.new:
        print(
            f"[新着] {post.published.date()} {post.user_name} 「{post.title}」 "
            f"id={post.id} {post.url}"
        )
    for post in result.restricted:
        print(f"[プラン外] {post.published.date()} {post.user_name} 「{post.title}」 id={post.id}")
    print(
        f"未所持 {len(result.new)} 件、プラン外 {len(result.restricted)} 件、"
        f"所持済み {result.owned_seen} 件（リクエスト {client.request_count} 回）"
    )
    if not result.reached_since:
        print(
            "注意: 基準日まで届かずに打ち切りました。"
            "--max-pages を増やすと、さらに古い投稿も見ます。"
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "run":
        print("run はまだ実装されていません（M1 で実装予定）。")
        return 2
    if args.command == "pull":
        return cmd_pull(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
