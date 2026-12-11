"""tools/fanbox-cookie-exporter/netscape.js の出力が load_cookies で読めることを確かめる。"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from auto_gleaner.fanbox_api import load_cookies

NETSCAPE_JS = Path(__file__).parents[1] / "tools" / "fanbox-cookie-exporter" / "netscape.js"

# chrome.cookies.getAll が返す形を真似た架空の値
FAKE_COOKIES = [
    {
        "domain": ".fanbox.cc",
        "hostOnly": False,
        "path": "/",
        "secure": True,
        "httpOnly": True,
        "session": False,
        "expirationDate": 1900000000.5,
        "name": "FANBOXSESSID",
        "value": "dummy-session",
    },
    {
        "domain": "www.fanbox.cc",
        "hostOnly": True,
        "path": "/",
        "secure": True,
        "httpOnly": False,
        "session": True,
        "name": "p_ab_id",
        "value": "1",
    },
    {
        "domain": ".example.com",
        "hostOnly": False,
        "path": "/",
        "secure": False,
        "httpOnly": False,
        "session": True,
        "name": "other",
        "value": "should-not-appear",
    },
]


@pytest.mark.skipif(shutil.which("node") is None, reason="node がない")
def test_exported_file_is_loadable(tmp_path: Path) -> None:
    script = (
        f"const {{ toNetscape }} = require({json.dumps(str(NETSCAPE_JS))});"
        f"process.stdout.write(toNetscape({json.dumps(FAKE_COOKIES)}));"
    )
    out = subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True).stdout
    assert out.isascii()
    assert "should-not-appear" not in out
    f = tmp_path / "fanbox-cookies.txt"
    f.write_text(out, encoding="ascii")
    jar = load_cookies(f)
    names = {(c.domain, c.name) for c in jar}
    assert names == {(".fanbox.cc", "FANBOXSESSID"), ("www.fanbox.cc", "p_ab_id")}
