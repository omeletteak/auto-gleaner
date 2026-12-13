# auto-gleaner

[PixivFanboxDownloader](https://github.com/xuejianxianzun/PixivFanboxDownloader) で保存した Fanbox 投稿フォルダを後処理するローカル CLI です。
投稿本文の `.txt` に書かれた Privatter+（`https://privatter.me/page/...`）の URL とパスワードを読み取り、ページの原寸画像を `.txt` と同じフォルダに保存します。

また `pull` で、支援中クリエイターの新着のうち手元にまだない投稿だけを探します（git の fetch のような差分取得。設計は [docs/fanbox-pull.md](docs/fanbox-pull.md)）。

PixivFanboxDownloader 本体には手を入れない、独立したツールです。

> 開発中です。現在は M0（雛形）の段階で、`run` はまだ動きません。

## 必要なもの

- Python 3.12 以上
- [uv](https://docs.astral.sh/uv/)
- Windows 11（後で Linux / ARM にも対応予定）

## セットアップ

```powershell
git clone <このリポジトリ>
cd auto-gleaner
uv sync --locked   # uv.lock と一致しない場合は失敗する
```

## 使い方（予定）

```powershell
uv run auto-gleaner run "C:\path\to\fanbox" --dry-run   # 抽出結果の確認のみ
uv run auto-gleaner run "C:\path\to\fanbox"             # 本処理
uv run auto-gleaner run "C:\path\to\fanbox" --verbose   # 詳細ログ
```

設定は `config.example.toml` を `config.toml` にコピーして編集します。

### 新着の差分確認（`pull`）

拡張の命名ルールが `{user}-PixivFanbox/{user}-{date}-{title}-{postid}-{index}` であることが前提です（ファイル名の末尾から投稿 ID を読み取って所持済みを判定します）。

```powershell
uv run auto-gleaner pull "C:\path\to\fanbox" --cookies "C:\path\to\cookies.txt" --dry-run  # 一覧だけ
uv run auto-gleaner pull "C:\path\to\fanbox" --cookies "C:\path\to\cookies.txt"            # 保存する
```

- `cookies.txt` は fanbox.cc にログインしたブラウザから Netscape 形式で書き出したもの。同梱の自作拡張 [tools/fanbox-cookie-exporter](tools/fanbox-cookie-exporter/README.md) で `ダウンロード\fanbox-cookies.txt` に書き出せます。リポジトリの中には置かないでください
- アカウント保護のため、リクエストは直列で 3 秒おき（`--interval`、2 秒未満にはできません）、一覧は 3 ページまで（`--max-pages`）です
- 401 / 403 / 429 や Cloudflare の確認ページが返ったら、リトライせずに止まります
- 手元で一番新しい投稿の日付より前には遡りません。`--since YYYY-MM-DD` で変えられます
- 保存は古い順に、1 回 20 投稿まで（`--max-posts`）。ファイル名は拡張と同じ規則（`--name-rule`、`--zero-pad`）
- 表紙画像を index 0 として保存します（`--no-cover` で無効）。本文 txt は、拡張の既定と同じくリンクがある投稿だけリンクを書き出します（`--save-text` で本文も）
- 1 投稿のファイルはすべて `.part` で受け取ってから最後に名前を変えるので、途中で止まっても中途半端な投稿が「所持済み」扱いになりません
- 支援プラン外で本文が見られない投稿は保存しません

## 開発

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

- OS 固有の処理は `src/auto_gleaner/platform.py` にだけ書く。パスはすべて `pathlib`。
- 実データ（txt、HTML、cookies、パスワード）はコミットしない。`tests/fixtures/` には匿名化したものだけを置く。

## 依存パッケージの方針（サプライチェーン対策）

- 実行時の依存は最小限にする。標準ライブラリで足りるものは標準ライブラリを使う（現在、実行時の依存はゼロ）
- 追加するのは、広く使われていて保守が続いている有名なパッケージだけにする。追加前に PyPI で正確な名前、配布元、リポジトリを確認する（綴りの似た偽パッケージに注意）
- `uv.lock` をコミットし、全パッケージをバージョンと sha256 ハッシュで固定する。インストールは `uv sync --locked` で行う
- `pyproject.toml` の `exclude-newer = "7 days"` で、公開から7日たっていない版は使わない（乗っ取りで公開された悪性版を避けるため）
- 依存を足すときは、何が推移的に入るかを `uv tree` で確認する
- ネイティブコードを含むパッケージや、利用者の少ないパッケージ（例: ブラウザ Cookie を読む rookiepy）は、採用前に個別に判断する

## マイルストーン

| | 内容 | 状態 |
|---|---|---|
| M0 | リポジトリの雛形 | 完了 |
| M1 | 走査、URL・パスワード抽出、`--dry-run` | 未着手 |
| M2 | 公開ページの画像ダウンロードと状態管理 | 未着手 |
| M3 | cookies.txt 対応 | 未着手 |
| M4 | パスワード自動解除（`docs/privatter-notes.md` の調査後） | 未着手 |
| M5 | ブラウザ Cookie 直接読み込み、Linux 確認、自動実行 | 任意 |

Fanbox 差分取得（`pull`）:

| | 内容 | 状態 |
|---|---|---|
| F1 | ローカル走査、新着一覧の取得、`pull --dry-run` | 完了（実機確認済み） |
| F2 | 新着投稿の画像・添付・本文 txt を拡張と同じ名前で保存 | 実装済み・実機確認待ち |
| F3 | 定期実行と、保存後の Privatter 後処理への連携 | 未着手 |

## 動作確認の手順

### M0

```powershell
uv sync --locked
uv run auto-gleaner --version          # => auto-gleaner 0.0.1
uv run auto-gleaner run . --dry-run    # => 「まだ実装されていません」と表示され終了コード 2
uv run ruff check .
uv run pytest                 # => すべて passed
```

### F1（`pull --dry-run`）

```powershell
uv run pytest                 # => すべて passed
# 1. 拡張で何件か保存済みのフォルダを指定して実行
uv run auto-gleaner pull "C:\path\to\fanbox" --cookies "C:\path\to\cookies.txt" --dry-run
```

1. 1 行目の「手元の投稿: N 件 / 基準日: YYYY-MM-DD」が手元の状況と合っている
2. 最後の行の「リクエスト N 回」が 1〜3 回程度に収まっている
3. `[新着]` に出た投稿が、実際に手元にない投稿だけになっている
4. 保存済みの投稿を 1 つ別の場所へ移してから `--since` にその日付を指定して実行すると、その投稿が `[新着]` に出る
5. 中断した場合は、表示された理由（HTTP 403 / Cloudflare など）を教えてください。Cookie の値は表示されません

### F2（`pull` で保存）

```powershell
uv run pytest                 # => すべて passed
uv run auto-gleaner pull "C:\path\to\fanbox" --cookies "C:\path\to\cookies.txt" --dry-run
uv run auto-gleaner pull "C:\path\to\fanbox" --cookies "C:\path\to\cookies.txt"
uv run auto-gleaner pull "C:\path\to\fanbox" --cookies "C:\path\to\cookies.txt" --dry-run
```

1. 1 回目の dry-run で出た `[新着]` の件数だけ `[保存]` 行が出る
2. 保存されたファイル名が、拡張で保存したものと同じ形（`{user}-PixivFanbox/{user}-{date}-{title}-{postid}-{index}.{ext}`）になっている。表紙は index 0
3. `.part` で終わるファイルが残っていない
4. 2 回目の dry-run で「未所持 0 件」になる
5. 画像が開ける

### Cookie 書き出し拡張（tools/fanbox-cookie-exporter）

1. `tools/fanbox-cookie-exporter/README.md` の手順で拡張を読み込み、ボタンを押す
2. 「書き出しました（N 件: …FANBOXSESSID…）」と出て、ダウンロードフォルダに `fanbox-cookies.txt` ができる。値は表示されない
3. ログアウトした状態で押すと「FANBOXSESSID がありません」と出て、ファイルは作られない
4. そのファイルを `--cookies` に渡して F1 の手順が動く

## ライセンス

MIT
