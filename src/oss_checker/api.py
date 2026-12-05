"""Public library entry point for oss-eligibility-checker."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Mapping, Optional, Union

from . import criteria, github_api, report

ManualArg = Union[criteria.ManualInputs, Mapping[str, object], None]


def check_eligibility(
    user: str,
    repo: Optional[str] = None,
    manual: ManualArg = None,
    token: Optional[str] = None,
    api: Optional[github_api.GitHubAPI] = None,
) -> report.CheckResult:
    """Check ``user`` (and optionally ``repo``) against both programs.

    This reuses the same fetch and criteria code as the CLI. Pass ``api`` to
    supply a compatible client (useful for testing); otherwise a client is
    created with ``token`` or ``GITHUB_TOKEN`` from the environment. ``manual``
    accepts a :class:`~oss_checker.criteria.ManualInputs` instance or a mapping
    of its fields.
    """

    from .cli import _parse_repo, fetch_reports

    repo_parts = _parse_repo(repo)

    if manual is None:
        manual_inputs = criteria.ManualInputs()
    elif isinstance(manual, criteria.ManualInputs):
        manual_inputs = manual
    else:
        manual_inputs = criteria.ManualInputs(**dict(manual))

    if api is None:
        effective_token = token if token is not None else os.environ.get("GITHUB_TOKEN")
        api = github_api.GitHubAPI(token=effective_token)

    now = datetime.now(timezone.utc)
    programs, repo_label = fetch_reports(
        user=user,
        repo_parts=repo_parts,
        manual=manual_inputs,
        api=api,
        now=now,
    )

    return report.CheckResult(
        user=user,
        repo=repo_label,
        programs=programs,
        generated_at=now.isoformat().replace("+00:00", "Z"),
    )
