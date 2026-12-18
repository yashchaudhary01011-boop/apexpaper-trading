import asyncio
import os
import sys
from datetime import timedelta
from types import SimpleNamespace
import jwt
import pytest
from fastapi import HTTPException
from starlette.requests import Request

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import Settings, get_settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    decode_access_token_payload,
    hash_password,
    verify_password,
)
from app.core.rate_limit import DistributedRateLimiter, InMemoryRateLimiter, _client_ip
from app.apexpilot.code_sandbox import is_sandbox_execution_allowed, validate_python_strategy_ast
from app.api.deps import AUTH_COOKIE_NAME, CSRF_COOKIE_NAME, get_current_user, require_admin
from app.services.analytics import sanitize_csv_cell


def test_jwt_claims_and_rejection():
    tok = create_access_token("user-123", token_version=3)
    assert decode_access_token(tok) == "user-123"
    payload = decode_access_token_payload(tok)
    assert payload is not None
    assert payload["tv"] == 3
    assert payload["type"] == "access"
    assert "jti" in payload and "iat" in payload and "exp" in payload

    expired = create_access_token("user-123", expires_delta=timedelta(seconds=-10))
    assert decode_access_token(expired) is None

    settings = get_settings()
    forged = jwt.encode({"sub": "admin", "exp": payload["exp"], "type": "access"}, "wrong-secret-key", algorithm="HS256")
    assert decode_access_token(forged) is None

    unsigned = jwt.encode({"sub": "admin", "exp": payload["exp"]}, key="", algorithm="none")
    assert decode_access_token(unsigned) is None

    refresh_like = jwt.encode(
        {"sub": "user-123", "exp": payload["exp"], "type": "refresh"},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    assert decode_access_token(refresh_like) is None


def test_secret_key_fails_closed_non_local(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("SECRET_KEY", "dev-only-change-me-in-production-use-64-char-random-string")
    with pytest.raises(RuntimeError):
        get_settings()

    get_settings.cache_clear()
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "short-secret")
    with pytest.raises(RuntimeError):
        get_settings()

    get_settings.cache_clear()
    monkeypatch.setenv("ENVIRONMENT", "development")
    s = get_settings()
    assert isinstance(s, Settings)
    assert s.DEBUG is False
    get_settings.cache_clear()


def test_password_hashing_and_verification():
    hashed = hash_password("StrongPass123!")
    assert hashed != "StrongPass123!"
    assert verify_password("StrongPass123!", hashed) is True
    assert verify_password("WrongPass", hashed) is False


def test_code_sandbox_ast_and_production_gate(monkeypatch):
    bad_payloads = [
        "import os\ndef generate_signal(ctx):\n    return None, ''",
        "def generate_signal(ctx):\n    return '{0.__class__}'.format(ctx), ''",
        "def generate_signal(ctx):\n    return ctx.format_map({}), ''",
        "def generate_signal(ctx):\n    return ctx.gi_frame, ''",
        "def generate_signal(ctx):\n    return open('/etc/passwd').read(), ''",
        "def generate_signal(ctx):\n    return eval('1+1'), ''",
        "def generate_signal(ctx):\n    return ().__class__.__bases__, ''",
    ]
    for code in bad_payloads:
        res = validate_python_strategy_ast(code)
        assert res["valid"] is False, f"Expected AST rejection for: {code}"

    deep_code = "def generate_signal(ctx):\n    x = " + "(" * 1500 + "1" + ")" * 1500 + "\n    return None, ''"
    assert validate_python_strategy_ast(deep_code)["valid"] is False

    good_code = (
        "def generate_signal(ctx):\n"
        "    if ctx['close'] > ta.sma(20):\n"
        "        return 'BUY', 'Above SMA20'\n"
        "    return None, 'Hold'\n"
    )
    assert validate_python_strategy_ast(good_code)["valid"] is True

    # Production without SANDBOX_RUNNER_URL must fail closed
    get_settings.cache_clear()
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "x" * 48)
    monkeypatch.setenv("SANDBOX_RUNNER_URL", "")
    monkeypatch.setenv("ALLOW_LOCAL_INPROCESS_SANDBOX", "false")
    allowed, reason = is_sandbox_execution_allowed()
    assert allowed is False
    assert "SANDBOX_RUNNER_URL" in reason

    # Production with SANDBOX_RUNNER_URL configured is allowed
    get_settings.cache_clear()
    monkeypatch.setenv("SANDBOX_RUNNER_URL", "http://sandbox-runner:8090")
    allowed2, _ = is_sandbox_execution_allowed()
    assert allowed2 is True
    get_settings.cache_clear()


def test_rate_limiter_proxy_spoof_and_distributed_fallback(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("REDIS_URL", "")
    scope = {
        "type": "http",
        "headers": [(b"x-forwarded-for", b"1.2.3.4, 198.51.100.77")],
        "client": ("10.0.0.1", 12345),
    }
    req = Request(scope)
    assert _client_ip(req) == "198.51.100.77"

    async def _run():
        limiter = DistributedRateLimiter(max_requests=2, window_seconds=60)
        await limiter.check_async("k1")
        await limiter.check_async("k1")
        with pytest.raises(HTTPException) as exc_info:
            await limiter.check_async("k1")
        assert exc_info.value.status_code == 429

    asyncio.run(_run())
    get_settings.cache_clear()


def test_csv_formula_injection_neutralization():
    assert sanitize_csv_cell("=CMD|' /C calc'!A0") == "'=CMD|' /C calc'!A0"
    assert sanitize_csv_cell("+SUM(A1:A2)") == "'+SUM(A1:A2)"
    assert sanitize_csv_cell("-2+3") == "'-2+3"
    assert sanitize_csv_cell("@SUM(1+1)") == "'@SUM(1+1)"
    assert sanitize_csv_cell("\t=1+1") == "'\t=1+1"
    assert sanitize_csv_cell("\r=1+1") == "'\r=1+1"
    # Legitimate numbers and normal strings remain untouched
    assert sanitize_csv_cell(-125.5) == -125.5
    assert sanitize_csv_cell(42) == 42
    assert sanitize_csv_cell("BTC-USD") == "BTC-USD"


class _FakeScalarResult:
    def __init__(self, obj):
        self._obj = obj

    def scalar_one_or_none(self):
        return self._obj


class _FakeDB:
    def __init__(self, user_obj):
        self._user_obj = user_obj

    async def execute(self, *_args, **_kwargs):
        return _FakeScalarResult(self._user_obj)


def test_cookie_csrf_and_token_version_revocation():
    user = SimpleNamespace(id="u-1", is_active=True, beta_status="APPROVED", token_version=2, is_admin=False, role="USER")
    db = _FakeDB(user)

    async def _run():
        # Stale token_version=1 must be rejected
        stale_tok = create_access_token("u-1", token_version=1)
        get_req = Request(
            {
                "type": "http",
                "method": "GET",
                "headers": [(b"cookie", f"{AUTH_COOKIE_NAME}={stale_tok}".encode())],
            }
        )
        with pytest.raises(HTTPException) as exc1:
            await get_current_user(get_req, credentials=None, db=db)
        assert exc1.value.status_code == 401

        # Valid token_version=2 via cookie works on GET
        valid_tok = create_access_token("u-1", token_version=2)
        get_ok_req = Request(
            {
                "type": "http",
                "method": "GET",
                "headers": [(b"cookie", f"{AUTH_COOKIE_NAME}={valid_tok}".encode())],
            }
        )
        authed = await get_current_user(get_ok_req, credentials=None, db=db)
        assert authed.id == "u-1"

        # Cookie-authenticated POST without matching X-CSRF-Token must fail with 403
        post_no_csrf = Request(
            {
                "type": "http",
                "method": "POST",
                "headers": [(b"cookie", f"{AUTH_COOKIE_NAME}={valid_tok}; {CSRF_COOKIE_NAME}=abc123".encode())],
            }
        )
        with pytest.raises(HTTPException) as exc2:
            await get_current_user(post_no_csrf, credentials=None, db=db)
        assert exc2.value.status_code == 403

        # Cookie-authenticated POST with matching X-CSRF-Token succeeds
        post_with_csrf = Request(
            {
                "type": "http",
                "method": "POST",
                "headers": [
                    (b"cookie", f"{AUTH_COOKIE_NAME}={valid_tok}; {CSRF_COOKIE_NAME}=abc123".encode()),
                    (b"x-csrf-token", b"abc123"),
                ],
            }
        )
        authed2 = await get_current_user(post_with_csrf, credentials=None, db=db)
        assert authed2.id == "u-1"

        # Ordinary user cannot pass require_admin
        with pytest.raises(HTTPException) as exc3:
            await require_admin(authed2)
        assert exc3.value.status_code == 403

    asyncio.run(_run())
