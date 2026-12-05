# Encoded program criteria

**Verified 2026-12-05** against the official pages and program terms linked
below. Programs can change their rules at any time; this document and the tool
reflect the criteria as understood on that date.

> **Disclaimer:** Meeting a published threshold is a minimum for consideration,
> not a guarantee of approval. Neither Anthropic nor OpenAI is affiliated with
> this tool, and each organization makes final decisions in its sole discretion.
> Re-check the official pages before applying.

## Value labels

The checker labels every value:

- `measured` — obtained from the GitHub public REST API at check time.
- `manual` — supplied by the user on the command line because it is not in the
  public GitHub API.
- `unknown` — not available, not supplied, or the relevant endpoint failed.

## Claude for Open Source

Official sources:

- Program page: <https://claude.com/contact-sales/claude-for-oss>
- Program terms are linked from the program page. The page states that criteria
  are minimum thresholds for consideration and that meeting them does not
  entitle an applicant to a subscription.

Benefit encoded by the spec: 6 months of Claude Ultra.

### Tracks — need at least one

| Track | Criterion | Threshold | Data source in this tool |
| --- | --- | --- | --- |
| Maintainers / library authors | Dependent repositories **or** dependent packages **or** combined monthly downloads | >= 500 dependent repos, >= 100 dependent packages, or >= 200,000 monthly downloads across registries | `manual` via `--dependent-repos`, `--dependent-packages`, `--monthly-downloads`; otherwise `unknown` |
| Core contributors | Listed committer/maintainer of a recognized foundation or language project | qualitative | `manual` via `--foundation-project NAME`; otherwise `unknown` |
| Active contributors | Merged PRs authored into repositories the user does not own, last 12 months | >= 100 | `measured` using GitHub Search: `type:pr author:{user} is:merged`, filtered to exclude repositories owned by the user and merges older than 12 months |
| Community builders | Unique external contributors with merged PRs to a maintained repository, last 12 months | >= 20 | `measured` only when `--repo` is given: `type:pr repo:{owner}/{repo} is:merged`, paginated to at most 300 results, excluding the repository owner and bots |
| Critical infrastructure | OpenSSF criticality score of a maintained repository | >= 0.4 | `manual` via `--openssf-score`; otherwise `unknown` |

The first track is an OR: any one of the three reach metrics at or above its
threshold meets it. If none is met and at least one value is unknown, the tool
reports the track as unknown rather than not met.

### General requirements — need all

| Criterion | Threshold | Data source in this tool |
| --- | --- | --- |
| GitHub account age | >= 2 years | `measured` from `GET /users/{user}` (`created_at`) |
| Public activity | Activity within the last 90 days | `measured` from the repository's `pushed_at` when `--repo` is supplied; otherwise the latest `created_at` from `GET /users/{user}/events/public`. Event failures are reported as `unknown`. |
| OSI-approved license | At least one maintained/contributed project uses an OSI-approved license | `measured` from `GET /repos/{owner}/{repo}` (`license.spdx_id`) when `--repo` is supplied; otherwise `unknown` |

OSI license identifiers recognized by this tool:

`MIT`, `Apache-2.0`, `BSD-2-Clause`, `BSD-3-Clause`, `GPL-2.0`, `GPL-3.0`,
`LGPL-2.1`, `LGPL-3.0`, `MPL-2.0`, `EPL-2.0`, `ISC`, `Unlicense`, `CC0-1.0`,
`Artistic-2.0`, `Zlib`, `BSL-1.0`.

This list is a practical subset, not the full OSI catalog. A license outside the
subset is reported as not met; check the official OSI list before assuming a
project is ineligible.

## Codex for Open Source

Official sources:

- Program page: <https://developers.openai.com/community/codex-for-oss>
- Application form: <https://openai.com/form/codex-for-oss/>
- Program terms: <https://learn.chatgpt.com/docs/codex-for-oss-terms>

Benefits encoded by the spec: 6 months of ChatGPT Pro with Codex plus API
credits. The program is qualitative: no numeric cutoff is published. It is for
core maintainers of widely used public projects, with factors such as repository
usage, ecosystem importance, evidence of active maintenance, and role or
permissions.

Reported signals (no pass/fail):

| Signal | What is shown | Data source in this tool |
| --- | --- | --- |
| Stars | Count and a present/weak/missing signal | repository `stargazers_count` |
| Forks | Count and signal | repository `forks_count` |
| Watchers | Count and signal | repository `subscribers_count` (fallback `watchers_count`) |
| Open issues | Count and signal | repository `open_issues_count` |
| Activity | Whether pushed within 90 days | repository `pushed_at` |
| Releases | Count on the first page and signal | `GET /repos/{owner}/{repo}/releases` |
| License | Present and OSI-approved or not | repository `license.spdx_id` |
| External contributors | Unique external authors with merged PRs, last 12 months | same search as Claude community track, max 300 results |
| Merged external PRs | Merged PRs from external authors, last 12 months | same repository search results |
| Maintainer role | Whether the user is the repository owner | repository owner login |

Verdict wording is always **signals present / weak / missing**, never
"eligible" or "ineligible".

## API notes

- The tool uses only `urllib` from the Python standard library.
- A token can be supplied through the environment variable named by
  `--token-env` (default `GITHUB_TOKEN`) to raise rate limits.
- HTTP 403/429 responses that indicate rate limiting produce an explicit
  message and exit code `2`.
- GitHub Search API results are capped by GitHub (practically at 1,000 items).
  The tool reads at most 1,000 items for user PRs and 300 for repository PRs.
