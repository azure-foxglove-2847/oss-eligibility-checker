# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-05

### Added

- Public library API: `check_eligibility(user, repo=None, manual=None,
  token=None, api=None)` plus re-exported `Criterion`, `ManualInputs`,
  `ProgramReport`, `CheckResult`, and `GitHubAPIError`; ships a `py.typed`
  marker.
- `tests/test_github_api.py` covering versioned `User-Agent` and `Bearer`
  headers, rate-limit responses, `URLError`, invalid JSON, and search
  pagination (all mocked, no network).
- `tests/test_api.py` proving `check_eligibility` returns both program
  reports.
- Publish workflow that builds, runs `twine check`, and is prepared for PyPI
  Trusted Publishing on release.
- Repository, Issues, Changelog, and Documentation project URLs.

### Changed

- Search queries now include a `merged:>=` date filter for the 12-month
  window, and search results sort by `updated`.
- `User-Agent` now derives from the package version instead of a hard-coded
  string.
- Rate-limit errors include a human-readable UTC reset time (keeping the Unix
  value) and `Retry-After` seconds when GitHub provides them.
- `--openssf-score` must be between `0.0` and `1.0`; out-of-range values are a
  usage error (exit `2`).
- Next actions always place account-age advice last, regardless of its gap.
- README refreshed with badges, a language switch, a git install command, a
  real measured example, a Python API section, and troubleshooting guidance.
- Version bumped to `0.1.1`.

## [0.1.0] - 2026-12-05

### Added

- Initial `oss-check` CLI with `--user`, optional `--repo`, manual criteria
  inputs, `text` / `json` / `markdown` output, output-file support, and a
  configurable token environment variable.
- Claude for Open Source criteria: dependency/dependents/downloads track,
  foundation maintainer, merged external PRs, external contributors, OpenSSF
  criticality, account age, recent activity, and OSI license.
- Codex for Open Source qualitative signals: repository popularity, activity,
  releases, license, external contributors, merged external PRs, and maintainer
  role.
- Per-criterion `measured` / `manual` / `unknown` source labels and a
  gap-sorted next-actions list.
- Explicit rate-limit messaging and exit code `2` for usage/API errors.
- Documentation of encoded criteria with source URLs and a 2026-12-05
  verification date.
- Pytest suite with all GitHub API access mocked (no network).
- GitHub Actions CI for Python 3.10, 3.11, and 3.12.
