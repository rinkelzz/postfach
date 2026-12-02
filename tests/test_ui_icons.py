"""Oberfläche: Icons kommen aus dem Sprite in index.html (Lucide), keine Emojis mehr."""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿⭐＋]")


def _sources():
    return {p.name: p.read_text(encoding="utf-8") for p in STATIC.iterdir() if p.suffix in (".js", ".html", ".css")}


def test_no_emoji_in_interface():
    for name, text in _sources().items():
        found = EMOJI.findall(text)
        assert not found, f"{name} enthält noch Emojis: {sorted(set(found))}"


def test_every_used_icon_exists_in_sprite():
    src = _sources()
    symbols = set(re.findall(r'<symbol id="i-([a-z0-9-]+)"', src["index.html"]))
    assert {"inbox", "send", "trash-2", "reply", "ellipsis", "x"} <= symbols
    used = set()
    for text in src.values():
        used |= set(re.findall(r'href="#i-([a-z0-9-]+)"', text))
        used |= set(re.findall(r'\bic\("([a-z0-9-]+)"', text))
    used |= set(re.findall(r'"([a-z0-9-]+)"', re.search(r"const ROLE_ICON = \{(.*?)\};", src["mail.js"]).group(1)))
    missing = used - symbols
    assert not missing, f"Icons fehlen im Sprite: {sorted(missing)}"


def test_sprite_is_not_display_none():
    # display:none am Sprite lässt <use> in manchen Browsern leer – deshalb 0×0 und absolut
    head = _sources()["index.html"].split("<symbol", 1)[0]
    assert "display:none" not in head.replace(" ", "")
