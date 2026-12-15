"""Reading the original, the translation, or both in the chosen order."""
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")

from tests.test_app import pump_until  # noqa: E402
from tests.test_tts_studio import finish_current, qapp, rig, turn_on  # noqa: E402,F401
from transia.tts.config import normalize  # noqa: E402
from transia.tts.engines.online import default_voice  # noqa: E402

LINE = SimpleNamespace(translation="سلام", speaker=None, sentences=[SimpleNamespace(source="Hello.", translation="سلام")])


@pytest.mark.parametrize("mode,expected", [
    ("target", [("سلام", "fa")]), ("source", [("Hello.", "en")]),
    ("source_target", [("Hello.", "en"), ("سلام", "fa")]), ("target_source", [("سلام", "fa"), ("Hello.", "en")])])
def test_languages_are_read_in_the_chosen_order(rig, mode, expected):
    turn_on(rig, read_what=mode)
    rig.st.config.set_engine("fake", "voice", "v-fa")
    rig.st.config.set_engine("fake", "source_voice", "v-en")
    rig.st.on_translation(LINE)
    for n in range(1, len(expected) + 1):
        assert pump_until(lambda: len(rig.pl.played) == n)
        finish_current(rig)
    assert [(c.text, c.lang) for c in rig.eng.calls] == expected
    assert [c.voice for c in rig.eng.calls] == [{"fa": "v-fa", "en": "v-en"}[lang] for _, lang in expected]


def test_a_new_line_cuts_off_both_halves_of_the_old_one(rig):
    turn_on(rig, read_what="source_target", skip_duplicates=False)
    sent = []
    rig.st._submit_sig.connect(sent.append)
    rig.st.on_translation(LINE)
    rig.st.on_translation(LINE)
    assert [j.cancelled.is_set() for j in sent[0]] == [True, True]
    assert [j.cancelled.is_set() for j in sent[1]] == [False, False]


def test_read_order_is_validated_and_default_voices_follow_the_language():
    assert normalize({"read_what": "nonsense"})["read_what"] == "target"
    assert default_voice("en") == "en-US-AriaNeural" and default_voice("fa") == "fa-IR-FaridNeural"
