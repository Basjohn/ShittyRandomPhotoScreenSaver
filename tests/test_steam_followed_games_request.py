"""Which games an account follows: one bounded, read-only request. No live Steam request is made by tests."""
from __future__ import annotations

import json
import urllib.error
from io import BytesIO

import pytest

from core.steam.backend import build_endpoint
from core.steam.games_followed_source import fetch_followed_appids, normalize_followed_appids
from core.steam.models import SteamSourceId

_ID = "76561197960265728"  # Public, fake/fixture SteamID64, never an account credential.


class _Response:
    status = 200

    def __init__(self, body):
        self.data = BytesIO(json.dumps(body).encode("utf-8"))

    def read(self, n=-1):
        return self.data.read(n)


def test_followed_endpoint_is_narrow_read_only_and_redacts_identity():
    endpoint = build_endpoint(SteamSourceId.GAMES_FOLLOWED, steamid=_ID)
    assert endpoint.url == "https://api.steampowered.com/IStoreService/GetGamesFollowed/v1/"
    assert endpoint.params == {"steamid": _ID}
    assert endpoint.requires_user_key is False
    assert "key" not in endpoint.params
    assert _ID not in endpoint.redacted_url()
    for invalid in (None, "", "abc", "7656119", "7656119796026572x"):
        with pytest.raises(ValueError):
            build_endpoint(SteamSourceId.GAMES_FOLLOWED, steamid=invalid)


def test_the_followed_games_are_one_bounded_call():
    requests = []

    def opener(request, timeout):
        requests.append((request.full_url, timeout, request.get_method()))
        return _Response({"response": {"appids": [10, 11, 12]}})

    assert fetch_followed_appids(_ID, opener=opener) == ("confirmed_nonempty", (10, 11, 12))
    assert len(requests) == 1 and requests[0][2] == "GET"
    assert requests[0][0].startswith("https://api.steampowered.com/IStoreService/")
    assert requests[0][1] <= 12.0


def test_a_true_empty_answer_is_told_from_a_failure_and_from_nonsense():
    assert fetch_followed_appids(_ID, opener=lambda *_: _Response({"response": {"appids": []}})) == ("confirmed_empty", ())
    assert fetch_followed_appids(_ID, opener=lambda *_: _Response({"response": {}})) == ("invalid_response", None)
    assert fetch_followed_appids(_ID, opener=lambda *_: _Response({"response": {"appids": ""}})) == ("invalid_response", None)
    for code, status in ((401, "private"), (403, "unauthorized"), (429, "rate_limited")):
        def denied(request, _timeout):
            raise urllib.error.HTTPError(request.full_url, code, "denied", {}, None)
        assert fetch_followed_appids(_ID, opener=denied) == (status, None)


def test_followed_payload_rejects_malformed_or_unbounded_app_lists():
    assert normalize_followed_appids({"response": {"appids": [1, 2]}}) == (1, 2)
    for appids in ([1, 1], [True], [-1], [0], [2**32], [1.5], ["2"], list(range(1, 4098))):
        assert normalize_followed_appids({"response": {"appids": appids}}) is None
