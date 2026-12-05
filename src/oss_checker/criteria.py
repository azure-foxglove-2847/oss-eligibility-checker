"""Pure functions that turn GitHub data into criteria results.

Nothing in this module performs network I/O. Every value carries a source
label of ``measured`` (GitHub API), ``manual`` (supplied by the user), or
``unknown`` (not available from public data).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

OSI_LICENSES = frozenset(
    {
        "MIT",
        "Apache-2.0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "GPL-2.0",
        "GPL-3.0",
        "LGPL-2.1",
        "LGPL-3.0",
        "MPL-2.0",
        "EPL-2.0",
        "ISC",
        "Unlicense",
        "CC0-1.0",
        "Artistic-2.0",
        "Zlib",
        "BSL-1.0",
    }
)

BOT_LOGINS = frozenset(
    {
        "dependabot",
        "dependabot[bot]",
        "github-actions",
        "github-actions[bot]",
        "renovate",
        "renovate[bot]",
    }
)

CLAUDE = "Claude for Open Source"
CODEX = "Codex for Open Source"

STATUS_MET = "met"
STATUS_NOT_MET = "not met"
STATUS_UNKNOWN = "unknown"
STATUS_SIGNAL = "signal"

SOURCE_MEASURED = "measured"
SOURCE_MANUAL = "manual"
SOURCE_UNKNOWN = "unknown"


@dataclass
class Criterion:
    """One measured requirement or qualitative signal."""

    key: str
    label: str
    target: str
    current: str
    status: str
    source: str
    gap: str = ""
    gap_value: Optional[float] = None
    next_action: Optional[str] = None
    note: str = ""
    verdict: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ManualInputs:
    """Values that cannot be obtained from the public GitHub API."""

    monthly_downloads: Optional[int] = None
    dependent_repos: Optional[int] = None
    dependent_packages: Optional[int] = None
    openssf_score: Optional[float] = None
    foundation_project: Optional[str] = None


@dataclass
class ProgramReport:
    program: str
    criteria: list[Criterion] = field(default_factory=list)
    summary: str = ""


# ---------------------------------------------------------------------------
# Formatting and date helpers
# ---------------------------------------------------------------------------


def _fmt(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:.4g}"


def _fmt_gap(value: float, unit: str = "") -> str:
    if value <= 0:
        return "none"
    return f"{_fmt(value)}{unit}"


def parse_datetime(value: Any) -> Optional[datetime]:
    """Parse an ISO-8601 timestamp and return an aware UTC datetime."""

    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    else:
        text = str(value).strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _utc_now(now: Optional[datetime] = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    parsed = parse_datetime(now)
    return parsed if parsed is not None else datetime.now(timezone.utc)


def _repo_owner_from_item(item: dict[str, Any]) -> Optional[str]:
    repository_url = item.get("repository_url")
    if isinstance(repository_url, str) and repository_url:
        parts = repository_url.rstrip("/").split("/")
        if len(parts) >= 2:
            return parts[-2]
    repository = item.get("repository")
    if isinstance(repository, dict):
        owner = repository.get("owner")
        if isinstance(owner, dict) and owner.get("login"):
            return str(owner["login"])
    return None


def _merged_at(item: dict[str, Any]) -> Optional[datetime]:
    pull = item.get("pull_request")
    if isinstance(pull, dict):
        parsed = parse_datetime(pull.get("merged_at"))
        if parsed is not None:
            return parsed
    for key in ("closed_at", "updated_at", "created_at"):
        parsed = parse_datetime(item.get(key))
        if parsed is not None:
            return parsed
    return None


def _author_login(item: dict[str, Any]) -> Optional[str]:
    user = item.get("user")
    if isinstance(user, dict) and user.get("login"):
        return str(user["login"])
    return None


def is_bot(login: str) -> bool:
    lowered = login.strip().lower()
    return (
        lowered in BOT_LOGINS
        or lowered.endswith("[bot]")
        or lowered.startswith("dependabot")
        or lowered.startswith("renovate")
    )


# ---------------------------------------------------------------------------
# Derived counts and track helpers
# ---------------------------------------------------------------------------


def dependency_track_status(
    dependent_repos: Optional[int],
    dependent_packages: Optional[int],
    monthly_downloads: Optional[int],
) -> str:
    """Return the status of the OR-based dependency-reach track.

    Any one known value reaching its threshold meets the track. If nothing is
    met and at least one value is unavailable, the track is unknown.
    """

    checks = (
        (dependent_repos, 500),
        (dependent_packages, 100),
        (monthly_downloads, 200000),
    )
    if any(value is not None and value >= target for value, target in checks):
        return STATUS_MET
    if any(value is None for value, _ in checks):
        return STATUS_UNKNOWN
    return STATUS_NOT_MET


def count_external_merged_prs(
    items: Iterable[dict[str, Any]],
    username: str,
    since: datetime,
) -> int:
    """Count merged PRs by ``username`` outside repositories they own.

    Search results are not assumed to be filtered or deduplicated, so the
    repository owner and merge date are checked here.
    """

    since_dt = _utc_now(since)
    lowered_user = username.strip().lower()
    count = 0
    for item in items:
        owner = _repo_owner_from_item(item)
        if owner is not None and owner.lower() == lowered_user:
            continue
        merged = _merged_at(item)
        if merged is None or merged < since_dt:
            continue
        count += 1
    return count


def count_external_contributors(
    items: Iterable[dict[str, Any]],
    repo_owner: str,
    since: datetime,
) -> int:
    """Count unique external authors with merged PRs in the window."""

    since_dt = _utc_now(since)
    lowered_owner = repo_owner.strip().lower()
    authors: set[str] = set()
    for item in items:
        login = _author_login(item)
        if login is None:
            continue
        lowered = login.lower()
        if lowered == lowered_owner or is_bot(login):
            continue
        merged = _merged_at(item)
        if merged is None or merged < since_dt:
            continue
        authors.add(lowered)
    return len(authors)


def _any_status(statuses: Iterable[str]) -> str:
    statuses = list(statuses)
    if any(status == STATUS_MET for status in statuses):
        return STATUS_MET
    if any(status == STATUS_UNKNOWN for status in statuses):
        return STATUS_UNKNOWN
    return STATUS_NOT_MET


def _all_status(statuses: Iterable[str]) -> str:
    statuses = list(statuses)
    if all(status == STATUS_MET for status in statuses):
        return STATUS_MET
    if any(status == STATUS_NOT_MET for status in statuses):
        return STATUS_NOT_MET
    return STATUS_UNKNOWN


# ---------------------------------------------------------------------------
# Individual criteria
# ---------------------------------------------------------------------------


def _manual_metric(
    key: str,
    label: str,
    value: Optional[float],
    threshold: float,
    flag: str,
    unit: str = "",
    target_text: Optional[str] = None,
) -> Criterion:
    target = target_text or f">= {_fmt(threshold)}{unit}"
    if value is None:
        return Criterion(
            key=key,
            label=label,
            target=target,
            current="unknown",
            status=STATUS_UNKNOWN,
            source=SOURCE_UNKNOWN,
            gap="unknown",
            next_action=(
                f"Provide {flag} (manual input); this value is not available "
                "from the public GitHub API."
            ),
        )

    met = value >= threshold
    gap_value = max(0.0, float(threshold) - float(value))
    return Criterion(
        key=key,
        label=label,
        target=target,
        current=f"{_fmt(value)}{unit}",
        status=STATUS_MET if met else STATUS_NOT_MET,
        source=SOURCE_MANUAL,
        gap=_fmt_gap(gap_value, unit),
        gap_value=gap_value,
        next_action=(
            None
            if met
            else f"Increase {label.lower()} to at least {_fmt(threshold)}{unit}."
        ),
    )


def criterion_account_age(
    created_at: Any, now: Optional[datetime] = None
) -> Criterion:
    now_dt = _utc_now(now)
    created = parse_datetime(created_at)
    if created is None:
        return Criterion(
            key="account_age",
            label="GitHub account age",
            target=">= 2 years",
            current="unknown",
            status=STATUS_UNKNOWN,
            source=SOURCE_UNKNOWN,
            gap="unknown",
            next_action="GitHub did not expose a usable account creation date.",
        )

    age_days = max(0.0, (now_dt - created).total_seconds() / 86400.0)
    age_years = age_days / 365.25
    met = age_days >= 2 * 365.25
    gap_years = max(0.0, 2.0 - age_years)
    return Criterion(
        key="account_age",
        label="GitHub account age",
        target=">= 2 years",
        current=f"{age_years:.2f} years (created {created.date().isoformat()})",
        status=STATUS_MET if met else STATUS_NOT_MET,
        source=SOURCE_MEASURED,
        gap=_fmt_gap(gap_years, " years"),
        gap_value=gap_years,
        next_action=(
            None
            if met
            else "Account age cannot be changed directly; keep the account active while it ages."
        ),
    )


def _latest_event_time(events: Optional[Iterable[dict[str, Any]]]) -> Optional[datetime]:
    latest: Optional[datetime] = None
    if not events:
        return None
    for event in events:
        if not isinstance(event, dict):
            continue
        created = parse_datetime(event.get("created_at"))
        if created is not None and (latest is None or created > latest):
            latest = created
    return latest


def criterion_activity(
    *,
    repo_pushed_at: Any = None,
    events: Optional[Iterable[dict[str, Any]]] = None,
    repo_given: bool = False,
    now: Optional[datetime] = None,
) -> Criterion:
    now_dt = _utc_now(now)
    latest = parse_datetime(repo_pushed_at) if repo_given else None
    source_detail = "repository pushed_at"
    if latest is None and not repo_given:
        latest = _latest_event_time(events)
        source_detail = "latest public user event"

    if latest is None:
        return Criterion(
            key="recent_activity",
            label="Public activity within 90 days",
            target="activity within 90 days",
            current="unknown",
            status=STATUS_UNKNOWN,
            source=SOURCE_UNKNOWN,
            gap="unknown",
            next_action=(
                "Public activity could not be determined; provide --repo or "
                "retry later."
            ),
        )

    age_days = max(0, int((now_dt - latest).total_seconds() // 86400))
    met = age_days <= 90
    gap_days = max(0, age_days - 90)
    return Criterion(
        key="recent_activity",
        label="Public activity within 90 days",
        target="activity within 90 days",
        current=f"{age_days} days ago ({latest.date().isoformat()}, {source_detail})",
        status=STATUS_MET if met else STATUS_NOT_MET,
        source=SOURCE_MEASURED,
        gap=_fmt_gap(gap_days, " days") if not met else "none",
        gap_value=float(gap_days),
        next_action=(
            None
            if met
            else "Push a public commit or open/merge a public issue or PR within 90 days."
        ),
    )


def criterion_license(
    spdx_id: Optional[str],
    *,
    repo_given: bool,
    license_name: Optional[str] = None,
) -> Criterion:
    target = "OSI-approved license"
    if not repo_given:
        return Criterion(
            key="license",
            label="OSI-approved license",
            target=target,
            current="unknown (no repository supplied)",
            status=STATUS_UNKNOWN,
            source=SOURCE_UNKNOWN,
            gap="unknown",
            next_action=(
                "Provide --repo OWNER/REPO to check the repository license."
            ),
        )

    current = spdx_id or license_name or "none"
    if spdx_id in OSI_LICENSES:
        return Criterion(
            key="license",
            label="OSI-approved license",
            target=target,
            current=str(spdx_id),
            status=STATUS_MET,
            source=SOURCE_MEASURED,
            gap="none",
            gap_value=0.0,
        )

    return Criterion(
        key="license",
        label="OSI-approved license",
        target=target,
        current=str(current),
        status=STATUS_NOT_MET,
        source=SOURCE_MEASURED,
        gap="OSI-approved license required",
        next_action=(
            "Add an OSI-approved license (for example MIT, Apache-2.0, or GPL-3.0) "
            "to the repository."
        ),
    )


def criterion_foundation(foundation_project: Optional[str]) -> Criterion:
    target = "committer/maintainer of a foundation project"
    if foundation_project:
        return Criterion(
            key="foundation_project",
            label="Foundation project maintainer",
            target=target,
            current=f"maintainer/committer of {foundation_project}",
            status=STATUS_MET,
            source=SOURCE_MANUAL,
            gap="none",
            gap_value=0.0,
        )
    return Criterion(
        key="foundation_project",
        label="Foundation project maintainer",
        target=target,
        current="unknown",
        status=STATUS_UNKNOWN,
        source=SOURCE_UNKNOWN,
        gap="unknown",
        next_action=(
            "If you are a committer or maintainer of a foundation project, "
            "provide --foundation-project NAME."
        ),
    )


def criterion_openssf(score: Optional[float]) -> Criterion:
    return _manual_metric(
        key="openssf_score",
        label="OpenSSF criticality score",
        value=score,
        threshold=0.4,
        flag="--openssf-score",
        target_text=">= 0.4",
    )


def criterion_merged_external_prs(count: Optional[int]) -> Criterion:
    target = ">= 100 merged PRs in the last 12 months"
    if count is None:
        return Criterion(
            key="merged_external_prs",
            label="Merged PRs to repositories you do not own (12m)",
            target=target,
            current="unknown",
            status=STATUS_UNKNOWN,
            source=SOURCE_UNKNOWN,
            gap="unknown",
            next_action=(
                "GitHub search data was unavailable; retry, preferably with a "
                "token to raise rate limits."
            ),
        )
    met = count >= 100
    gap_value = float(max(0, 100 - count))
    return Criterion(
        key="merged_external_prs",
        label="Merged PRs to repositories you do not own (12m)",
        target=target,
        current=str(count),
        status=STATUS_MET if met else STATUS_NOT_MET,
        source=SOURCE_MEASURED,
        gap=_fmt_gap(gap_value),
        gap_value=gap_value,
        next_action=(
            None
            if met
            else f"Contribute {int(gap_value)} more merged PR(s) to repositories you do not own."
        ),
    )


def criterion_external_contributors(
    count: Optional[int], *, repo_given: bool
) -> Criterion:
    target = ">= 20 unique external contributors with merged PRs (12m)"
    if not repo_given:
        return Criterion(
            key="external_contributors",
            label="Unique external contributors with merged PRs (12m)",
            target=target,
            current="unknown (no repository supplied)",
            status=STATUS_UNKNOWN,
            source=SOURCE_UNKNOWN,
            gap="unknown",
            next_action=(
                "Provide --repo OWNER/REPO to count external contributors."
            ),
        )
    if count is None:
        return Criterion(
            key="external_contributors",
            label="Unique external contributors with merged PRs (12m)",
            target=target,
            current="unknown",
            status=STATUS_UNKNOWN,
            source=SOURCE_UNKNOWN,
            gap="unknown",
            next_action="GitHub search data was unavailable; retry with a token.",
        )

    met = count >= 20
    gap_value = float(max(0, 20 - count))
    return Criterion(
        key="external_contributors",
        label="Unique external contributors with merged PRs (12m)",
        target=target,
        current=str(count),
        status=STATUS_MET if met else STATUS_NOT_MET,
        source=SOURCE_MEASURED,
        gap=_fmt_gap(gap_value),
        gap_value=gap_value,
        next_action=(
            None
            if met
            else f"Attract {int(gap_value)} more unique external contributor(s) with merged PRs."
        ),
    )


# ---------------------------------------------------------------------------
# Program builders
# ---------------------------------------------------------------------------


def build_claude_report(
    *,
    user_data: dict[str, Any],
    repo_data: Optional[dict[str, Any]] = None,
    events: Optional[Iterable[dict[str, Any]]] = None,
    external_merged_prs: Optional[int] = None,
    external_contributors: Optional[int] = None,
    manual: Optional[ManualInputs] = None,
    now: Optional[datetime] = None,
) -> ProgramReport:
    manual = manual or ManualInputs()
    repo_given = repo_data is not None

    dependency_criteria = [
        _manual_metric(
            "dependent_repos",
            "Dependent repositories",
            manual.dependent_repos,
            500,
            "--dependent-repos",
        ),
        _manual_metric(
            "dependent_packages",
            "Dependent packages",
            manual.dependent_packages,
            100,
            "--dependent-packages",
        ),
        _manual_metric(
            "monthly_downloads",
            "Monthly downloads",
            manual.monthly_downloads,
            200000,
            "--monthly-downloads",
        ),
    ]

    merged_prs = criterion_merged_external_prs(external_merged_prs)
    contributors = criterion_external_contributors(
        external_contributors, repo_given=repo_given
    )
    foundation = criterion_foundation(manual.foundation_project)
    openssf = criterion_openssf(manual.openssf_score)

    license_name = None
    spdx_id = None
    if repo_data is not None:
        license_info = repo_data.get("license")
        if isinstance(license_info, dict):
            spdx_id = license_info.get("spdx_id")
            license_name = license_info.get("name")
        else:
            spdx_id = repo_data.get("license_spdx_id")

    account_age = criterion_account_age(user_data.get("created_at"), now=now)
    activity = criterion_activity(
        repo_pushed_at=(repo_data or {}).get("pushed_at"),
        events=events,
        repo_given=repo_given,
        now=now,
    )
    license_criterion = criterion_license(
        spdx_id, repo_given=repo_given, license_name=license_name
    )

    track_status = _any_status(
        [
            dependency_track_status(
                manual.dependent_repos,
                manual.dependent_packages,
                manual.monthly_downloads,
            ),
            foundation.status,
            merged_prs.status,
            contributors.status,
            openssf.status,
        ]
    )
    general_status = _all_status(
        [account_age.status, activity.status, license_criterion.status]
    )

    criteria = [
        *dependency_criteria,
        foundation,
        merged_prs,
        contributors,
        openssf,
        account_age,
        activity,
        license_criterion,
    ]

    summary = (
        "Track requirement (at least one): "
        f"{track_status}. General requirements (all required): {general_status}. "
        "This is a measurement of public signals, not an approval decision."
    )
    return ProgramReport(program=CLAUDE, criteria=criteria, summary=summary)


def _signal(
    *,
    key: str,
    label: str,
    target: str,
    current: str,
    verdict: str,
    source: str,
    next_action: Optional[str] = None,
    note: str = "",
) -> Criterion:
    return Criterion(
        key=key,
        label=label,
        target=target,
        current=current,
        status=STATUS_SIGNAL,
        source=source,
        gap=verdict,
        gap_value=None,
        next_action=next_action,
        note=note,
        verdict=verdict,
    )


def _count_signal(
    *,
    key: str,
    label: str,
    value: Optional[float],
    present_at: float,
    unit: str = "",
    target: Optional[str] = None,
    repo_given: bool,
    action: Optional[str] = None,
) -> Criterion:
    target_text = target or f">= {_fmt(present_at)}{unit} for a strong signal"
    if not repo_given:
        return _signal(
            key=key,
            label=label,
            target=target_text,
            current="unknown (no repository supplied)",
            verdict="missing",
            source=SOURCE_UNKNOWN,
            next_action="Provide --repo OWNER/REPO to inspect this signal.",
        )
    if value is None:
        return _signal(
            key=key,
            label=label,
            target=target_text,
            current="unknown",
            verdict="missing",
            source=SOURCE_UNKNOWN,
            next_action="This signal was unavailable from the GitHub API.",
        )
    if value >= present_at:
        verdict = "present"
    elif value > 0:
        verdict = "weak"
    else:
        verdict = "missing"
    return _signal(
        key=key,
        label=label,
        target=target_text,
        current=f"{_fmt(value)}{unit}",
        verdict=verdict,
        source=SOURCE_MEASURED,
        next_action=action if verdict != "present" else None,
    )


def _codex_activity(
    repo_data: Optional[dict[str, Any]],
    *,
    now: Optional[datetime] = None,
) -> Criterion:
    label = "Recent activity"
    target = "pushed within 90 days"
    if repo_data is None:
        return _signal(
            key="activity",
            label=label,
            target=target,
            current="unknown (no repository supplied)",
            verdict="missing",
            source=SOURCE_UNKNOWN,
            next_action="Provide --repo OWNER/REPO to inspect activity.",
        )
    latest = parse_datetime(repo_data.get("pushed_at"))
    if latest is None:
        return _signal(
            key="activity",
            label=label,
            target=target,
            current="unknown",
            verdict="missing",
            source=SOURCE_UNKNOWN,
        )
    now_dt = _utc_now(now)
    age_days = max(0, int((now_dt - latest).total_seconds() // 86400))
    if age_days <= 90:
        verdict = "present"
    elif age_days <= 365:
        verdict = "weak"
    else:
        verdict = "missing"
    return _signal(
        key="activity",
        label=label,
        target=target,
        current=f"{age_days} days since last push ({latest.date().isoformat()})",
        verdict=verdict,
        source=SOURCE_MEASURED,
        next_action=(
            None
            if verdict == "present"
            else "Push a public commit to show recent activity."
        ),
    )


def _codex_license(repo_data: Optional[dict[str, Any]]) -> Criterion:
    label = "License"
    target = "OSI-approved license preferred"
    if repo_data is None:
        return _signal(
            key="license",
            label=label,
            target=target,
            current="unknown (no repository supplied)",
            verdict="missing",
            source=SOURCE_UNKNOWN,
            next_action="Provide --repo OWNER/REPO to inspect the license.",
        )
    license_info = repo_data.get("license")
    spdx_id = None
    name = None
    if isinstance(license_info, dict):
        spdx_id = license_info.get("spdx_id")
        name = license_info.get("name")
    if spdx_id in OSI_LICENSES:
        return _signal(
            key="license",
            label=label,
            target=target,
            current=str(spdx_id),
            verdict="present",
            source=SOURCE_MEASURED,
        )
    if spdx_id or name:
        return _signal(
            key="license",
            label=label,
            target=target,
            current=str(spdx_id or name),
            verdict="weak",
            source=SOURCE_MEASURED,
            next_action="Consider adding an OSI-approved license.",
        )
    return _signal(
        key="license",
        label=label,
        target=target,
        current="none",
        verdict="missing",
        source=SOURCE_MEASURED,
        next_action="Add an OSI-approved license (for example MIT or Apache-2.0).",
    )


def _codex_releases(
    releases: Optional[Iterable[dict[str, Any]]],
    *,
    repo_given: bool,
) -> Criterion:
    label = "Releases"
    target = ">= 1 release on the first page"
    if not repo_given:
        return _signal(
            key="releases",
            label=label,
            target=target,
            current="unknown (no repository supplied)",
            verdict="missing",
            source=SOURCE_UNKNOWN,
            next_action="Provide --repo OWNER/REPO to inspect releases.",
        )
    if releases is None:
        return _signal(
            key="releases",
            label=label,
            target=target,
            current="unknown",
            verdict="missing",
            source=SOURCE_UNKNOWN,
        )
    count = sum(1 for item in releases if isinstance(item, dict))
    verdict = "present" if count >= 1 else "missing"
    return _signal(
        key="releases",
        label=label,
        target=target,
        current=str(count),
        verdict=verdict,
        source=SOURCE_MEASURED,
        next_action=(
            None if count >= 1 else "Publish a tagged release with notes."
        ),
    )


def _codex_maintainer_role(
    user: str,
    repo_data: Optional[dict[str, Any]],
) -> Criterion:
    label = "Maintainer role"
    target = "repository owner / primary maintainer"
    if repo_data is None:
        return _signal(
            key="maintainer_role",
            label=label,
            target=target,
            current="unknown (no repository supplied)",
            verdict="missing",
            source=SOURCE_UNKNOWN,
            next_action="Provide --repo OWNER/REPO to check the maintainer role.",
        )
    owner = repo_data.get("owner")
    owner_login = None
    if isinstance(owner, dict):
        owner_login = owner.get("login")
    if not owner_login:
        full_name = repo_data.get("full_name")
        if isinstance(full_name, str) and "/" in full_name:
            owner_login = full_name.split("/", 1)[0]
    if not owner_login:
        return _signal(
            key="maintainer_role",
            label=label,
            target=target,
            current="unknown",
            verdict="missing",
            source=SOURCE_UNKNOWN,
        )
    if owner_login.lower() == user.lower():
        verdict = "present"
        current = f"{user} owns the repository"
    else:
        verdict = "weak"
        current = f"{user} is not the repository owner ({owner_login})"
    return _signal(
        key="maintainer_role",
        label=label,
        target=target,
        current=current,
        verdict=verdict,
        source=SOURCE_MEASURED,
    )


def build_codex_report(
    *,
    user: str,
    repo_data: Optional[dict[str, Any]] = None,
    releases: Optional[Iterable[dict[str, Any]]] = None,
    external_contributors: Optional[int] = None,
    external_merged_prs: Optional[int] = None,
    now: Optional[datetime] = None,
) -> ProgramReport:
    repo_given = repo_data is not None
    data = repo_data or {}

    watchers = data.get("subscribers_count")
    if watchers is None:
        watchers = data.get("watchers_count")

    criteria = [
        _count_signal(
            key="stars",
            label="Stars",
            value=data.get("stargazers_count"),
            present_at=100,
            repo_given=repo_given,
            action="Grow visibility and ask satisfied users to star the repository.",
        ),
        _count_signal(
            key="forks",
            label="Forks",
            value=data.get("forks_count"),
            present_at=20,
            repo_given=repo_given,
            action="Encourage downstream reuse and forks.",
        ),
        _count_signal(
            key="watchers",
            label="Watchers",
            value=watchers,
            present_at=10,
            repo_given=repo_given,
            action="Encourage users to watch the repository for updates.",
        ),
        _count_signal(
            key="open_issues",
            label="Open issues",
            value=data.get("open_issues_count"),
            present_at=1,
            target="> 0 indicates an active issue tracker",
            repo_given=repo_given,
        ),
        _codex_activity(repo_data, now=now),
        _codex_releases(releases, repo_given=repo_given),
        _codex_license(repo_data),
        _count_signal(
            key="external_contributors",
            label="External contributors with merged PRs (12m)",
            value=external_contributors,
            present_at=20,
            repo_given=repo_given,
            action="Mentor and merge PRs from new external contributors.",
        ),
        _count_signal(
            key="external_merged_prs",
            label="Merged PRs from external authors (12m)",
            value=external_merged_prs,
            present_at=100,
            repo_given=repo_given,
            action="Increase review capacity so external PRs can be merged.",
        ),
        _codex_maintainer_role(user, repo_data),
    ]

    summary = (
        "Codex for Open Source is assessed qualitatively; no numeric cutoff is "
        "published. Each row is a signal (present / weak / missing), not an "
        "eligible / ineligible verdict."
    )
    return ProgramReport(program=CODEX, criteria=criteria, summary=summary)
