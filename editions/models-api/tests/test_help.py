import json
import re
from pathlib import Path

CADDY = Path(__file__).parents[1] / "caddy"


def test_everything_in_the_page_of_help_is_translated() -> None:
    page = (CADDY / "help.html").read_text(encoding="utf-8")
    words = page.partition("const words = {")[2].partition("};")[0]
    used = {*re.findall(r'data-t="(\w+)"', page), *re.findall(r'(\w+): "', words)}
    for translation in (CADDY / "locale").glob("*.json"):
        assert json.loads(translation.read_text(encoding="utf-8")).keys() == used
