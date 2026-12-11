// Cookie の値は画面にもコンソールにも出さない。件数と名前だけ表示する。
const FILE_NAME = "fanbox-cookies.txt";
const SESSION_COOKIE = "FANBOXSESSID";

const status = document.getElementById("status");

document.getElementById("export").addEventListener("click", async () => {
  status.textContent = "書き出し中…";
  try {
    const cookies = await chrome.cookies.getAll({ domain: "fanbox.cc" });
    if (!cookies.some((c) => c.name === SESSION_COOKIE)) {
      status.textContent =
        `${SESSION_COOKIE} がありません。このブラウザで fanbox.cc にログインしてから押してください。`;
      return;
    }
    const text = toNetscape(cookies);
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    await chrome.downloads.download({
      url,
      filename: FILE_NAME,
      conflictAction: "overwrite",
      saveAs: false,
    });
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    const names = [...new Set(cookies.map((c) => c.name))].sort().join(", ");
    status.textContent =
      `ダウンロードフォルダに ${FILE_NAME} を書き出しました（${cookies.length} 件: ${names}）。`;
  } catch (e) {
    status.textContent = `失敗しました: ${e && e.message ? e.message : e}`;
  }
});
