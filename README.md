# oss-eligibility-checker

[![CI](https://github.com/azure-foxglove-2847/oss-eligibility-checker/actions/workflows/ci.yml/badge.svg)](https://github.com/azure-foxglove-2847/oss-eligibility-checker/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/downloads/)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![stdlib only](https://img.shields.io/badge/runtime-stdlib--only-lightgrey)](#install)

**Language:** [English](#oss-eligibility-checker) | [日本語](#日本語)

A small, dependency-light Python CLI that checks a GitHub user or repository
against the **public** eligibility criteria of:

- **Anthropic "Claude for Open Source"** — 6 months of Claude Ultra
- **OpenAI "Codex for Open Source"** — 6 months of ChatGPT Pro + API credits

It reports measured values, gaps, and next actions. It **never** claims that
approval is guaranteed, and it labels every value as:

| Label | Meaning |
| --- | --- |
| `measured` | Read from the GitHub public API |
| `manual` | Supplied by the user on the command line |
| `unknown` | Not available from public data |

Program rules and final decisions are controlled by Anthropic and OpenAI. See
[`docs/oss-programs.md`](docs/oss-programs.md) for the encoded criteria, source
URLs, and the verification date (2026-12-05).

## Install

The runtime uses only the Python standard library (Python 3.10+). The package
is not yet published on PyPI, so install it from the repository or a local
checkout:

```bash
# Install directly from the repository
python3 -m pip install "git+https://github.com/azure-foxglove-2847/oss-eligibility-checker.git"

# or, from a local checkout:
python3 -m pip install .
# or, for development / tests:
python3 -m pip install -e ".[test]"
```

## Usage

```bash
oss-check --user USER [--repo OWNER/REPO] [--monthly-downloads N] \
          [--dependent-repos N] [--dependent-packages N] \
          [--openssf-score F] [--foundation-project NAME] \
          [--format text|json|markdown] [--output FILE] \
          [--token-env GITHUB_TOKEN]
```

Examples:

```bash
# Claude + Codex signals for a user, using no repository
oss-check --user azure-foxglove-2847

# Include repository-level checks (license, activity, contributors, releases)
oss-check --user azure-foxglove-2847 --repo owner/project --format markdown

# Manual values that are not in the public GitHub API
oss-check --user azure-foxglove-2847 \
  --monthly-downloads 250000 \
  --dependent-repos 1200 \
  --openssf-score 0.55 \
  --format json
```

### Real measured example (2026-12-05)

The following values come from a real measured run for
`azure-foxglove-2847` on **2026-12-05**, without a repository. They are an
excerpt from [`examples/example-report.json`](examples/example-report.json):

| Criterion | Measured value | Target | Status |
| --- | --- | --- | --- |
| GitHub account age | 0.06 years (created 2026-11-15) | >= 2 years | not met |
| Merged PRs to repositories you do not own (12m) | 0 / 100 | >= 100 | not met |
| Public activity within 90 days | 19 days ago (2026-11-15) | within 90 days | met |

This is a measurement of public signals, not an approval decision.

Set a GitHub token in `GITHUB_TOKEN` (or point `--token-env` at another
environment variable) to raise API rate limits:

```bash
export GITHUB_TOKEN=ghp_...
oss-check --user azure-foxglove-2847 --repo owner/project
```

### Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Report produced successfully |
| `2` | Usage error or GitHub API error (rate limits explicitly say so) |

## What is checked

### Claude for Open Source

The program needs **one track plus all general requirements**. This tool shows
each track separately so you can see which one is closest.

Tracks:

- Dependent repositories >= 500 **or** dependent packages >= 100 **or**
  monthly downloads >= 200,000 (manual inputs)
- Committer/maintainer of a foundation project (manual
  `--foundation-project`)
- >= 100 merged PRs in the last 12 months to repositories the user does not own
  (GitHub Search API, measured)
- >= 20 unique external contributors with merged PRs in a maintained repository
  in the last 12 months (measured when `--repo` is supplied)
- OpenSSF criticality >= 0.4 (manual `--openssf-score`)

General requirements:

- GitHub account age >= 2 years (measured)
- Public activity within the last 90 days (repository `pushed_at` when `--repo`
  is supplied; otherwise the latest public user event; failures are shown as
  unknown)
- OSI-approved license on the repository (measured when `--repo` is supplied)

### Codex for Open Source

This program is qualitative and publishes no numeric cutoff. The tool reports
signals only — `present`, `weak`, or `missing` — never `eligible` or
`ineligible`:

- stars, forks, watchers, open issues
- activity within 90 days and release count
- license presence / OSI approval
- external contributors and merged external PRs in the last 12 months
- whether the user is the repository owner (primary maintainer)

## Output

`text` is human-readable. `json` is stable machine-readable data. `markdown`
produces tables suitable for an issue or pull request. Every report ends with a
**Next actions** list: changeable items are sorted by smallest numeric gap
first, unknown or manual-input items follow, and account-age advice is always
last because the user cannot change it directly.

## Python API

The same fetch and criteria code used by the CLI is available as a stable
library function. It returns a `CheckResult` containing both program reports.

```python
from oss_checker import ManualInputs, check_eligibility

result = check_eligibility(
    "azure-foxglove-2847",
    repo="owner/project",  # optional; enables license/contributor checks
    manual=ManualInputs(monthly_downloads=250000),
    # token="ghp_...",     # defaults to GITHUB_TOKEN from the environment
)

for program in result.programs:
    print(program.program)
    for criterion in program.criteria:
        print(criterion.key, criterion.status, criterion.current)
```

`check_eligibility(user, repo=None, manual=None, token=None, api=None)` accepts
a `ManualInputs` instance or a mapping for `manual`, and an optional pre-built
API client via `api` (useful for tests). The main data types (`Criterion`,
`ManualInputs`, `ProgramReport`, `CheckResult`) and `GitHubAPIError` are
re-exported from the package.

## Troubleshooting

- **Rate limits (HTTP 403/429):** set `GITHUB_TOKEN` (or point `--token-env` at
  another environment variable). Rate-limit messages include the reset time in
  UTC and, when GitHub provides it, a `Retry-After` value in seconds.
- **Codex signals are all "missing" without `--repo`:** most Codex signals
  (stars, forks, releases, license, maintainer role) are repository-level. Pass
  `--repo OWNER/REPO` to inspect them.
- **404 on `--repo`:** confirm the repository exists, is public, and uses the
  exact `OWNER/REPO` spelling. Private repositories are not visible without a
  token that has access.

## Development

```bash
python3 -m pip install -e ".[test]"
python3 -m pytest -q
```

All tests mock GitHub API access; the test suite performs no network calls.

Without installing, run from a source checkout:

```bash
PYTHONPATH=src python3 -m oss_checker.cli --help
```

## Disclaimer

This project is not affiliated with Anthropic or OpenAI. It is an informational
checker, not legal, financial, or program-approval advice. Verify current terms
directly with each program before relying on any result.

---

## 日本語

GitHub ユーザーまたはリポジトリを、以下 2 プログラムの**公開されている**応募条件と
照合する小さな CLI です。

- Anthropic「Claude for Open Source」— Claude Ultra 6 か月
- OpenAI「Codex for Open Source」— ChatGPT Pro 6 か月 + API クレジット

測定値、不足分、次に取るべき行動を表示します。**承認を保証するものではありません。**
各値には `measured`（GitHub API で測定）、`manual`（ユーザー入力）、`unknown`
（公開データから取得不可）のラベルが付きます。

### インストール

```bash
python3 -m pip install .
```

### 使い方

```bash
oss-check --user USER --repo OWNER/REPO --format text
oss-check --user USER --monthly-downloads 250000 --format json
```

`GITHUB_TOKEN` を設定すると API のレート制限が緩和されます。`--token-env` で別の
環境変数名を指定できます。

終了コードは `0`（成功）または `2`（引数エラー / API エラー）です。レート制限の
場合はその旨を明示します。

### テスト

```bash
python3 -m pytest -q
```

テストはすべて GitHub API をモックしており、ネットワーク通信は行いません。

### 免責事項

本プロジェクトは Anthropic / OpenAI とは無関係です。表示される結果は情報提供のみを
目的としており、プログラムの承認を保証するものではありません。最新の規約は各
プログラムの公式ページで確認してください。
