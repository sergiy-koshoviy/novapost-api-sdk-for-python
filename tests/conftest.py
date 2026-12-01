import pytest
import responses

KEY = "test-key-0123456789abcdef0123456789abcdef"  # fake, never a real key
STAGE = "https://api-stage.novapost.com/v.1.0"


@pytest.fixture(autouse=True)
def no_real_http():
    """Every test runs with HTTP mocked: an unregistered URL fails the test."""
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


@pytest.fixture(autouse=True)
def env_key(monkeypatch):
    monkeypatch.setenv("NOVAPOST_API_KEY", KEY)
    monkeypatch.delenv("NOVAPOST_SANDBOX_API_KEY", raising=False)
    monkeypatch.delenv("NOVAPOST_LIVE_API_KEY", raising=False)
    monkeypatch.setenv("NOVAPOST_PAGE_DELAY_SECONDS", "0")


@pytest.fixture
def jwt(no_real_http):
    no_real_http.get(f"{STAGE}/clients/authorization", json={"jwt": "jwt-token-value", "expires_in": 3600})
    return no_real_http


@pytest.fixture(autouse=True)
def clear_cache():
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()
