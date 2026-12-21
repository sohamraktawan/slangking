"""Checklists: the questions the Scout and the Investigator answer before they decide.

Each checklist is a versioned YAML file in config/checklists/. An item has a name, a
question, and optionally:
- a signal: a number computed in code (Scout: before it runs; Investigator: by a tool),
- a knob: a guide value from config/knobs.yaml that the signal is compared against,
- a guide: text shown with the knob, e.g. "usually >= {novelty_min}x ...".

From one checklist this module makes two things, so adding an item is a YAML edit only:
- render(): the checklist part of the agent's prompt,
- answer_model(): the Pydantic schema the agent answers in: two flat fields per item,
  `<name>` (yes / no / unclear / skipped) and `<name>_evidence`. Flat, because Haiku
  flattened nested {answer, evidence} objects in tool calls, which failed validation.

Knobs are guidance, not rules: code never applies them. The agent decides, and explains in
the item's evidence when it goes against one.
"""

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, create_model

Answer = Literal["yes", "no", "unclear", "skipped"]
ANSWER_HELP = "yes, no, unclear (checked, evidence mixed) or skipped (not checked)."
EVIDENCE_HELP = (
    "One sentence: the number or posts behind the answer. If it goes against the guide, say why."
)


class ChecklistItem(BaseModel):
    name: str
    question: str
    signal: str | None = None
    knob: str | None = None  # a key in this agent's section of knobs.yaml
    guide: str | None = None  # may contain {knob_name}


class Checklist(BaseModel):
    version: str
    items: list[ChecklistItem]
    knobs_version: str = ""
    knobs: dict[str, float] = {}  # the knob values this checklist uses
    signal_sources: dict[str, str] = {}  # signal -> where it comes from (shown in the prompt)

    def guide(self, item: ChecklistItem) -> str | None:
        """The item's guide text with knob values filled in."""
        if item.guide:
            return item.guide.format(**self.knobs)
        if item.knob:
            return f"{item.knob} = {self.knobs[item.knob]:g}"
        return None


def load_checklist(
    path: Path,
    knobs_path: Path,
    agent: str,  # "scout" or "investigator": the section of knobs.yaml
    signal_sources: dict[str, str],  # every signal code can provide -> where it comes from
    reserved: set[str] = frozenset(),  # names taken by the answer's other fields
) -> Checklist:
    """Load and check a checklist. Raises ValueError on any mistake, so a bad file stops the
    run at startup instead of confusing the agent."""
    checklist = Checklist.model_validate(yaml.safe_load(path.read_text()))
    knobs_file = yaml.safe_load(knobs_path.read_text())
    all_knobs = knobs_file.get(agent) or {}
    errors = []
    names = [i.name for i in checklist.items]
    if len(names) != len(set(names)):
        errors.append("item names must be unique")
    for item in checklist.items:
        if not item.name.isidentifier() or {item.name, f"{item.name}_evidence"} & reserved:
            errors.append(f"{item.name}: name must be a plain word, not one of {sorted(reserved)}")
        if item.signal and item.signal not in signal_sources:
            errors.append(f"{item.name}: unknown signal '{item.signal}' (add it in code first)")
        if item.knob and item.knob not in all_knobs:
            errors.append(f"{item.name}: knob '{item.knob}' is not in {knobs_path} [{agent}]")
    used = {i.knob for i in checklist.items if i.knob}
    checklist.knobs = {k: v for k, v in all_knobs.items() if k in used}
    checklist.knobs_version = knobs_file.get("version", "")
    checklist.signal_sources = {
        i.signal: signal_sources[i.signal] for i in checklist.items if i.signal in signal_sources
    }
    for item in checklist.items:
        try:
            checklist.guide(item)
        except KeyError as e:
            errors.append(f"{item.name}: guide uses {e}, which is not this item's knob")
    if errors:
        raise ValueError(f"{path}: " + "; ".join(errors))
    return checklist


def render(checklist: Checklist) -> str:
    """The checklist part of the prompt."""
    lines = [
        f"CHECKLIST ({checklist.version}). Answer every item: yes, no, unclear or skipped"
        " (you did not check it), with one sentence of evidence.",
    ]
    for item in checklist.items:
        line = f"- {item.name}: {item.question}"
        if item.signal:
            line += f" Signal: {item.signal} ({checklist.signal_sources[item.signal]})."
        guide = checklist.guide(item)
        if guide:
            line += f" Guide: {guide}."
        lines.append(line)
    lines.append(
        "Guide values are guidance, not rules: you make the decision. If an answer or your"
        " verdict goes against a guide, say why in that item's evidence. Put anything important"
        " the checklist does not cover in `other`."
    )
    return "\n".join(lines)


def answer_model(
    checklist: Checklist,
    name: str,
    doc: str,
    head: dict[str, Any] | None = None,  # fields before the items, e.g. the term
    tail: dict[str, Any] | None = None,  # fields after: verdict, confidence, reason, ...
) -> type[BaseModel]:
    """The answer schema: head fields, then `<item>` and `<item>_evidence` per item, `other`,
    then tail fields. Items come before the verdict, so the model answers them first."""
    items: dict[str, Any] = {}
    for i in checklist.items:
        guide = checklist.guide(i)
        question = i.question + (f" Guide: {guide}." if guide else "")
        items[i.name] = (Answer, Field(description=f"{question} Answer: {ANSWER_HELP}"))
        items[f"{i.name}_evidence"] = (str, Field(description=EVIDENCE_HELP))
    other = {"other": (str, Field(description="Anything important the checklist misses."))}
    fields = {**(head or {}), **items, **other, **(tail or {})}
    return create_model(name, __doc__=doc, **fields)


def fields_of(model: type[BaseModel]) -> dict[str, Any]:
    """A model's fields in the form answer_model() takes, to reuse fixed fields."""
    return {n: (f.annotation, f) for n, f in model.model_fields.items()}


def item_answers(answer: BaseModel, checklist: Checklist) -> dict[str, dict]:
    """Just the checklist part of an answer: {item: {"answer": ..., "evidence": ...}}."""
    return {
        i.name: {
            "answer": getattr(answer, i.name),
            "evidence": getattr(answer, f"{i.name}_evidence"),
        }
        for i in checklist.items
    }
