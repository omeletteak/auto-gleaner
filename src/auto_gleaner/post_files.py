"""Fanbox の投稿データ（post.info の body）から、保存するファイルとその名前を作る。

PixivFanboxDownloader v5.1.1 の SaveData.ts / FileName.ts の規則に合わせている。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Any

DEFAULT_NAME_RULE = "{user}-PixivFanbox/{user}-{date}-{title}-{postid}-{index}"

# 拡張の Utils.unsafeStr と同じ（主に制御文字）
_UNSAFE = re.compile("[\u0000\u0001-\u001f\u007f-\u009f ­؀-؅؜۝܏࣢᠎ -‏‪-  ⁠-⁤⁦-⁯﷐-﷯﻿￹-￻￾￿]")
_FULL_WIDTH = {
    "\\": "＼",
    "/": "／",
    ":": "：",
    "?": "？",
    '"': "＂",
    "<": "＜",
    ">": "＞",
    "*": "＊",
    "|": "｜",
    "~": "～",
}
_TAG_RE = re.compile(r"<[^<>]+>")
_LINK_RE = re.compile(r"http[s]*://[\w=?./&\-#!%]+")
_EMBED_PREFIX = {
    "youtube": "https://www.youtube.com/watch?v=",
    "fanbox": "https://www.fanbox.cc/",
    "gist": "https://gist.github.com/",
    "soundcloud": "https://soundcloud.com/",
    "vimeo": "https://player.vimeo.com/video/",
    "twitter": "https://twitter.com/i/web/status/",
    "google_forms": "https://docs.google.com/forms/d/e/",
}


def replace_unsafe(s: str) -> str:
    s = _UNSAFE.sub("", s)
    for half, full in _FULL_WIDTH.items():
        s = s.replace(half, full)
    return s


@dataclass(frozen=True)
class PlannedFile:
    index: int
    name: str  # {name} 用（画像 ID や添付ファイル名）
    ext: str
    url: str | None = None
    text: str | None = None  # 本文 txt のときだけ


@dataclass(frozen=True)
class SaveOptions:
    name_rule: str = DEFAULT_NAME_RULE
    zero_pad: int = 0
    save_cover: bool = True
    save_link: bool = True
    save_text: bool = False
    tz: tzinfo | None = None  # 日付に使うタイムゾーン。None は PC のローカル時刻（拡張と同じ）


def _url_name_ext(url: str) -> tuple[str, str]:
    last = url.rsplit("/", 1)[-1]
    parts = last.split(".")
    return parts[0], parts[1] if len(parts) > 1 else ""


def _text_links(text: str) -> list[str]:
    # 拡張と同じく、1 行につき最初のリンクだけを拾う
    links = []
    for line in text.split("\n"):
        m = _LINK_RE.search(line)
        if m:
            links.append(m.group(0))
    return links


def _embed_link(provider: str, content_id: str) -> str:
    url = _EMBED_PREFIX.get(provider, "") + content_id
    if provider == "google_forms":
        url += "/viewform"
    return url


def plan_files(post: dict[str, Any], opts: SaveOptions) -> list[PlannedFile]:
    """保存するファイルの一覧。本文が見られない投稿（body が null）は空にする。"""
    body = post.get("body")
    if body is None:
        return []
    files: list[PlannedFile] = []
    text_lines: list[str] = []
    index = 0

    if opts.save_cover and post.get("coverImageUrl"):
        cover = post["coverImageUrl"].replace("/c/1200x630_90_a2_g5", "")
        name, ext = _url_name_ext(cover)
        files.append(PlannedFile(0, name, ext, url=cover))

    def image(img: dict[str, Any]) -> None:
        nonlocal index
        index += 1
        files.append(PlannedFile(index, img["id"], img["extension"], url=img["originalUrl"]))

    def attach(f: dict[str, Any]) -> None:
        nonlocal index
        index += 1
        files.append(PlannedFile(index, f["name"], f["extension"], url=f["url"]))

    ptype = post.get("type")
    if ptype != "article":
        html = body.get("html", "")
        text = _TAG_RE.sub("", html) if ptype == "entry" else (body.get("text") or "")
        if text:
            if opts.save_link:
                text_lines += _text_links(text)
            if opts.save_text:
                text_lines.append(text)

    if ptype == "article":
        link_texts: list[str] = []
        text = ""
        for block in body.get("blocks", []):
            if block.get("type") in ("p", "header"):
                if block.get("text"):
                    link_texts.append(block["text"])
                for link in block.get("links") or []:
                    link_texts.append(link["url"])
                if block.get("text"):
                    if block["type"] == "p":
                        text += block["text"] + "\r\n"
                    else:
                        text += f"\r\n{block['text']}\r\n\r\n"
                elif block.get("text") == "":
                    text += "\r\n"
        if opts.save_link:
            for t in link_texts:
                text_lines += _text_links(t)
        if text_lines:
            text_lines.append("")
        if opts.save_text and text:
            text_lines.append(text)
        image_map = body.get("imageMap") or {}
        file_map = body.get("fileMap") or {}
        for block in body.get("blocks", []):
            if block.get("type") == "image" and block.get("imageId") in image_map:
                image(image_map[block["imageId"]])
        for block in body.get("blocks", []):
            if block.get("type") == "file" and block.get("fileId") in file_map:
                attach(file_map[block["fileId"]])
        if opts.save_link:
            for embed in (body.get("embedMap") or {}).values():
                text_lines.append(_embed_link(embed["serviceProvider"], embed["contentId"]))
            urls = []
            for val in (body.get("urlEmbedMap") or {}).values():
                if val.get("type") == "default":
                    urls.append(val["url"])
                elif val.get("type") in ("html", "html.card"):
                    m = re.search(r'iframe src="(http.*)"', val.get("html", ""))
                    urls.append(m.group(1) if m else val.get("html", ""))
            if urls:
                text_lines.append("\n\n".join(urls))

    elif ptype == "image":
        for img in body.get("images") or []:
            if img:
                image(img)
    elif ptype == "file":
        for f in body.get("files") or []:
            if f:
                attach(f)
    elif ptype == "entry":
        for a in re.findall(r"<a.*?>", body.get("html", "")):
            m = re.search(r"https.*(jpeg|jpg|png|gif|bmp)", a)
            if m:
                name, ext = _url_name_ext(m.group(0))
                index += 1
                files.append(PlannedFile(index, name, ext, url=m.group(0)))
    elif ptype == "video" and opts.save_link:
        video = body.get("video") or {}
        text_lines.append(_embed_link(video.get("serviceProvider", ""), video.get("videoId", "")))

    if text_lines:
        has_url = any(re.search(r"https?://", t) for t in text_lines)
        name = ("links-" if has_url else "") + str(post["id"])
        text_lines.insert(0, post.get("title", "") + "\r\n")
        files.insert(0, PlannedFile(0, name, "txt", text="\r\n".join(text_lines)))
    return files


def file_name(post: dict[str, Any], f: PlannedFile, opts: SaveOptions) -> str:
    """拡張の FileName.getFileName と同じ規則で相対パス（/ 区切り）を作る。"""
    published = datetime.fromisoformat(post["publishedDatetime"]).astimezone(opts.tz)
    user = post.get("user") or {}
    idx = str(f.index).rjust(opts.zero_pad, "0") if opts.zero_pad else str(f.index)
    tags: list[tuple[str, str, bool]] = [
        ("{postid}", str(post["id"]), True),
        ("{post_id}", str(post["id"]), True),
        ("{title}", post.get("title", ""), False),
        ("{name}", f.name, False),
        ("{ext}", f.ext, False),
        ("{index}", idx, False),
        ("{tags}", ",".join(post.get("tags") or []), False),
        ("{date}", published.strftime("%Y-%m-%d"), False),
        ("{fee}", str(post.get("feeRequired", "")), True),
        ("{user}", user.get("name", ""), False),
        ("{creator_id}", post.get("creatorId", ""), True),
        ("{uid}", str(user.get("userId", "")), True),
        ("{user_id}", str(user.get("userId", "")), True),
    ]
    result = replace_unsafe(opts.name_rule).replace("／", "/")
    for key, value, safe in tags:
        if key not in result:
            continue
        if value == "":
            for sym in ("-", "_", " ", ",", "&", "#"):
                result = result.replace(sym + key, "")
        result = result.replace(key, value if safe else replace_unsafe(value))
    result = re.sub(r"/{2,9}", "/", result, count=1)
    parts = []
    for part in result.split("/"):
        part = part.strip()
        part = re.sub(r"^\.", "．", part)
        part = re.sub(r"\.$", "．", part)
        parts.append(part)
    result = "/".join(parts).strip("/")
    return f"{result}.{f.ext}"
