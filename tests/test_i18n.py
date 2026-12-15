"""Interface language: every wrapped text has an English version with the same placeholders."""
import ast
import json
import re
import string
from pathlib import Path

import pytest

from transia import i18n

ROOT = Path(i18n.__file__).parent
CATALOG = json.loads((ROOT / "locale" / "en.json").read_text(encoding="utf-8"))


def used():
    for p in ROOT.rglob("*.py"):
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr" and n.args and isinstance(n.args[0], ast.Constant):
                yield p.name, n.args[0].value


def test_every_text_has_an_english_version():
    missing = [(f, t) for f, t in used() if re.search(r"[؀-ۿ]", t) and t not in CATALOG]
    assert not missing


def test_placeholders_match():
    def fields(s):
        return sorted((f, spec, c) for _, f, spec, c in string.Formatter().parse(s) if f is not None and f.isdigit())
    wrong = [k for k, v in CATALOG.items() if re.search(r"\{\d", k) and fields(k) != fields(v)]
    assert not wrong


@pytest.fixture
def lang():
    yield i18n.set_language
    i18n.set_language("fa")


def test_switching(lang, tmp_path):
    assert i18n.load(tmp_path) == "fa" and i18n.rtl()                  # default
    (tmp_path / "settings.json").write_text(json.dumps({"general": {"ui_lang": "en"}}), encoding="utf-8")
    assert i18n.load(tmp_path) == "en" and not i18n.rtl()
    assert i18n.tr("صفحه اصلی") == "Home"
    lang("fa")
    assert i18n.tr("Google Chrome نصب نیست.").startswith("‏")     # or Qt would lay the sentence out left to right
    assert i18n.tr("صفحه اصلی") == "صفحه اصلی"


def test_surrounding_spaces_are_kept():
    edges = lambda s: (s[:len(s) - len(s.lstrip(" \n"))], s[len(s.rstrip(" \n")):])
    assert not [k for k, v in CATALOG.items() if edges(k) != edges(v)]
