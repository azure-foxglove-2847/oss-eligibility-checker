"""Command-line entry point for oss-check."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta, timezone
from typing import Optional, Sequence

from . import __version__, criteria, github_api, report


def _non_negative_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected an integer, got {value!r}") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return parsed


def _non_negative_float(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected a number, got {value!r}") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("value must be non-negative")
    return parsed


def _openssf_score(value: str) -> float:
    parsed = _non_negative_float(value)
    if parsed > 1.0:
        raise argparse.ArgumentTypeError("value must be between 0.0 and 1.0")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="oss-check",
        description=(
            "Check a GitHub user or repository against the public criteria of "
            "Claude for Open Source and Codex for Open Source. Measurements are "
            "not approval decisions."
        ),
    )
    parser.add_argument(
        "--user",
        required=True,
        help="GitHub username to check",
    )
    parser.add_argument(
        "--repo",
        metavar="OWNER/REPO",
        help="optional repository to inspect (enables license and contributor checks)",
    )
    parser.add_argument(
        "--monthly-downloads",
        type=_non_negative_int,
        metavar="N",
        help="manual monthly download count (not available from the public GitHub API)",
    )
    parser.add_argument(
        "--dependent-repos",
        type=_non_negative_int,
        metavar="N",
        help="manual dependent repository count",
    )
    parser.add_argument(
        "--dependent-packages",
        type=_non_negative_int,
        metavar="N",
        help="manual dependent package count",
    )
    parser.add_argument(
        "--openssf-score",
        type=_openssf_score,
        metavar="F",
        help="manual OpenSSF criticality score (0.0-1.0)",
    )
    parser.add_argument(
        "--foundation-project",
        metavar="NAME",
        help="name of a foundation project you maintain or commit to",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json", "markdown"),
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "--output",
        metavar="FILE",
        help="write the report to FILE instead of stdout",
    )
    parser.add_argument(
        "--token-env",
        default="GITHUB_TOKEN",
        metavar="GITHUB_TOKEN",
        help=(
            "name of the environment variable holding a GitHub token "
            "(default: GITHUB_TOKEN)"
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _parse_repo(value: Optional[str]) -> Optional[tuple[str, str]]:
    if value is None:
        return None
    parts = value.split("/")
    if len(parts) != 2 or not all(part.strip() for part in parts):
        raise ValueError("--repo must be in OWNER/REPO format")
    return parts[0].strip(), parts[1].strip()


def fetch_reports(
    *,
    user: str,
    repo_parts: Optional[tuple[str, str]],
    manual: criteria.ManualInputs,
    api: github_api.GitHubAPI,
    now: datetime,
) -> tuple[list[criteria.ProgramReport], Optional[str]]:
    """Fetch GitHub data and build both program reports.

    This is the reusable core shared by the CLI and the public
    :func:`oss_checker.check_eligibility` API. It performs all network reads
    through ``api`` and returns the reports plus the normalized repo label.
    """

    user_data = api.get_user(user)
    repo_data: Optional[dict] = None
    events: Optional[list] = None
    releases: Optional[list] = None
    external_merged_prs: Optional[int] = None
    repo_external_merged_prs: Optional[int] = None
    external_contributors: Optional[int] = None

    if repo_parts is not None:
        owner, repo_name = repo_parts
        repo_data = api.get_repo(owner, repo_name)
    else:
        try:
            events = api.get_user_events(user)
        except github_api.GitHubAPIError:
            events = None

    since = now - timedelta(days=365)
    since_date = since.date().isoformat()

    author_items = api.search_issues(
        f"type:pr author:{user} is:merged merged:>={since_date}", max_items=1000
    )
    external_merged_prs = criteria.count_external_merged_prs(
        author_items, user, since
    )

    if repo_parts is not None and repo_data is not None:
        owner, repo_name = repo_parts
        actual_owner = owner
        owner_info = repo_data.get("owner")
        if isinstance(owner_info, dict) and owner_info.get("login"):
            actual_owner = str(owner_info["login"])

        repo_items = api.search_issues(
            f"type:pr repo:{owner}/{repo_name} is:merged merged:>={since_date}",
            max_items=300,
        )
        repo_external_merged_prs = criteria.count_external_merged_prs(
            repo_items, actual_owner, since
        )
        external_contributors = criteria.count_external_contributors(
            repo_items, actual_owner, since
        )
        releases = api.get_repo_releases(owner, repo_name)

    claude_report = criteria.build_claude_report(
        user_data=user_data,
        repo_data=repo_data,
        events=events,
        external_merged_prs=external_merged_prs,
        external_contributors=external_contributors,
        manual=manual,
        now=now,
    )
    codex_report = criteria.build_codex_report(
        user=user,
        repo_data=repo_data,
        releases=releases,
        external_contributors=external_contributors,
        external_merged_prs=repo_external_merged_prs,
        now=now,
    )

    repo_label = "/".join(repo_parts) if repo_parts is not None else None
    return [claude_report, codex_report], repo_label


def _fetch_reports(
    *,
    args: argparse.Namespace,
    api: github_api.GitHubAPI,
    repo_parts: Optional[tuple[str, str]],
    now: datetime,
) -> tuple[list[criteria.ProgramReport], Optional[str]]:
    manual = criteria.ManualInputs(
        monthly_downloads=args.monthly_downloads,
        dependent_repos=args.dependent_repos,
        dependent_packages=args.dependent_packages,
        openssf_score=args.openssf_score,
        foundation_project=args.foundation_project,
    )
    return fetch_reports(
        user=args.user,
        repo_parts=repo_parts,
        manual=manual,
        api=api,
        now=now,
    )


def main(
    argv: Optional[Sequence[str]] = None,
    api: Optional[github_api.GitHubAPI] = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        repo_parts = _parse_repo(args.repo)
    except ValueError as exc:
        parser.error(str(exc))
        return 2  # pragma: no cover - parser.error raises SystemExit

    token = os.environ.get(args.token_env) if args.token_env else None
    if api is None:
        api = github_api.GitHubAPI(token=token)

    now = datetime.now(timezone.utc)
    try:
        programs, repo_label = _fetch_reports(
            args=args, api=api, repo_parts=repo_parts, now=now
        )
    except github_api.GitHubAPIError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    result = report.CheckResult(
        user=args.user,
        repo=repo_label,
        programs=programs,
        generated_at=now.isoformat().replace("+00:00", "Z"),
    )

    output = report.render(result, args.format)
    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(output)
                if not output.endswith("\n"):
                    handle.write("\n")
        except OSError as exc:
            print(f"Error: could not write {args.output}: {exc}", file=sys.stderr)
            return 2
    else:
        print(output)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
