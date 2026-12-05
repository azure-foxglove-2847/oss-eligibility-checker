import json

from oss_checker import criteria, report


def make_criterion(
    key,
    *,
    status="not met",
    gap_value=10.0,
    next_action="do something",
    gap="10",
):
    return criteria.Criterion(
        key=key,
        label=key.replace("_", " ").title(),
        target="target",
        current="1",
        status=status,
        source="measured",
        gap=gap,
        gap_value=gap_value,
        next_action=next_action,
    )


def sample_result():
    program = criteria.ProgramReport(
        program="Claude for Open Source",
        summary="summary text",
        criteria=[
            make_criterion("large_gap", gap_value=50.0, next_action="close large gap"),
            make_criterion("small_gap", gap_value=5.0, next_action="close small gap"),
            criteria.Criterion(
                key="unknown_item",
                label="Unknown Item",
                target="target",
                current="unknown",
                status="unknown",
                source="unknown",
                gap="unknown",
                gap_value=None,
                next_action="provide a manual value",
            ),
            make_criterion(
                "met_item",
                status="met",
                gap_value=0.0,
                next_action=None,
                gap="none",
            ),
        ],
    )
    return report.CheckResult(
        user="alice",
        repo="acme/widget",
        programs=[program],
        generated_at="2026-12-05T00:00:00Z",
    )


def test_next_actions_sorted_by_smallest_numeric_gap_then_unknown():
    program = sample_result().programs[0]
    actions = report.build_next_actions(program.criteria)
    assert actions == [
        "close small gap",
        "close large gap",
        "provide a manual value",
    ]


def test_next_actions_deduplicates():
    first = make_criterion("a", gap_value=1.0, next_action="same action")
    second = make_criterion("b", gap_value=2.0, next_action="same action")
    assert report.build_next_actions([first, second]) == ["same action"]


def test_json_report_shape():
    result = sample_result()
    data = json.loads(report.render_json(result))

    assert data["user"] == "alice"
    assert data["repo"] == "acme/widget"
    assert data["generated_at"] == "2026-12-05T00:00:00Z"
    assert "does not guarantee approval" in data["disclaimer"]
    assert len(data["programs"]) == 1

    program = data["programs"][0]
    assert program["program"] == "Claude for Open Source"
    assert program["summary"] == "summary text"
    assert program["next_actions"] == [
        "close small gap",
        "close large gap",
        "provide a manual value",
    ]
    assert len(program["criteria"]) == 4
    first = program["criteria"][0]
    for key in (
        "key",
        "label",
        "target",
        "current",
        "status",
        "source",
        "gap",
        "gap_value",
        "next_action",
    ):
        assert key in first


def test_text_and_markdown_include_disclaimer_and_sections():
    result = sample_result()
    text = report.render_text(result)
    assert "DISCLAIMER" in text
    assert "Claude for Open Source" in text
    assert "Next actions" in text

    markdown = report.render_markdown(result)
    assert markdown.startswith("# OSS eligibility check for alice")
    assert "| Status | Criterion |" in markdown
    assert "Claude for Open Source" in markdown


def test_render_dispatch_rejects_unknown_format():
    try:
        report.render(sample_result(), "xml")
    except ValueError as exc:
        assert "Unsupported" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected ValueError")


def test_account_age_action_is_always_last():
    criteria_list = [
        make_criterion(
            "account_age",
            gap_value=0.1,
            next_action="age action",
            gap="0.1",
        ),
        make_criterion("small_gap", gap_value=5.0, next_action="small action"),
        make_criterion("large_gap", gap_value=50.0, next_action="large action"),
    ]
    assert report.build_next_actions(criteria_list) == [
        "small action",
        "large action",
        "age action",
    ]
