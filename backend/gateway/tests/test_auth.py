"""Tests for Auth endpoints: signup, login, refresh, /me, /me update."""
import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

# ─── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def mock_pool():
    """Return a mock asyncpg pool that returns predictable data."""
    conn = MagicMock()
    conn.__aenter__ = AsyncMock(return_value=conn)
    conn.__aexit__ = AsyncMock(return_value=False)
    pool = MagicMock()
    pool.acquire = MagicMock(return_value=conn)
    return pool, conn


def _make_access_token(tenant_id: str = None, email: str = "user@example.com") -> str:
    from datetime import datetime, timedelta, timezone
    from jose import jwt
    from app.config import settings
    payload = {
        "sub": str(uuid.uuid4()),
        "tenant_id": tenant_id or str(uuid.uuid4()),
        "email": email,
        "type": "access",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


@pytest.fixture
def client(mock_pool):
    pool, conn = mock_pool
    from app.main import app
    with patch("app.auth.get_pool", AsyncMock(return_value=pool)):
        with patch("httpx.AsyncClient", MagicMock()):
            yield TestClient(app), conn


# ─── /auth/signup ──────────────────────────────────────────────────────────────

class TestSignup:
    def test_signup_success(self, client):
        c, conn = client
        conn.fetchval = AsyncMock(return_value=None)  # no existing user
        conn.transaction = MagicMock(return_value=MagicMock(
            __aenter__=AsyncMock(), __aexit__=AsyncMock(return_value=False)
        ))
        conn.execute = AsyncMock()

        resp = c.post("/auth/signup", json={
            "name": "Acme Corp",
            "email": "test@example.com",
            "password": "securepassword"
        })
        assert resp.status_code == 201
        body = resp.json()
        assert "access_token" in body
        assert "refresh_token" in body
        assert body["token_type"] == "bearer"

    def test_signup_duplicate_email(self, client):
        c, conn = client
        conn.fetchval = AsyncMock(return_value=str(uuid.uuid4()))  # user already exists

        resp = c.post("/auth/signup", json={
            "name": "Acme Corp",
            "email": "dup@example.com",
            "password": "securepassword"
        })
        assert resp.status_code == 400
        assert "already registered" in resp.json()["detail"].lower()

    def test_signup_missing_fields(self, client):
        c, conn = client
        resp = c.post("/auth/signup", json={"email": "x@x.com"})
        assert resp.status_code == 422


# ─── /auth/login ──────────────────────────────────────────────────────────────

class TestLogin:
    def test_login_success(self, client):
        c, conn = client
        from passlib.context import CryptContext
        pwd = CryptContext(schemes=["bcrypt"], deprecated="auto").hash("secret123")
        user_id = str(uuid.uuid4())
        tenant_id = str(uuid.uuid4())
        conn.fetchrow = AsyncMock(return_value={
            "id": uuid.UUID(user_id),
            "tenant_id": uuid.UUID(tenant_id),
            "email": "user@example.com",
            "password_hash": pwd,
        })

        resp = c.post("/auth/login", json={"email": "user@example.com", "password": "secret123"})
        assert resp.status_code == 200
        assert "access_token" in resp.json()

    def test_login_wrong_password(self, client):
        c, conn = client
        from passlib.context import CryptContext
        pwd = CryptContext(schemes=["bcrypt"], deprecated="auto").hash("correct")
        conn.fetchrow = AsyncMock(return_value={
            "id": uuid.UUID(str(uuid.uuid4())),
            "tenant_id": uuid.UUID(str(uuid.uuid4())),
            "email": "user@example.com",
            "password_hash": pwd,
        })

        resp = c.post("/auth/login", json={"email": "user@example.com", "password": "wrong"})
        assert resp.status_code == 401

    def test_login_nonexistent_user(self, client):
        c, conn = client
        conn.fetchrow = AsyncMock(return_value=None)

        resp = c.post("/auth/login", json={"email": "nobody@example.com", "password": "x"})
        assert resp.status_code == 401


# ─── /auth/refresh ────────────────────────────────────────────────────────────

class TestRefresh:
    def _make_refresh_token(self) -> str:
        from datetime import datetime, timedelta, timezone
        from jose import jwt
        from app.config import settings
        payload = {
            "sub": str(uuid.uuid4()),
            "tenant_id": str(uuid.uuid4()),
            "email": "user@example.com",
            "type": "refresh",
            "exp": datetime.now(timezone.utc) + timedelta(days=7),
        }
        return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

    def test_refresh_valid_token(self, client):
        c, conn = client
        token = self._make_refresh_token()
        resp = c.post("/auth/refresh", json={"refresh_token": token})
        assert resp.status_code == 200
        assert "access_token" in resp.json()

    def test_refresh_invalid_token(self, client):
        c, conn = client
        resp = c.post("/auth/refresh", json={"refresh_token": "bogus.token.here"})
        assert resp.status_code == 401

    def test_refresh_access_token_rejected(self, client):
        """Access tokens must not be accepted as refresh tokens."""
        c, conn = client
        from datetime import datetime, timedelta, timezone
        from jose import jwt
        from app.config import settings
        payload = {
            "sub": str(uuid.uuid4()),
            "tenant_id": str(uuid.uuid4()),
            "type": "access",
            "exp": datetime.now(timezone.utc) + timedelta(days=7),
        }
        token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
        resp = c.post("/auth/refresh", json={"refresh_token": token})
        assert resp.status_code == 401


# ─── /auth/me ─────────────────────────────────────────────────────────────────

class TestGetMe:
    def test_get_me_unauthenticated(self, client):
        c, conn = client
        resp = c.get("/auth/me")
        assert resp.status_code == 403

    def test_get_me_success(self, client):
        c, conn = client
        token = _make_access_token()
        user_id = str(uuid.uuid4())
        tenant_id = str(uuid.uuid4())
        conn.fetchrow = AsyncMock(side_effect=[
            {
                "id": uuid.UUID(user_id),
                "tenant_id": uuid.UUID(tenant_id),
                "email": "user@example.com",
                "google_id": None,
                "avatar_url": None,
                "created_at": __import__("datetime").datetime(2024, 1, 1),
            },
            {
                "name": "Test Org",
                "plan": "free",
            }
        ])

        resp = c.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["email"] == "user@example.com"
        assert data["tenant_plan"] == "free"

