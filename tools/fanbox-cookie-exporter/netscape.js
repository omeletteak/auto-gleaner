// chrome.cookies の Cookie 配列を Netscape 形式（cookies.txt）の文字列にする。
// Python の http.cookiejar.MozillaCookieJar で読める形式。
// ブラウザ（popup.js）と Node のテストの両方から使う。

const TARGET_DOMAIN = "fanbox.cc";

function isTargetDomain(domain) {
  const d = domain.replace(/^\./, "");
  return d === TARGET_DOMAIN || d.endsWith("." + TARGET_DOMAIN);
}

function toNetscape(cookies) {
  const lines = [
    "# Netscape HTTP Cookie File",
    // ASCII のみにする（Windows の Python が cp932 で読んでも壊れないように）
    "# Written by auto-gleaner fanbox cookie exporter. Do not share this file.",
    "",
  ];
  for (const c of cookies) {
    if (!isTargetDomain(c.domain)) continue;
    // タブや改行が入っていると行が壊れるので除外する
    if (/[\t\r\n]/.test(c.name + c.value + c.path)) continue;
    const includeSub = c.hostOnly ? "FALSE" : "TRUE";
    const domain = c.hostOnly ? c.domain.replace(/^\./, "") : c.domain;
    const expires = c.session || !c.expirationDate ? 0 : Math.floor(c.expirationDate);
    lines.push(
      [
        (c.httpOnly ? "#HttpOnly_" : "") + domain,
        includeSub,
        c.path || "/",
        c.secure ? "TRUE" : "FALSE",
        String(expires),
        c.name,
        c.value,
      ].join("\t"),
    );
  }
  return lines.join("\n") + "\n";
}

if (typeof module !== "undefined") {
  module.exports = { toNetscape, isTargetDomain };
}
