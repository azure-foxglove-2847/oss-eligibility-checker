from datetime import datetime, timezone

from oss_checker import criteria


NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


def test_dependency_track_met_when_any_metric_reaches_threshold():
    assert criteria.dependency_track_status(500, None, None) == "met"
    assert criteria.dependency_track_status(None, 100, None) == "met"
    assert criteria.dependency_track_status(None, None, 200000) == "met"


def test_dependency_track_unknown_when_nothing_met_but_value_missing():
    assert criteria.dependency_track_status(10, None, 5) == "unknown"
    assert criteria.dependency_track_status(None, None, None) == "unknown"


def test_dependency_track_not_met_when_all_values_known_and_low():
    assert criteria.dependency_track_status(1, 2, 3) == "not met"


def test_account_age_met_and_not_met():
    old = criteria.criterion_account_age("2020-01-01T00:00:00Z", now=NOW)
    assert old.status == "met"
    assert old.source == "measured"

    young = criteria.criterion_account_age("2025-12-01T00:00:00Z", now=NOW)
    assert young.status == "not met"
    assert young.gap_value is not None and young.gap_value > 0


def test_account_age_unknown_without_created_at():
    result = criteria.criterion_account_age(None, now=NOW)
    assert result.status == "unknown"
    assert result.source == "unknown"


def test_osi_license_list_accepts_mit_and_rejects_unknown_license():
    accepted = criteria.criterion_license("MIT", repo_given=True)
    assert accepted.status == "met"
    assert accepted.source == "measured"

    rejected = criteria.criterion_license("WTFPL", repo_given=True)
    assert rejected.status == "not met"

    missing_repo = criteria.criterion_license(None, repo_given=False)
    assert missing_repo.status == "unknown"
    assert missing_repo.source == "unknown"


def test_osi_license_common_spdx_identifiers():
    for spdx in ("Apache-2.0", "GPL-3.0", "MPL-2.0", "BSD-3-Clause"):
        assert criteria.criterion_license(spdx, repo_given=True).status == "met"


def test_count_external_merged_prs_excludes_own_repos_and_old_prs():
    items = [
        {
            "repository_url": "https://api.github.com/repos/other/repo",
            "user": {"login": "alice"},
            "pull_request": {"merged_at": "2026-06-01T00:00:00Z"},
        },
        {
            "repository_url": "https://api.github.com/repos/alice/repo",
            "user": {"login": "alice"},
            "pull_request": {"merged_at": "2026-06-01T00:00:00Z"},
        },
        {
            "repository_url": "https://api.github.com/repos/other/repo2",
            "user": {"login": "alice"},
            "pull_request": {"merged_at": "2024-06-01T00:00:00Z"},
        },
    ]
    since = datetime(2025, 12, 5, tzinfo=timezone.utc)
    assert criteria.count_external_merged_prs(items, "alice", since) == 1


def test_count_external_contributors_unique_and_excludes_owner_and_bots():
    items = [
        {
            "user": {"login": "bob"},
            "pull_request": {"merged_at": "2026-06-01T00:00:00Z"},
        },
        {
            "user": {"login": "bob"},
            "pull_request": {"merged_at": "2026-07-01T00:00:00Z"},
        },
        {
            "user": {"login": "carol"},
            "pull_request": {"merged_at": "2026-08-01T00:00:00Z"},
        },
        {
            "user": {"login": "owner"},
            "pull_request": {"merged_at": "2026-08-01T00:00:00Z"},
        },
        {
            "user": {"login": "dependabot[bot]"},
            "pull_request": {"merged_at": "2026-08-01T00:00:00Z"},
        },
        {
            "user": {"login": "old-timer"},
            "pull_request": {"merged_at": "2024-08-01T00:00:00Z"},
        },
    ]
    since = datetime(2025, 12, 5, tzinfo=timezone.utc)
    assert criteria.count_external_contributors(items, "owner", since) == 2


def test_activity_uses_latest_public_event_when_no_repo():
    events = [
        {"created_at": "2026-11-01T00:00:00Z"},
        {"created_at": "2026-12-01T00:00:00Z"},
        {"created_at": "not-a-date"},
    ]
    result = criteria.criterion_activity(events=events, repo_given=False, now=NOW)
    assert result.status == "met"
    assert "2026-12-01" in result.current


def test_activity_not_met_when_stale():
    result = criteria.criterion_activity(
        repo_pushed_at="2026-01-01T00:00:00Z", repo_given=True, now=NOW
    )
    assert result.status == "not met"
    assert result.gap_value is not None and result.gap_value > 0


def test_manual_metric_unknown_and_met():
    unknown = criteria._manual_metric(
        "monthly_downloads",
        "Monthly downloads",
        None,
        200000,
        "--monthly-downloads",
    )
    assert unknown.status == "unknown"
    assert unknown.source == "unknown"

    met = criteria._manual_metric(
        "monthly_downloads",
        "Monthly downloads",
        250000,
        200000,
        "--monthly-downloads",
    )
    assert met.status == "met"
    assert met.source == "manual"
    assert met.gap_value == 0.0
