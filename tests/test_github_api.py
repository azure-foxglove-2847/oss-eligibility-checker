import email.message
import io
import json
import urllib.error
import urllib.parse
from datetime import datetime, timezone

import pytest

from oss_checker import __version__, github_api


class FakeResponse:
    def __init__(self, body=b"{}"):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False


def _http_error(code, body=b"", headers=None, url="https://api.github.com/test"):
    if headers is None:
        headers = email.message.Message()
    return urllib.error.HTTPError(url, code, "error", headers, io.BytesIO(body))


def _message_headers(**values):
    headers = email.message.Message()
    for key, value in values.items():
        headers[key.replace("_", "-")] = str(value)
    return headers


def test_versioned_user_agent_and_bearer_header(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout=None):
        captured["headers"] = request.header_items()
        return FakeResponse(b'{"login": "alice"}')

    monkeypatch.setattr(github_api.urllib.request, "urlopen", fake_urlopen)
    api = github_api.GitHubAPI(token="secret-token")
    assert api.get_user("alice") == {"login": "alice"}

    headers = {key.lower(): value for key, value in dict(captured["headers"]).items()}
    assert headers["user-agent"] == f"oss-eligibility-checker/{__version__}"
    assert headers["authorization"] == "Bearer secret-token"


def test_403_rate_limit_has_readable_reset_and_retry_after(monkeypatch):
    reset = 1765000000
    headers = _message_headers(
        X_RateLimit_Remaining="0",
        X_RateLimit_Reset=str(reset),
        Retry_After="60",
    )

    def fake_urlopen(request, timeout=None):
        raise _http_error(
            403,
            b'{"message": "API rate limit exceeded"}',
            headers=headers,
        )

    monkeypatch.setattr(github_api.urllib.request, "urlopen", fake_urlopen)
    api = github_api.GitHubAPI()

    with pytest.raises(github_api.GitHubAPIError) as exc_info:
        api.get_user("alice")

    error = exc_info.value
    assert error.status == 403
    assert error.rate_limited is True
    readable = datetime.fromtimestamp(reset, tz=timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )
    assert readable in str(error)
    assert f"(Unix {reset})" in str(error)
    assert "Retry after 60 seconds" in str(error)


def test_429_is_flagged_as_rate_limited(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise _http_error(429, b'{"message": "slow down"}')

    monkeypatch.setattr(github_api.urllib.request, "urlopen", fake_urlopen)
    api = github_api.GitHubAPI()

    with pytest.raises(github_api.GitHubAPIError) as exc_info:
        api.get_user("alice")

    assert exc_info.value.status == 429
    assert exc_info.value.rate_limited is True
    assert "rate limit" in str(exc_info.value).lower()


def test_404_is_not_rate_limited(monkeypatch):
    def fake_urlopen(request, timeout=None):
        raise _http_error(404, b'{"message": "Not Found"}')

    monkeypatch.setattr(github_api.urllib.request, "urlopen", fake_urlopen)
    api = github_api.GitHubAPI()

    with pytest.raises(github_api.GitHubAPIError) as exc_info:
        api.get_user("missing")

    assert exc_info.value.status == 404
    assert exc_info.value.rate_limited is False
    assert "Not Found" in str(exc_info.value)


def test_url_error_and_invalid_json(monkeypatch):
    def network_error(request, timeout=None):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(github_api.urllib.request, "urlopen", network_error)
    with pytest.raises(github_api.GitHubAPIError) as exc_info:
        github_api.GitHubAPI().get_user("alice")
    assert "Network error" in str(exc_info.value)

    def invalid_json(request, timeout=None):
        return FakeResponse(b"this is not json")

    monkeypatch.setattr(github_api.urllib.request, "urlopen", invalid_json)
    with pytest.raises(github_api.GitHubAPIError) as exc_info:
        github_api.GitHubAPI().get_user("alice")
    assert "not valid JSON" in str(exc_info.value)


def test_search_pagination_max_items_and_sort_updated(monkeypatch):
    requested = []
    pages = {
        1: [{"id": 1}, {"id": 2}],
        2: [{"id": 3}, {"id": 4}],
    }

    def fake_urlopen(request, timeout=None):
        parsed = urllib.parse.urlparse(request.full_url)
        params = urllib.parse.parse_qs(parsed.query)
        page = int(params["page"][0])
        requested.append(params)
        return FakeResponse(json.dumps({"items": pages.get(page, [])}).encode())

    monkeypatch.setattr(github_api.urllib.request, "urlopen", fake_urlopen)
    api = github_api.GitHubAPI()

    items = api.search_issues("type:pr author:alice", per_page=2, max_items=3)

    assert [item["id"] for item in items] == [1, 2, 3]
    assert [int(params["page"][0]) for params in requested] == [1, 2]
    assert all(params["sort"] == ["updated"] for params in requested)
