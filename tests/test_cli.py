import json
from datetime import datetime, timedelta, timezone

import pytest

from oss_checker import cli, github_api


def _iso(days_ago):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat().replace(
        "+00:00", "Z"
    )


class FakeAPI:
    def __init__(self):
        self.calls = []

    def get_user(self, user):
        self.calls.append(("get_user", user))
        return {"login": user, "created_at": "2020-01-01T00:00:00Z"}

    def get_repo(self, owner, repo):
        self.calls.append(("get_repo", owner, repo))
        return {
            "full_name": f"{owner}/{repo}",
            "owner": {"login": owner},
            "created_at": "2020-01-01T00:00:00Z",
            "pushed_at": _iso(5),
            "license": {"spdx_id": "MIT", "name": "MIT License"},
            "stargazers_count": 250,
            "forks_count": 30,
            "subscribers_count": 15,
            "watchers_count": 250,
            "open_issues_count": 7,
        }

    def get_user_events(self, user, per_page=100):
        self.calls.append(("get_user_events", user))
        return [{"created_at": _iso(3)}]

    def get_repo_releases(self, owner, repo, per_page=100):
        self.calls.append(("get_repo_releases", owner, repo))
        return [{"tag_name": "v1.0.0"}, {"tag_name": "v0.9.0"}]

    def search_issues(self, query, per_page=100, max_items=None, max_pages=10):
        self.calls.append(("search_issues", query))
        if query.startswith("type:pr author:"):
            return [
                {
                    "repository_url": "https://api.github.com/repos/someone/else",
                    "user": {"login": "alice"},
                    "pull_request": {"merged_at": _iso(20)},
                },
                {
                    "repository_url": "https://api.github.com/repos/alice/own",
                    "user": {"login": "alice"},
                    "pull_request": {"merged_at": _iso(21)},
                },
            ]
        if query.startswith("type:pr repo:"):
            contribs = ["bob", "carol", "bob", "dependabot[bot]"]
            return [
                {
                    "user": {"login": login},
                    "pull_request": {"merged_at": _iso(30)},
                }
                for login in contribs
            ]
        return []


class RateLimitedAPI(FakeAPI):
    def get_user(self, user):
        raise github_api.GitHubAPIError(
            "GitHub API rate limit exceeded (HTTP 403). Set GITHUB_TOKEN to raise the limit",
            status=403,
            rate_limited=True,
        )


def test_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["--help"])
    assert exc_info.value.code == 0
    assert "usage:" in capsys.readouterr().out.lower()


def test_bad_repo_usage_exits_two():
    with pytest.raises(SystemExit) as exc_info:
        cli.main(["--user", "alice", "--repo", "not-a-repo"], api=FakeAPI())
    assert exc_info.value.code == 2


def test_json_end_to_end_with_mocked_api(capsys):
    api = FakeAPI()
    rc = cli.main(
        [
            "--user",
            "alice",
            "--repo",
            "acme/widget",
            "--monthly-downloads",
            "250000",
            "--dependent-repos",
            "10",
            "--dependent-packages",
            "20",
            "--openssf-score",
            "0.5",
            "--foundation-project",
            "Apache",
            "--format",
            "json",
        ],
        api=api,
    )
    assert rc == 0
    output = capsys.readouterr().out
    data = json.loads(output)

    assert data["user"] == "alice"
    assert data["repo"] == "acme/widget"
    assert "does not guarantee approval" in data["disclaimer"]
    assert [program["program"] for program in data["programs"]] == [
        "Claude for Open Source",
        "Codex for Open Source",
    ]

    claude = data["programs"][0]
    by_key = {criterion["key"]: criterion for criterion in claude["criteria"]}
    assert by_key["monthly_downloads"]["status"] == "met"
    assert by_key["monthly_downloads"]["source"] == "manual"
    assert by_key["foundation_project"]["status"] == "met"
    assert by_key["openssf_score"]["status"] == "met"
    assert by_key["account_age"]["status"] == "met"
    assert by_key["license"]["status"] == "met"
    assert by_key["recent_activity"]["status"] == "met"
    assert by_key["external_contributors"]["current"] == "2"
    assert by_key["merged_external_prs"]["current"] == "1"
    assert by_key["merged_external_prs"]["source"] == "measured"
    assert isinstance(claude["next_actions"], list)

    codex = data["programs"][1]
    assert codex["criteria"]
    assert all(
        criterion["status"] == "signal" for criterion in codex["criteria"]
    )
    assert all(
        criterion["verdict"] in {"present", "weak", "missing"}
        for criterion in codex["criteria"]
    )


def test_text_output_without_repo_uses_events(capsys):
    api = FakeAPI()
    rc = cli.main(["--user", "alice", "--format", "text"], api=api)
    assert rc == 0
    output = capsys.readouterr().out
    assert "Claude for Open Source" in output
    assert "Codex for Open Source" in output
    assert "DISCLAIMER" in output
    assert any(call[0] == "get_user_events" for call in api.calls)


def test_rate_limit_error_exits_two_and_says_rate_limit(capsys):
    rc = cli.main(["--user", "alice"], api=RateLimitedAPI())
    assert rc == 2
    stderr = capsys.readouterr().err
    assert "rate limit" in stderr.lower()


def test_output_file_is_written(tmp_path):
    output_path = tmp_path / "report.json"
    rc = cli.main(
        [
            "--user",
            "alice",
            "--repo",
            "acme/widget",
            "--format",
            "json",
            "--output",
            str(output_path),
        ],
        api=FakeAPI(),
    )
    assert rc == 0
    data = json.loads(output_path.read_text(encoding="utf-8"))
    assert data["user"] == "alice"


def test_markdown_end_to_end(capsys):
    rc = cli.main(
        ["--user", "alice", "--repo", "acme/widget", "--format", "markdown"],
        api=FakeAPI(),
    )
    assert rc == 0
    output = capsys.readouterr().out
    assert output.startswith("# OSS eligibility check for alice")
    assert "## Claude for Open Source" in output
    assert "## Codex for Open Source" in output


def test_openssf_score_out_of_range_exits_two(capsys):
    with pytest.raises(SystemExit) as exc_info:
        cli.main(
            ["--user", "alice", "--openssf-score", "1.5"],
            api=FakeAPI(),
        )
    assert exc_info.value.code == 2
    assert "0.0 and 1.0" in capsys.readouterr().err


def test_search_queries_include_merged_since_filter():
    api = FakeAPI()
    rc = cli.main(["--user", "alice", "--repo", "acme/widget"], api=api)
    assert rc == 0
    queries = [call[1] for call in api.calls if call[0] == "search_issues"]
    assert len(queries) == 2
    assert all("merged:>=" in query for query in queries)
