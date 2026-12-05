# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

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
