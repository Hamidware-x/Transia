"""The user guide: both languages have the same chapters and pictures, and the pictures exist."""
import pytest

pytest.importorskip("PySide6")

from transia.ui.pages_guide import ROOT, parse  # noqa: E402


def guide(lang):
    return parse((ROOT / "guide" / f"{lang}.md").read_text(encoding="utf-8"))


def pictures(chapters):
    return [[t for k, t in blocks if k == "image"] for _, blocks in chapters]


def test_both_languages_cover_the_same_things():
    assert len(guide("fa")) == len(guide("en")) >= 14
    assert pictures(guide("fa")) == pictures(guide("en"))


@pytest.mark.parametrize("lang", ["fa", "en"])
def test_every_picture_is_there(lang):
    missing = [n for names in pictures(guide(lang)) for n in names if not (ROOT / "assets" / "guide" / lang / f"{n}.png").is_file()]
    assert not missing
