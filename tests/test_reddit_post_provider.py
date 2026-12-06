from __future__ import annotations

from datetime import datetime, timezone
import logging

import pytest

from core.reddit_post_provider import (
    FallbackRedditPostProvider,
    ArcticShiftProvider,
    PullPushProvider,
    RedditFetchRequest,
    RedditHtmlProvider,
    RedditProviderResult,
    RedditProviderHttpError,
    RedditProviderUnavailableError,
    RedditRssProvider,
    build_reddit_post_provider,
    normalize_reddit_provider_id,
    _SESSION_PRIMARY_SOURCE_BY_CACHE_KEY,
)


class _StubResponse:
    def __init__(self, payload: dict | None = None, status_code: int = 200, content: bytes | None = None) -> None:
        self._payload = payload
        self.status_code = status_code
        self.content = content or b""

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"http {self.status_code}")

    def json(self) -> dict:
        return self._payload or {}


@pytest.fixture(autouse=True)
def _clear_reddit_session_sources():
    _SESSION_PRIMARY_SOURCE_BY_CACHE_KEY.clear()
    yield
    _SESSION_PRIMARY_SOURCE_BY_CACHE_KEY.clear()



@pytest.fixture(autouse=True)
def _isolated_reddit_rate_limiter():
    """Tests here record blocked responses in the process-wide limiter; never leak them.

    Without this, a later file in the same process (the Reddit runtime tests)
    sees Reddit as blocked and its fetches are skipped.
    """
    from core.reddit_rate_limiter import RedditRateLimiter

    RedditRateLimiter.reset()
    yield
    RedditRateLimiter.reset()

def test_normalize_reddit_provider_uses_canonical_default() -> None:
    from core.settings.default_contract import require_canonical_default
    expected = require_canonical_default("widgets.reddit.provider")
    assert normalize_reddit_provider_id(None) == expected
    assert normalize_reddit_provider_id("unknown") == expected
    assert normalize_reddit_provider_id("rss") == "rss"
    assert normalize_reddit_provider_id("html") == "html"
    assert normalize_reddit_provider_id("public_json") == "public_json"
    assert normalize_reddit_provider_id(" Arctic_Shift ") == "arctic_shift"


def test_arctic_shift_uses_documented_api_and_shared_post_shape(monkeypatch):
    calls = []
    def get(url, **kwargs):
        calls.append((url, kwargs))
        return _StubResponse({"data": [
            {"title": "Archive headline", "permalink": "/r/Games/comments/abc/story/", "url": "https://publisher.example/story", "created_utc": 1700000000, "score": 8},
            {"title": "Older headline", "permalink": "/r/Games/comments/def/story/", "created_utc": 1600000000},
            {"title": "", "permalink": "/removed"},
        ]})
    monkeypatch.setattr("core.reddit_post_provider._reddit_get", get)
    provider = build_reddit_post_provider("arctic_shift")
    assert isinstance(provider, ArcticShiftProvider)
    request = RedditFetchRequest(subreddit="Games", sort="hot", limit=500, cache_key="reddit")
    result = provider.fetch_posts(request)
    assert calls[0][0] == "https://arctic-shift.photon-reddit.com/api/posts/search"
    assert calls[0][1]["params"] == {"subreddit": "Games", "limit": 100, "sort": "desc"}
    assert result.source_id == "arctic_shift"
    assert result.posts[0] == {"title": "Archive headline", "url": "https://www.reddit.com/r/Games/comments/abc/story/", "created_utc": 1700000000.0, "score": 8}
    assert len(result.posts) == 2


def test_arctic_shift_retirement_and_http_failure_do_not_try_other_sources(monkeypatch):
    from threading import Event
    calls = []
    def get(url, **kwargs):
        calls.append(url)
        return _StubResponse(status_code=429)
    monkeypatch.setattr("core.reddit_post_provider._reddit_get", get)
    retired = Event(); retired.set()
    provider = build_reddit_post_provider("arctic_shift")
    assert provider.fetch_posts(RedditFetchRequest("Games", "new", 25, "reddit", retired)).skip_reason == "shutdown"
    assert calls == []
    with pytest.raises(RedditProviderUnavailableError) as caught:
        provider.fetch_posts(RedditFetchRequest("Games", "new", 25, "reddit"))
    assert len(calls) == 1
    assert isinstance(caught.value.__cause__, RedditProviderHttpError) and caught.value.__cause__.status_code == 429


@pytest.mark.parametrize("failure", ["http_422", "timeout", "not_json"])
def test_arctic_shift_remote_failures_are_expected_unavailability_not_worker_faults(monkeypatch, failure):
    """The operator's run (7 Dec): Arctic Shift answered HTTP 422 for r/SubredditDrama (undocumented; its documented
    failure is a query timeout) and the provider's HttpError escaped the fetch task, so ThreadManager logged a CORE
    THREADING error with a traceback. A remote failure is the runtime's expected outcome (reservoir kept), as the chain
    providers report it; it is not a Reddit block."""
    import requests

    class _NotJson(_StubResponse):
        def json(self):
            raise requests.exceptions.JSONDecodeError("Expecting value", "<html>", 0)

    def get(url, **kwargs):
        if failure == "timeout":
            raise requests.exceptions.ReadTimeout("read timed out")
        return _StubResponse(status_code=422) if failure == "http_422" else _NotJson()

    monkeypatch.setattr("core.reddit_post_provider._reddit_get", get)
    with pytest.raises(RedditProviderUnavailableError) as caught:
        build_reddit_post_provider("arctic_shift").fetch_posts(RedditFetchRequest("SubredditDrama", "new", 25, "reddit"))
    assert caught.value.blocked is False and caught.value.attempted_sources == ("arctic_shift",)


def test_arctic_shift_code_fault_still_reports(monkeypatch):
    """Control: a fault in our own code is not dressed up as remote unavailability."""
    monkeypatch.setattr("core.reddit_post_provider._reddit_get", lambda url, **kwargs: _StubResponse({"data": []}))

    def broken(rows):
        raise TypeError("normalizer bug")

    monkeypatch.setattr("core.reddit_post_provider._normalize_archive_rows", broken)
    with pytest.raises(TypeError, match="normalizer bug"):
        build_reddit_post_provider("arctic_shift").fetch_posts(RedditFetchRequest("Games", "new", 25, "reddit"))


def test_build_reddit_post_provider_uses_configured_provider() -> None:
    rss_provider = build_reddit_post_provider("rss")
    pullpush_provider = build_reddit_post_provider("pullpush")
    json_provider = build_reddit_post_provider("public_json")
    html_provider = build_reddit_post_provider("html")

    assert type(rss_provider).__name__ == "FallbackRedditPostProvider"
    assert type(getattr(rss_provider, "primary")).__name__ == "RedditRssProvider"
    assert type(pullpush_provider).__name__ == "FallbackRedditPostProvider"
    assert type(getattr(pullpush_provider, "primary")).__name__ == "PullPushProvider"
    assert type(json_provider).__name__ == "FallbackRedditPostProvider"
    assert type(getattr(json_provider, "primary")).__name__ == "RedditPublicJsonProvider"
    assert type(html_provider).__name__ == "FallbackRedditPostProvider"
    assert type(getattr(html_provider, "primary")).__name__ == "RedditHtmlProvider"


def test_composite_provider_success_logs_no_warning(caplog: pytest.LogCaptureFixture) -> None:
    """Routine source start/success/promotion is diagnostic INFO, not a warning."""

    class SuccessfulPrimary:
        provider_id = "rss"

        def fetch_posts(self, request):  # noqa: ANN001
            return RedditProviderResult.with_posts(
                [{"title": "Fresh post", "url": "https://example.com/post"}],
                source_id=self.provider_id,
            )

    provider = FallbackRedditPostProvider(SuccessfulPrimary())
    request = RedditFetchRequest(
        subreddit="python",
        sort="hot",
        limit=25,
        cache_key="reddit",
        shutdown_event=None,
    )

    with caplog.at_level(logging.INFO, logger="core.reddit_post_provider"):
        result = provider.fetch_posts(request)

    assert result.posts
    provider_records = [record for record in caplog.records if record.name == "core.reddit_post_provider"]
    assert not [record for record in provider_records if record.levelno >= logging.WARNING]
    assert any("Provider source started" in record.getMessage() for record in provider_records)
    assert any("Provider source succeeded" in record.getMessage() for record in provider_records)


def test_rss_provider_maps_atom_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    atom_feed = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>Fresh post</title>
    <updated>2026-06-19T18:39:20+00:00</updated>
    <link rel="alternate" href="https://www.reddit.com/r/SubredditDrama/comments/abc/fresh_post/" />
  </entry>
</feed>
"""

    def _fake_get(url, headers=None, timeout=None, **_kwargs):  # noqa: ANN001
        calls.append({"url": url, "headers": dict(headers or {}), "timeout": timeout})
        return _StubResponse(content=atom_feed)

    monkeypatch.setattr("core.reddit_post_provider._acquire_widget_reddit_request_slot", lambda request, **kwargs: "acquired")
    monkeypatch.setattr("core.reddit_post_provider._reddit_get", _fake_get)

    provider = RedditRssProvider()
    result = provider.fetch_posts(
        RedditFetchRequest(
            subreddit="SubredditDrama",
            sort="hot",
            limit=10,
            cache_key="reddit",
            shutdown_event=None,
        )
    )

    assert len(calls) == 1
    assert calls[0]["url"] == "https://www.reddit.com/r/SubredditDrama/.rss"
    assert calls[0]["timeout"] == 10
    assert "application/atom+xml" in calls[0]["headers"]["Accept"]
    assert result.skip_reason is None
    assert result.posts == [
        {
            "title": "Fresh post",
            "url": "https://www.reddit.com/r/SubredditDrama/comments/abc/fresh_post/",
            "score": 0,
            "created_utc": float(datetime(2026, 6, 19, 18, 39, 20, tzinfo=timezone.utc).timestamp()),
        }
    ]


def test_html_provider_maps_standard_reddit_shreddit_posts(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    html_payload = b"""
<html><body>
  <shreddit-post
    post-title="Standard &amp; fresh"
    permalink="/r/python/comments/std123/standard_fresh/"
    score="1.2k"
    created-timestamp="2026-06-30T10:11:12+00:00">
  </shreddit-post>
</body></html>
"""

    def _fake_get(url, headers=None, timeout=None, **_kwargs):  # noqa: ANN001
        calls.append({"url": url, "headers": dict(headers or {}), "timeout": timeout})
        return _StubResponse(content=html_payload)

    monkeypatch.setattr("core.reddit_post_provider._acquire_widget_reddit_request_slot", lambda request, **kwargs: "acquired")
    monkeypatch.setattr("core.reddit_post_provider._reddit_get", _fake_get)

    provider = RedditHtmlProvider()
    result = provider.fetch_source(
        RedditFetchRequest(
            subreddit="python",
            sort="hot",
            limit=25,
            cache_key="reddit",
            shutdown_event=None,
        ),
        RedditHtmlProvider.SOURCE_WWW,
    )

    assert len(calls) == 1
    assert calls[0]["url"] == "https://www.reddit.com/r/python/"
    assert "text/html" in calls[0]["headers"]["Accept"]
    assert result.skip_reason is None
    assert result.posts == [
        {
            "title": "Standard & fresh",
            "url": "https://www.reddit.com/r/python/comments/std123/standard_fresh/",
            "score": 1200,
            "created_utc": float(datetime(2026, 6, 30, 10, 11, 12, tzinfo=timezone.utc).timestamp()),
        }
    ]


def test_html_provider_maps_old_reddit_listing(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    slot_calls = []
    old_payload = b"""
<html><body>
  <div class="thing id-t3_old123" data-permalink="/r/python/comments/old123/old_fresh/" data-score="42" data-timestamp="1710000200000">
    <p class="title">
      <a class="title may-blank" href="/r/python/comments/old123/old_fresh/">Old fresh</a>
    </p>
  </div>
</body></html>
"""

    def _fake_get(url, headers=None, timeout=None, **_kwargs):  # noqa: ANN001
        calls.append(url)
        return _StubResponse(content=old_payload)

    def _fake_slot(request, **kwargs):  # noqa: ANN001
        slot_calls.append(request.cache_key)
        return "acquired"

    monkeypatch.setattr("core.reddit_post_provider._acquire_widget_reddit_request_slot", _fake_slot)
    monkeypatch.setattr("core.reddit_post_provider._reddit_get", _fake_get)

    provider = RedditHtmlProvider()
    result = provider.fetch_posts(
        RedditFetchRequest(
            subreddit="python",
            sort="hot",
            limit=25,
            cache_key="reddit",
            shutdown_event=None,
        )
    )

    assert calls == ["https://old.reddit.com/r/python/"]
    assert slot_calls == ["reddit"]
    assert result.posts == [
        {
            "title": "Old fresh",
            "url": "https://old.reddit.com/r/python/comments/old123/old_fresh/",
            "score": 42,
            "created_utc": 1710000200.0,
        }
    ]


def test_composite_provider_classifies_blocked_chain_as_expected_unavailability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class BlockedPrimary:
        provider_id = "rss"

        def fetch_posts(self, request):  # noqa: ANN001
            raise RedditProviderHttpError(
                self.provider_id,
                request.subreddit,
                429,
                "https://www.reddit.com/r/python/.rss",
            )

    monkeypatch.setattr(
        "core.reddit_post_provider._acquire_widget_reddit_request_slot",
        lambda request, **kwargs: "acquired",
    )
    monkeypatch.setattr(
        "core.reddit_post_provider._reddit_get",
        lambda *args, **kwargs: _StubResponse(status_code=403),
    )

    provider = FallbackRedditPostProvider(BlockedPrimary())
    with pytest.raises(RedditProviderUnavailableError) as caught:
        provider.fetch_posts(
            RedditFetchRequest(
                subreddit="python",
                sort="hot",
                limit=25,
                cache_key="reddit",
                shutdown_event=None,
            )
        )

    assert caught.value.blocked is True
    assert caught.value.attempted_sources == (
        "rss",
        RedditHtmlProvider.SOURCE_OLD,
        RedditHtmlProvider.SOURCE_WWW,
    )
    assert "429" in str(caught.value)
    assert "403" in str(caught.value)

def test_composite_provider_tries_old_before_www_after_primary_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    html_payload = b"""
<html><body>
  <shreddit-post post-title="WWW fallback" permalink="/r/python/comments/www/www_fallback/" created-timestamp="1710000200"></shreddit-post>
</body></html>
"""

    class FailingPrimary:
        provider_id = "rss"

        def fetch_posts(self, request):  # noqa: ANN001
            raise RuntimeError("rss down")

    def _fake_get(url, headers=None, timeout=None, **_kwargs):  # noqa: ANN001
        calls.append(url)
        if "old.reddit.com" in url:
            return _StubResponse(content=b"<html><body>No posts here</body></html>")
        return _StubResponse(content=html_payload)

    monkeypatch.setattr(
        "core.reddit_post_provider._acquire_widget_reddit_request_slot",
        lambda request, **kwargs: "acquired",
    )
    monkeypatch.setattr("core.reddit_post_provider._reddit_get", _fake_get)

    provider = FallbackRedditPostProvider(FailingPrimary())
    result = provider.fetch_posts(
        RedditFetchRequest(
            subreddit="python",
            sort="hot",
            limit=25,
            cache_key="reddit",
            shutdown_event=None,
        )
    )

    assert calls == ["https://old.reddit.com/r/python/", "https://www.reddit.com/r/python/"]
    assert result.source_id == RedditHtmlProvider.SOURCE_WWW
    assert result.attempted_sources == ("rss", RedditHtmlProvider.SOURCE_OLD, RedditHtmlProvider.SOURCE_WWW)


def test_composite_provider_continues_when_old_html_only_has_filtered_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    old_payload = b"""
<html><body>
  <shreddit-post post-title="Daily Question Thread" permalink="/r/python/comments/old/daily_question_thread/" created-timestamp="1710000100"></shreddit-post>
</body></html>
"""
    www_payload = b"""
<html><body>
  <shreddit-post post-title="Current real post" permalink="/r/python/comments/www/current_real_post/" created-timestamp="1710000200"></shreddit-post>
</body></html>
"""

    class FailingPrimary:
        provider_id = "rss"

        def fetch_posts(self, request):  # noqa: ANN001
            raise RuntimeError("rss down")

    def _fake_get(url, headers=None, timeout=None, **_kwargs):  # noqa: ANN001
        calls.append(url)
        if "old.reddit.com" in url:
            return _StubResponse(content=old_payload)
        return _StubResponse(content=www_payload)

    monkeypatch.setattr(
        "core.reddit_post_provider._acquire_widget_reddit_request_slot",
        lambda request, **kwargs: "acquired",
    )
    monkeypatch.setattr("core.reddit_post_provider._reddit_get", _fake_get)

    provider = FallbackRedditPostProvider(FailingPrimary())
    result = provider.fetch_posts(
        RedditFetchRequest(
            subreddit="python",
            sort="hot",
            limit=25,
            cache_key="reddit",
            shutdown_event=None,
        )
    )

    assert calls == ["https://old.reddit.com/r/python/", "https://www.reddit.com/r/python/"]
    assert result.source_id == RedditHtmlProvider.SOURCE_WWW
    assert result.attempted_sources == ("rss", RedditHtmlProvider.SOURCE_OLD, RedditHtmlProvider.SOURCE_WWW)
    assert [post["title"] for post in result.posts or []] == ["Current real post"]


def test_composite_provider_uses_html_after_primary_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    html_payload = b"""
<html><body>
  <shreddit-post post-title="Fallback post" permalink="/r/python/comments/fb/fallback_post/" created-timestamp="1710000200"></shreddit-post>
</body></html>
"""

    class FailingPrimary:
        provider_id = "rss"

        def fetch_posts(self, request):  # noqa: ANN001
            raise RuntimeError("rss down")

    def _fake_get(url, headers=None, timeout=None, **_kwargs):  # noqa: ANN001
        calls.append(url)
        return _StubResponse(content=html_payload)

    monkeypatch.setattr("core.reddit_post_provider._acquire_widget_reddit_request_slot", lambda request, **kwargs: "acquired")
    monkeypatch.setattr("core.reddit_post_provider._reddit_get", _fake_get)

    provider = FallbackRedditPostProvider(FailingPrimary())
    result = provider.fetch_posts(
        RedditFetchRequest(
            subreddit="python",
            sort="hot",
            limit=25,
            cache_key="reddit",
            shutdown_event=None,
        )
    )

    assert calls == ["https://old.reddit.com/r/python/"]
    assert result.posts == [
        {
            "title": "Fallback post",
            "url": "https://old.reddit.com/r/python/comments/fb/fallback_post/",
            "score": 0,
            "created_utc": 1710000200.0,
        }
    ]


def test_composite_provider_promotes_successful_html_source_for_session(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    old_payload = (
        "<html><body>"
        + "".join(
            f'<shreddit-post post-title="Old wins {idx}" '
            f'permalink="/r/python/comments/old{idx}/old_wins_{idx}/" '
            f'created-timestamp="{1710000200 + idx}"></shreddit-post>'
            for idx in range(15)
        )
        + "</body></html>"
    ).encode("utf-8")

    class FailingPrimary:
        provider_id = "rss"

        def fetch_posts(self, request):  # noqa: ANN001
            calls.append("rss")
            raise RuntimeError("rss down")

    def _fake_get(url, headers=None, timeout=None, **_kwargs):  # noqa: ANN001
        calls.append(url)
        return _StubResponse(content=old_payload)

    monkeypatch.setattr("core.reddit_post_provider._acquire_widget_reddit_request_slot", lambda request, **kwargs: "acquired")
    monkeypatch.setattr("core.reddit_post_provider._reddit_get", _fake_get)

    provider = FallbackRedditPostProvider(FailingPrimary())
    request = RedditFetchRequest(
        subreddit="python",
        sort="hot",
        limit=25,
        cache_key="reddit",
        shutdown_event=None,
    )

    first = provider.fetch_posts(request)
    second = provider.fetch_posts(request)

    assert first.source_id == RedditHtmlProvider.SOURCE_OLD
    assert second.source_id == RedditHtmlProvider.SOURCE_OLD
    assert calls == [
        "rss",
        "https://old.reddit.com/r/python/",
        "https://old.reddit.com/r/python/",
    ]


def test_composite_provider_does_not_promote_sparse_html_rescue(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    old_payload = b"""
<html><body>
  <shreddit-post post-title="Sparse old rescue" permalink="/r/python/comments/old/sparse_old_rescue/" created-timestamp="1710000200"></shreddit-post>
  <shreddit-post post-title="Sparse old rescue 2" permalink="/r/python/comments/old2/sparse_old_rescue_2/" created-timestamp="1710000201"></shreddit-post>
</body></html>
"""

    class FailingPrimary:
        provider_id = "rss"

        def fetch_posts(self, request):  # noqa: ANN001
            calls.append("rss")
            raise RuntimeError("rss down")

    def _fake_get(url, headers=None, timeout=None, **_kwargs):  # noqa: ANN001
        calls.append(url)
        return _StubResponse(content=old_payload)

    monkeypatch.setattr("core.reddit_post_provider._acquire_widget_reddit_request_slot", lambda request, **kwargs: "acquired")
    monkeypatch.setattr("core.reddit_post_provider._reddit_get", _fake_get)

    provider = FallbackRedditPostProvider(FailingPrimary())
    request = RedditFetchRequest(
        subreddit="python",
        sort="hot",
        limit=25,
        cache_key="reddit",
        shutdown_event=None,
    )

    first = provider.fetch_posts(request)
    second = provider.fetch_posts(request)

    assert first.source_id == RedditHtmlProvider.SOURCE_OLD
    assert second.source_id == RedditHtmlProvider.SOURCE_OLD
    assert calls == [
        "rss",
        "https://old.reddit.com/r/python/",
        "rss",
        "https://old.reddit.com/r/python/",
    ]


def test_pullpush_provider_maps_submission_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def _fake_get(url, params=None, timeout=None, **_kwargs):  # noqa: ANN001
        calls.append({"url": url, "params": dict(params or {}), "timeout": timeout})
        return _StubResponse(
            {
                "data": [
                    {
                        "title": "Mapped post",
                        "permalink": "/r/python/comments/abc123/mapped_post/",
                        "score": 77,
                        "created_utc": 1710000000,
                    }
                ]
            }
        )

    monkeypatch.setattr("core.reddit_post_provider._reddit_get", _fake_get)
    provider = PullPushProvider()
    result = provider.fetch_posts(
        RedditFetchRequest(
            subreddit="python",
            sort="hot",
            limit=1,
            cache_key="reddit",
            shutdown_event=None,
        )
    )

    assert len(calls) == 1
    assert calls[0]["url"] == "https://api.pullpush.io/reddit/search/submission/"
    assert calls[0]["params"]["subreddit"] == "python"
    assert calls[0]["params"]["size"] == 5
    assert calls[0]["timeout"] == 10
    assert result.skip_reason is None
    assert result.posts == [
        {
            "title": "Mapped post",
            "url": "https://www.reddit.com/r/python/comments/abc123/mapped_post/",
            "score": 77,
            "created_utc": 1710000000.0,
        }
    ]


def test_pullpush_provider_filters_rows_missing_title_or_link(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "core.reddit_post_provider._reddit_get",
        lambda *args, **kwargs: _StubResponse(  # noqa: ANN001
            {
                "data": [
                    {"title": "", "permalink": "/r/python/comments/abc123/missing_title/"},
                    {"title": "Missing link"},
                    {"title": "Direct link", "url": "https://example.com/direct", "created_utc": 1710000001},
                ]
            }
        ),
    )

    provider = PullPushProvider()
    result = provider.fetch_posts(
        RedditFetchRequest(
            subreddit="python",
            sort="hot",
            limit=10,
            cache_key="reddit",
            shutdown_event=None,
        )
    )

    assert result.posts == [
        {
            "title": "Direct link",
            "url": "https://example.com/direct",
            "score": 0,
            "created_utc": 1710000001.0,
        }
    ]


def test_pullpush_provider_returns_empty_posts_for_empty_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "core.reddit_post_provider._reddit_get",
        lambda *args, **kwargs: _StubResponse({"data": []}),  # noqa: ANN001
    )

    provider = PullPushProvider()
    result = provider.fetch_posts(
        RedditFetchRequest(
            subreddit="python",
            sort="hot",
            limit=10,
            cache_key="reddit",
            shutdown_event=None,
        )
    )

    assert result.posts == []
    assert result.skip_reason is None


def test_pullpush_provider_surfaces_network_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(*args, **kwargs):  # noqa: ANN001
        raise RuntimeError("network down")

    monkeypatch.setattr("core.reddit_post_provider._reddit_get", _boom)

    provider = PullPushProvider()
    with pytest.raises(RuntimeError, match="network down"):
        provider.fetch_posts(
            RedditFetchRequest(
                subreddit="python",
                sort="hot",
                limit=10,
                cache_key="reddit",
                shutdown_event=None,
            )
        )


def test_pullpush_provider_uses_requested_limit_as_fetch_size(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def _fake_get(url, params=None, timeout=None, **_kwargs):  # noqa: ANN001
        calls.append(dict(params or {}))
        return _StubResponse(
            {
                "data": [
                    {
                        "title": "Recent post",
                        "permalink": "/r/python/comments/recent/recent_post/",
                        "score": 7,
                        "created_utc": 1710000200,
                    },
                ]
            }
        )

    monkeypatch.setattr("core.reddit_post_provider._reddit_get", _fake_get)

    provider = PullPushProvider()
    result = provider.fetch_posts(
        RedditFetchRequest(
            subreddit="python",
            sort="hot",
            limit=20,
            cache_key="reddit",
            shutdown_event=None,
        )
    )

    assert len(calls) == 1
    assert calls[0]["size"] == 20
    assert result.posts == [
        {
            "title": "Recent post",
            "url": "https://www.reddit.com/r/python/comments/recent/recent_post/",
            "score": 7,
            "created_utc": 1710000200.0,
        },
    ]


def test_pullpush_provider_dedupes_duplicate_rows_by_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "core.reddit_post_provider._reddit_get",
        lambda *args, **kwargs: _StubResponse(  # noqa: ANN001
            {
                "data": [
                    {
                        "title": "Duplicate",
                        "permalink": "/r/python/comments/dup/duplicate/",
                        "score": 2,
                        "created_utc": 1710000000,
                    },
                    {
                        "title": "Duplicate",
                        "permalink": "/r/python/comments/dup/duplicate/",
                        "score": 9,
                        "created_utc": 1710000000,
                    },
                ]
            }
        ),
    )

    provider = PullPushProvider()
    result = provider.fetch_posts(
        RedditFetchRequest(
            subreddit="python",
            sort="hot",
            limit=5,
            cache_key="reddit",
            shutdown_event=None,
        )
    )

    assert result.posts == [
        {
            "title": "Duplicate",
            "url": "https://www.reddit.com/r/python/comments/dup/duplicate/",
            "score": 9,
            "created_utc": 1710000000.0,
        }
    ]
