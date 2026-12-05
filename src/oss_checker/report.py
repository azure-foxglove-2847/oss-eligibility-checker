"""Rendering helpers for text, JSON, and Markdown reports."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

from .criteria import Criterion, ProgramReport

DISCLAIMER = (
    "This tool compares public signals against publicly documented program "
    "criteria. It cannot and does not guarantee approval; each program's terms "
    "and final decisions are controlled by the respective organization. Values "
    "are labelled measured (GitHub API), manual (user-supplied), or unknown "
    "(not available from public data)."
)


@dataclass
class CheckResult:
    user: str
    repo: Optional[str]
    programs: list[ProgramReport] = field(default_factory=list)
    generated_at: str = ""


def build_next_actions(criteria: Iterable[Criterion]) -> list[str]:
    """Return actionable suggestions sorted by smallest gap first.

    Numeric gaps come first in ascending order. Unknown or qualitative items
    have no numeric gap and follow, sorted by criterion label. Criteria the
    user cannot change directly (account age) always go last, regardless of
    their gap. Duplicate suggestions are removed while preserving order.
    """

    actionable = [criterion for criterion in criteria if criterion.next_action]

    def sort_key(criterion: Criterion) -> tuple[Any, ...]:
        fixed = 1 if criterion.key == "account_age" else 0
        if criterion.gap_value is not None:
            return (fixed, 0, float(criterion.gap_value), criterion.label)
        return (fixed, 1, 0.0, criterion.label)

    actionable.sort(key=sort_key)

    actions: list[str] = []
    seen: set[str] = set()
    for criterion in actionable:
        action = criterion.next_action
        if action is None:
            continue
        if action not in seen:
            seen.add(action)
            actions.append(action)
    return actions


def criterion_to_dict(criterion: Criterion) -> dict[str, Any]:
    return criterion.to_dict()


def result_to_dict(result: CheckResult) -> dict[str, Any]:
    programs = []
    for program in result.programs:
        programs.append(
            {
                "program": program.program,
                "summary": program.summary,
                "criteria": [
                    criterion_to_dict(criterion)
                    for criterion in program.criteria
                ],
                "next_actions": build_next_actions(program.criteria),
            }
        )
    return {
        "user": result.user,
        "repo": result.repo,
        "generated_at": result.generated_at,
        "disclaimer": DISCLAIMER,
        "programs": programs,
    }


def render_json(result: CheckResult, indent: int = 2) -> str:
    return json.dumps(
        result_to_dict(result), ensure_ascii=False, indent=indent
    )


def _status_label(criterion: Criterion) -> str:
    label = criterion.status.upper()
    if criterion.verdict:
        label = f"{label}: {criterion.verdict}"
    return label


def render_text(result: CheckResult) -> str:
    lines = [f"OSS eligibility check for {result.user}"]
    if result.repo:
        lines.append(f"Repository: {result.repo}")
    else:
        lines.append("Repository: not supplied")
    if result.generated_at:
        lines.append(f"Generated: {result.generated_at}")
    lines.append("")
    lines.append(f"DISCLAIMER: {DISCLAIMER}")

    for program in result.programs:
        lines.append("")
        lines.append(f"== {program.program} ==")
        if program.summary:
            lines.append(program.summary)
        for criterion in program.criteria:
            lines.append(f"- [{_status_label(criterion)}] {criterion.label}")
            lines.append(f"    current: {criterion.current} ({criterion.source})")
            lines.append(f"    target:  {criterion.target}")
            lines.append(f"    gap:     {criterion.gap or 'n/a'}")
            if criterion.note:
                lines.append(f"    note:    {criterion.note}")
        lines.append("Next actions (sorted by smallest gap first):")
        actions = build_next_actions(program.criteria)
        if actions:
            for index, action in enumerate(actions, start=1):
                lines.append(f"  {index}. {action}")
        else:
            lines.append("  (none)")
    return "\n".join(lines)


def _md_escape(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_markdown(result: CheckResult) -> str:
    lines = [f"# OSS eligibility check for {result.user}", ""]
    if result.repo:
        lines.append(f"**Repository:** `{result.repo}`  ")
    else:
        lines.append("**Repository:** not supplied  ")
    if result.generated_at:
        lines.append(f"**Generated:** {result.generated_at}  ")
    lines.extend(["", f"> **Disclaimer:** {DISCLAIMER}", ""])

    for program in result.programs:
        lines.append(f"## {program.program}")
        lines.append("")
        if program.summary:
            lines.extend([program.summary, ""])
        lines.append("| Status | Criterion | Current | Target | Gap | Source |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for criterion in program.criteria:
            lines.append(
                "| "
                + " | ".join(
                    _md_escape(value)
                    for value in (
                        _status_label(criterion),
                        criterion.label,
                        criterion.current,
                        criterion.target,
                        criterion.gap or "n/a",
                        criterion.source,
                    )
                )
                + " |"
            )
        lines.extend(["", "### Next actions", ""])
        actions = build_next_actions(program.criteria)
        if actions:
            for index, action in enumerate(actions, start=1):
                lines.append(f"{index}. {action}")
        else:
            lines.append("_None._")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render(result: CheckResult, fmt: str) -> str:
    if fmt == "json":
        return render_json(result)
    if fmt == "markdown":
        return render_markdown(result)
    if fmt == "text":
        return render_text(result)
    raise ValueError(f"Unsupported output format: {fmt}")
