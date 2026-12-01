"""The client: no Django needed, nothing secret printed or put into errors."""

import logging
from urllib.parse import parse_qsl, unquote, urlsplit

import pytest
import requests

from novapost import APIRequestError, InvalidAPIKeyError, JWTError, NovaPostClient, __version__

from .conftest import KEY, STAGE


def test_the_package_imports_without_django():
    import subprocess
    import sys

    code = "import sys; sys.modules['django'] = None; import novapost; print(novapost.NovaPostClient.__name__)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "NovaPostClient"


def test_a_jwt_request_prints_nothing_and_logs_no_secret(jwt, capsys, caplog):
    caplog.set_level(logging.DEBUG, logger="novapost")
    client = NovaPostClient(api_key=KEY)

    client.create_jwt_token()

    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""
    assert KEY not in caplog.text and "jwt-token-value" not in caplog.text
    assert client._jwt_token == "jwt-token-value"


def test_a_failed_jwt_request_keeps_the_key_out_of_the_error(no_real_http):
    # requests puts the URL, with the key in the query, into its exception text
    no_real_http.get(f"{STAGE}/clients/authorization", body=requests.ConnectionError(f"failed: ?apiKey={KEY}"))

    with pytest.raises(JWTError) as error:
        NovaPostClient(api_key=KEY).create_jwt_token()

    assert KEY not in str(error.value)


def test_an_api_error_echoing_the_key_is_redacted(jwt):
    jwt.get(f"{STAGE}/divisions", status=500, body=f"bad key {KEY}")

    with pytest.raises(APIRequestError) as error:
        NovaPostClient(api_key=KEY).list_divisions(limit=1)

    assert KEY not in str(error.value) and "***" in str(error.value)


def test_the_repr_hides_the_key():
    assert KEY not in repr(NovaPostClient(api_key=KEY))


def test_divisions_keep_the_brackets_and_cap_the_limit(jwt):
    jwt.get(f"{STAGE}/divisions", json={"items": []})

    NovaPostClient(api_key=KEY).list_divisions(country_codes=["UA"], statuses=["Working"], limit=500, page=2)

    sent = jwt.calls[-1].request
    url = unquote(sent.url)  # requests percent-encodes the brackets; the API accepts both
    assert "countryCodes[]=UA" in url and "statuses[]=Working" in url
    query = dict(parse_qsl(urlsplit(sent.url).query))
    assert query["limit"] == "101" and query["page"] == "2"
    assert sent.headers["Authorization"] == "jwt-token-value"


def test_the_user_agent_names_this_version(jwt):
    NovaPostClient(api_key=KEY).create_jwt_token()

    assert jwt.calls[0].request.headers["User-Agent"] == f"NovaPost-Python-SDK/{__version__}"


def test_from_env_needs_a_key(monkeypatch):
    monkeypatch.delenv("NOVAPOST_API_KEY")

    with pytest.raises(InvalidAPIKeyError):
        NovaPostClient.from_env(mode="sandbox")


def test_live_mode_uses_the_live_key_and_url(monkeypatch):
    monkeypatch.setenv("NOVAPOST_LIVE_API_KEY", "live-key")

    client = NovaPostClient.from_env(mode="live")

    assert client.api_key == "live-key" and client.base_url == "https://api.novapost.com/v.1.0"


def test_an_unknown_mode_is_refused():
    with pytest.raises(ValueError):
        NovaPostClient(api_key=KEY, mode="production")
