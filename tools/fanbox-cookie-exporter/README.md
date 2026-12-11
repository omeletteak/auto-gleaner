# fanbox cookie exporter（自作の Chrome 拡張）

`auto-gleaner pull` に渡す `cookies.txt` を書き出すための、自分用の最小限の Chrome 拡張です。
サードパーティの Cookie 書き出し拡張を入れずに済ませるために作りました。

- 読むのは `fanbox.cc` とそのサブドメインの Cookie だけ（`host_permissions` で制限）
- 書き出し先はダウンロードフォルダの `fanbox-cookies.txt`（毎回上書き）
- Cookie の値は画面にもコンソールにも出しません。外部への通信もしません
- 外部ライブラリなし。中身は `manifest.json`, `popup.html`, `popup.js`, `netscape.js` の 4 ファイルだけです

## 入れ方（Chrome / Brave 共通）

1. fanbox.cc にログインしているブラウザで `chrome://extensions`（Brave は `brave://extensions`）を開く
2. 右上の「デベロッパーモード」をオンにする
3. 「パッケージ化されていない拡張機能を読み込む」で、このフォルダ（`tools/fanbox-cookie-exporter`）を選ぶ

## 使い方

1. 拡張のアイコンを押し、「fanbox-cookies.txt を書き出す」を押す
2. `ダウンロード\fanbox-cookies.txt` ができる
3. `uv run auto-gleaner pull "<保存先>" --cookies "%USERPROFILE%\Downloads\fanbox-cookies.txt" --dry-run`

Cookie の期限が切れたら（`pull` が HTTP 401 で止まったら）、ログインし直してからもう一度書き出してください。
`fanbox-cookies.txt` はログイン情報そのものなので、人に渡したりリポジトリに入れたりしないでください。
