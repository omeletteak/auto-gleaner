# `auto-gleaner pull` 設計メモ

PixivFanboxDownloader（以下「拡張」）で保存したフォルダを git の作業ツリーのように扱い、
支援中クリエイターの新着のうち**手元にまだない投稿だけ**を取ってくるためのメモ。
推測と確認済みの事実を分けて書く。

## 方針

- 拡張本体には手を入れない。auto-gleaner のサブコマンドとして実装する
- 「所持済み」の判定は手元のファイル名から投稿 ID を読み取って行う（ファイルシステムが正）
- Fanbox へのアクセスは最小限・低頻度にする（アカウント停止のリスクがあるため）
  - リクエストは直列のみ。既定の間隔は 3 秒、1 回の実行で取得するページ数にも上限を設ける
  - 401 / 403 / 429 や Cloudflare のチャレンジページを受けたら、リトライせずにその場で止める
- 認証はブラウザから書き出した `cookies.txt`（Netscape 形式）を読む。Cookie の値はログに出さない

## 所持済み判定（ローカル走査）

ken さんの拡張の命名ルール（画像・画像以外とも）:

```
{user}-PixivFanbox/{user}-{date}-{title}-{postid}-{index}
```

- 日付は `YYYY-MM-DD`
- 拡張は `{index}` を既定で 3 桁ゼロ埋めする（本文 txt は index 0 なので `-000`）
- ファイル名（拡張子を除く）の末尾 `-<数字>-<数字>` を `{postid}-{index}` とみなす。
  タイトルに `-` や数字が含まれても、末尾から読むので影響しない
- `{user}-PixivFanbox` で終わるフォルダの中だけを見る

## 新着の取得

拡張のソース（`src/ts/API.ts`, `src/ts/InitHomePage.ts`, v5.1.1）で確認したこと:

- 支援中クリエイターの投稿一覧: `GET https://api.fanbox.cc/post.listSupporting?limit=N`
- 応答は `{"body": {"items": [...], "nextUrl": "..." | null}}`。次ページは `nextUrl` をそのまま叩く
- 各 item には `id`, `title`, `publishedDatetime`, `creatorId`, `user.name`, `isRestricted` などがある
- 拡張はブラウザのページ内から `credentials: 'include'` で叩いている（Cookie は `FANBOXSESSID`）

止める条件:

1. 投稿の `publishedDatetime` の日付が「基準日」より前になったら止める
   - 基準日は手元で一番新しい投稿の日付（`--since YYYY-MM-DD` で上書き可）
   - 同じ日の投稿は ID で所持判定するので取りこぼさない
2. `--max-pages`（既定 3）ページ読んだら止める
3. `nextUrl` が無くなったら止める

## 保存（F2）

- 投稿ごとに `post.info?postId=` を 1 回、ファイルごとに 1 回ダウンロード。すべて同じ間隔制御を通る
- 接続先は api.fanbox.cc（API）、downloads.fanbox.cc（画像・添付）、pixiv.pximg.net（表紙）だけに限定
- ファイルとその順番は拡張の `SaveData.parsePost` に合わせる: 表紙が index 0、本文中の画像・添付が 1 から。
  txt は index 0 で、リンク（と `--save-text` 時は本文）がある投稿だけ。コメントは保存しない
- 名前は `FileName.getFileName` に合わせる: 禁止文字は全角に、各階層の先頭・末尾の `.` は `．` に。日付は PC のローカル時刻
- 古い順に保存する。新しい順だと、途中で止まった場合に次回の基準日がずれて古い未保存分を取りこぼすため

ken さんの環境で確認したこと（2026-12-13）:

- 拡張の出力は `{index}` ゼロ埋めなし（`-0`, `-1` …）。表紙（index 0、`.jpeg`）あり。txt なし
- ブラウザ外（urllib）から `cookies.txt` だけで `post.listSupporting` が通った（Cloudflare のチャレンジなし）

## 未確認

- [ ] downloads.fanbox.cc からの画像取得が `cookies.txt` だけで通るか
- [ ] `limit` の上限値（拡張はトップページで 300 を使っている）
- [ ] 支援プラン外の投稿が一覧でどう見えるか（`isRestricted` の扱い）

## 段階

| | 内容 |
|---|---|
| F1 | ローカル走査、新着一覧の取得、`pull --dry-run`（ダウンロードはしない） |
| F2 | 新着投稿の画像・添付・本文 txt を拡張と同じ名前で保存 |
| F3 | 定期実行（タスクスケジューラ）と、保存後に privatter 後処理（`run`）へつなぐ |
