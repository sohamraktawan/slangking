"""Checklists: loading and checking the YAML, the prompt text and the generated schema."""

from pathlib import Path

import pytest
from fakes import investigator_checklist, scout_checklist
from pydantic import ValidationError

from slangking.checklists import answer_model, load_checklist, render

KNOBS = Path("config/knobs.yaml")


def _write(tmp_path: Path, items: str, knobs: str = "version: k1\nscout: {a_min: 4}\n"):
    checklist = tmp_path / "c.yaml"
    checklist.write_text(f"version: test_v1\nitems:\n{items}")
    knobs_file = tmp_path / "knobs.yaml"
    knobs_file.write_text(knobs)
    return checklist, knobs_file


def test_the_shipped_checklists_load() -> None:
    scout, inv = scout_checklist(), investigator_checklist()
    assert scout.version == "scout_v1" and inv.version == "investigator_v2"
    assert scout.knobs == {"novelty_min": 5, "min_posts": 3, "min_accounts": 2}
    assert inv.knobs["max_top_share"] == 0.5 and inv.knobs_version == "knobs_v2"
    assert "unknown" not in render(scout).lower()  # novelty replaced "unknown to the model"


def test_a_good_item_loads_and_fills_its_guide(tmp_path) -> None:
    path, knobs = _write(tmp_path, '  - {name: a, question: "A?", signal: s, knob: a_min,'
                                   ' guide: "at least {a_min}"}\n')  # fmt: skip
    c = load_checklist(path, knobs, "scout", {"s": "from tool_s"})
    assert c.knobs == {"a_min": 4} and c.guide(c.items[0]) == "at least 4"
    text = render(c)
    assert "- a: A? Signal: s (from tool_s). Guide: at least 4." in text
    assert "guidance, not rules" in text


@pytest.mark.parametrize(
    ("item", "error"),
    [
        ('  - {name: a, question: "A?", signal: nope}\n', "unknown signal 'nope'"),
        ('  - {name: a, question: "A?", knob: missing}\n', "knob 'missing'"),
        ('  - {name: a, question: "A?", knob: a_min, guide: "{other}"}\n', "guide uses"),
        ('  - {name: verdict, question: "A?"}\n', "name must be"),
        ('  - {name: a, question: "A?"}\n  - {name: a, question: "B?"}\n', "unique"),
    ],
)
def test_mistakes_stop_at_startup(tmp_path, item: str, error: str) -> None:
    path, knobs = _write(tmp_path, item)
    with pytest.raises(ValueError, match=error):
        load_checklist(path, knobs, "scout", {"s": "x"}, reserved={"verdict"})


def test_the_schema_puts_items_before_the_verdict() -> None:
    c = investigator_checklist()
    model = answer_model(c, "Answer", "doc", tail={"verdict": (str, ...)})
    names = list(model.model_fields)
    assert names[:4] == ["growth", "growth_evidence", "new_adopters", "new_adopters_evidence"]
    assert names[-2:] == ["other", "verdict"]
    fields = {n: "maybe" for n in names if n not in ("other", "verdict")}
    with pytest.raises(ValidationError):  # only yes / no / unclear / skipped
        model(**fields, other="", verdict="v")
    assert "Guide: usually this week >= 2x last week." in str(model.model_json_schema())


def test_adding_an_item_is_a_yaml_edit_only(tmp_path) -> None:
    path, knobs = _write(tmp_path, '  - {name: a, question: "A?"}\n  - {name: b, question: "B?"}\n')
    model = answer_model(load_checklist(path, knobs, "scout", {}), "Answer", "doc")
    assert list(model.model_fields) == ["a", "a_evidence", "b", "b_evidence", "other"]
