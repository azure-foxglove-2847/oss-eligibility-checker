from datetime import datetime, timedelta, timezone

from oss_checker import ManualInputs, check_eligibility


def _iso(days_ago):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat().replace(
        "+00:00", "Z"
    )


class FakeAPI:
    def get_user(self, user):
        return {"login": user, "created_at": "2020-01-01T00:00:00Z"}

    def get_repo(self, owner, repo):
        return {
            "full_name": f"{owner}/{repo}",
            "owner": {"login": owner},
            "pushed_at": _iso(5),
            "license": {"spdx_id": "MIT", "name": "MIT License"},
            "stargazers_count": 250,
            "forks_count": 30,
            "subscribers_count": 15,
            "open_issues_count": 7,
        }

    def get_user_events(self, user, per_page=100):
        return [{"created_at": _iso(3)}]

    def get_repo_releases(self, owner, repo, per_page=100):
        return [{"tag_name": "v1.0.0"}]

    def search_issues(self, query, per_page=100, max_items=None, max_pages=10):
        if query.startswith("type:pr author:"):
            return [
                {
                    "repository_url": "https://api.github.com/repos/someone/else",
                    "user": {"login": "alice"},
                    "pull_request": {"merged_at": _iso(20)},
                }
            ]
        if query.startswith("type:pr repo:"):
            return [
                {
                    "user": {"login": "bob"},
                    "pull_request": {"merged_at": _iso(30)},
                }
            ]
        return []


def test_check_eligibility_returns_both_programs():
    result = check_eligibility(
        "alice",
        repo="acme/widget",
        manual=ManualInputs(monthly_downloads=250000),
        api=FakeAPI(),
    )

    assert result.user == "alice"
    assert result.repo == "acme/widget"
    assert result.generated_at
    assert [program.program for program in result.programs] == [
        "Claude for Open Source",
        "Codex for Open Source",
    ]

    claude = result.programs[0]
    by_key = {criterion.key: criterion for criterion in claude.criteria}
    assert by_key["monthly_downloads"].status == "met"
    assert by_key["monthly_downloads"].source == "manual"
    assert by_key["merged_external_prs"].current == "1"
    assert by_key["account_age"].status == "met"


def test_check_eligibility_accepts_manual_mapping_and_no_repo():
    result = check_eligibility(
        "alice",
        manual={"foundation_project": "Apache"},
        api=FakeAPI(),
    )

    assert result.repo is None
    claude = result.programs[0]
    by_key = {criterion.key: criterion for criterion in claude.criteria}
    assert by_key["foundation_project"].status == "met"
    assert by_key["external_contributors"].status == "unknown"
