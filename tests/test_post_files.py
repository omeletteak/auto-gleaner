from datetime import UTC, timedelta, timezone
from typing import Any

from auto_gleaner.local_index import parse_file_name
from auto_gleaner.post_files import SaveOptions, file_name, plan_files


# 架空の投稿（実データではない）
def image_post(**kw: Any) -> dict[str, Any]:
    post = {
        "id": "100",
        "title": "テスト(差分 + 高解像度版)、その1",
        "type": "image",
        "creatorId": "alice",
        "user": {"name": "ありす", "userId": "1"},
        "publishedDatetime": "2026-12-02T23:30:00+09:00",
        "feeRequired": 500,
        "tags": [],
        "coverImageUrl": "https://pixiv.pximg.net/c/1200x630_90_a2_g5/fanbox/public/images/post/100/cover/abc.jpeg",
        "body": {
            "text": "本文です",
            "images": [
                {
                    "id": "img1",
                    "extension": "png",
                    "originalUrl": "https://downloads.fanbox.cc/images/post/100/img1.png",
                },
                {
                    "id": "img2",
                    "extension": "png",
                    "originalUrl": "https://downloads.fanbox.cc/images/post/100/img2.png",
                },
            ],
        },
    }
    post.update(kw)
    return post


JST = timezone(timedelta(hours=9))


def names(post: dict[str, Any], opts: SaveOptions | None = None) -> list[str]:
    opts = opts or SaveOptions(tz=JST)
    return [file_name(post, f, opts) for f in plan_files(post, opts)]


def test_image_post_matches_extension_naming() -> None:
    assert names(image_post()) == [
        "ありす-PixivFanbox/ありす-2026-12-02-テスト(差分 + 高解像度版)、その1-100-0.jpeg",
        "ありす-PixivFanbox/ありす-2026-12-02-テスト(差分 + 高解像度版)、その1-100-1.png",
        "ありす-PixivFanbox/ありす-2026-12-02-テスト(差分 + 高解像度版)、その1-100-2.png",
    ]


def test_cover_url_is_original() -> None:
    f = plan_files(image_post(), SaveOptions())[0]
    assert f.url == "https://pixiv.pximg.net/fanbox/public/images/post/100/cover/abc.jpeg"


def test_saved_names_are_seen_as_owned() -> None:
    for n in names(image_post()):
        assert parse_file_name(n.split("/")[-1])[0] == "100"  # type: ignore[index]


def test_unsafe_chars_and_slash_in_title() -> None:
    post = image_post(title='a/b:c?*"<>|~\\. ', coverImageUrl=None)
    first = names(post)[0]
    assert first.count("/") == 1
    assert "a／b：c？＊＂＜＞｜～＼." in first


def test_no_cover_and_zero_pad() -> None:
    got = names(image_post(), SaveOptions(save_cover=False, zero_pad=3, tz=JST))
    assert [n.rsplit("-", 1)[-1] for n in got] == ["001.png", "002.png"]


def test_text_file_only_when_links_or_text() -> None:
    post = image_post(coverImageUrl=None)
    assert all(not n.endswith(".txt") for n in names(post))
    post["body"]["text"] = "パス: abc\nhttps://privatter.me/page/example\n"
    files = plan_files(post, SaveOptions())
    assert files[0].ext == "txt"
    assert files[0].name == "links-100"
    assert (
        files[0].text == "テスト(差分 + 高解像度版)、その1\r\n\r\nhttps://privatter.me/page/example"
    )
    with_text = plan_files(post, SaveOptions(save_text=True))[0]
    assert "パス: abc" in (with_text.text or "")


def test_article_post() -> None:
    post = image_post(
        type="article",
        coverImageUrl=None,
        body={
            "blocks": [
                {"type": "p", "text": "見出し前"},
                {"type": "image", "imageId": "i1"},
                {"type": "p", "text": "リンク https://example.com/x"},
                {"type": "file", "fileId": "f1"},
                {"type": "image", "imageId": "i2"},
            ],
            "imageMap": {
                "i1": {
                    "id": "i1",
                    "extension": "jpeg",
                    "originalUrl": "https://downloads.fanbox.cc/a/i1.jpeg",
                },
                "i2": {
                    "id": "i2",
                    "extension": "png",
                    "originalUrl": "https://downloads.fanbox.cc/a/i2.png",
                },
            },
            "fileMap": {
                "f1": {
                    "id": "f1",
                    "name": "data",
                    "extension": "zip",
                    "url": "https://downloads.fanbox.cc/a/f1.zip",
                }
            },
            "embedMap": {},
            "urlEmbedMap": {},
        },
    )
    files = plan_files(post, SaveOptions())
    assert [(f.index, f.ext) for f in files] == [(0, "txt"), (1, "jpeg"), (2, "png"), (3, "zip")]


def test_restricted_post_has_nothing() -> None:
    assert plan_files(image_post(body=None), SaveOptions()) == []


def test_date_uses_given_timezone() -> None:
    post = image_post(publishedDatetime="2026-12-03T08:00:00+09:00")  # UTC では 12-02 23:00
    assert "-2026-12-03-" in names(post)[0]
    assert "-2026-12-02-" in names(post, SaveOptions(tz=UTC))[0]
