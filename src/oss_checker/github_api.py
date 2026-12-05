"""Minimal GitHub REST API client built only on the Python standard library."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

from . import __version__


class GitHubAPIError(Exception):
    """Raised when a GitHub API request cannot be completed."""

    def __init__(
        self,
        message: str,
        status: Optional[int] = None,
        rate_limited: bool = False,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.rate_limited = rate_limited


def _error_message(payload: bytes, status: int) -> str:
    text = payload.decode("utf-8", errors="replace").strip()
    if not text:
        return f"HTTP {status}"
    try:
        data = json.loads(text)
    except ValueError:
        return text
    if isinstance(data, dict):
        message = data.get("message")
        if message:
            return str(message)
    return text


def _format_reset(value: Optional[str]) -> Optional[str]:
    """Render a Unix reset timestamp as human-readable UTC plus the raw value."""

    if value is None:
        return None
    try:
        timestamp = int(value)
    except (TypeError, ValueError):
        return None
    reset_dt = datetime.fromtimestamp(timestamp, tz=timezone.utc)
    return f"{reset_dt.strftime('%Y-%m-%d %H:%M:%S UTC')} (Unix {timestamp})"


class GitHubAPI:
    """Small wrapper around the few GitHub endpoints this tool needs."""

    BASE_URL = "https://api.github.com"

    def __init__(
        self,
        token: Optional[str] = None,
        timeout: float = 30.0,
        base_url: str = BASE_URL,
    ) -> None:
        self.token = token
        self.timeout = timeout
        self.base_url = base_url.rstrip("/")

    def _url(self, path: str, params: Optional[dict[str, Any]] = None) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            url = path
        else:
            url = self.base_url + (path if path.startswith("/") else "/" + path)
        if params:
            clean = {k: v for k, v in params.items() if v is not None}
            if clean:
                url = url + "?" + urllib.parse.urlencode(clean)
        return url

    def _request_json(
        self,
        path: str,
        params: Optional[dict[str, Any]] = None,
    ) -> Any:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"oss-eligibility-checker/{__version__}",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        request = urllib.request.Request(
            self._url(path, params), headers=headers, method="GET"
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            body = exc.read()
            detail = _error_message(body, exc.code)
            remaining = None
            reset = None
            retry_after = None
            if exc.headers is not None:
                remaining = exc.headers.get("X-RateLimit-Remaining")
                reset = exc.headers.get("X-RateLimit-Reset")
                retry_after = exc.headers.get("Retry-After")

            lowered = detail.lower()
            is_rate_limit = exc.code == 429 or (
                exc.code == 403
                and (
                    remaining == "0"
                    or "rate limit" in lowered
                    or "abuse detection" in lowered
                )
            )
            if is_rate_limit:
                message = (
                    "GitHub API rate limit exceeded "
                    f"(HTTP {exc.code}): {detail}. "
                    "Set GITHUB_TOKEN (or pass --token-env with the name of an "
                    "environment variable holding a token) to raise the limit"
                )
                readable_reset = _format_reset(reset)
                if readable_reset:
                    message += f". Rate limit resets at {readable_reset}"
                elif reset:
                    message += f". Rate limit resets at Unix time {reset}"
                if retry_after:
                    message += f". Retry after {retry_after} seconds"
                raise GitHubAPIError(
                    message, status=exc.code, rate_limited=True
                ) from exc
            raise GitHubAPIError(
                f"GitHub API request failed (HTTP {exc.code}): {detail}",
                status=exc.code,
            ) from exc
        except urllib.error.URLError as exc:
            raise GitHubAPIError(
                f"Network error while contacting GitHub API: {exc.reason}"
            ) from exc
        except TimeoutError as exc:
            raise GitHubAPIError(
                "Timed out while contacting GitHub API"
            ) from exc

        if not body:
            return None
        try:
            return json.loads(body.decode("utf-8"))
        except ValueError as exc:
            raise GitHubAPIError(
                "GitHub API returned a response that was not valid JSON"
            ) from exc

    def get_user(self, user: str) -> dict[str, Any]:
        data = self._request_json(f"/users/{urllib.parse.quote(user, safe='')}")
        return data if isinstance(data, dict) else {}

    def get_repo(self, owner: str, repo: str) -> dict[str, Any]:
        path = (
            f"/repos/{urllib.parse.quote(owner, safe='')}/"
            f"{urllib.parse.quote(repo, safe='')}"
        )
        data = self._request_json(path)
        return data if isinstance(data, dict) else {}

    def get_user_events(self, user: str, per_page: int = 100) -> list[dict[str, Any]]:
        data = self._request_json(
            f"/users/{urllib.parse.quote(user, safe='')}/events/public",
            {"per_page": per_page},
        )
        return data if isinstance(data, list) else []

    def get_repo_releases(
        self, owner: str, repo: str, per_page: int = 100
    ) -> list[dict[str, Any]]:
        path = (
            f"/repos/{urllib.parse.quote(owner, safe='')}/"
            f"{urllib.parse.quote(repo, safe='')}/releases"
        )
        data = self._request_json(path, {"per_page": per_page})
        return data if isinstance(data, list) else []

    def search_issues(
        self,
        query: str,
        per_page: int = 100,
        max_items: Optional[int] = None,
        max_pages: int = 10,
    ) -> list[dict[str, Any]]:
        """Return search items, following pages up to ``max_items``/``max_pages``.

        GitHub's search API is capped at 1,000 results, so ten pages of 100 is
        the practical upper bound. Callers that only need a smaller sample can
        pass a lower ``max_items`` (for example, 300 for repository PRs).
        """

        items: list[dict[str, Any]] = []
        page = 1
        while page <= max_pages:
            data = self._request_json(
                "/search/issues",
                {
                    "q": query,
                    "per_page": per_page,
                    "page": page,
                    "sort": "updated",
                    "order": "desc",
                },
            )
            batch: Iterable[Any]
            if isinstance(data, dict):
                batch = data.get("items") or []
            else:
                batch = []
            batch = list(batch)
            items.extend(item for item in batch if isinstance(item, dict))
            if max_items is not None and len(items) >= max_items:
                return items[:max_items]
            if len(batch) < per_page:
                break
            page += 1
        return items[:max_items] if max_items is not None else items
