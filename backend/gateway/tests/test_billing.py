"""Tests for Billing endpoints: plans, status, checkout, verify, activate."""
import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
import hmac
import hashlib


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
def mock_pool():
    conn = MagicMock()
    conn.__aenter__ = AsyncMock(return_value=conn)
    conn.__aexit__ = AsyncMock(return_value=False)
    pool = MagicMock()
    pool.acquire = MagicMock(return_value=conn)
    return pool, conn


@pytest.fixture
def client(mock_pool):
    pool, conn = mock_pool
    from app.main import app
    with patch("app.billing.get_pool", AsyncMock(return_value=pool)):
        with patch("app.auth.get_pool", AsyncMock(return_value=pool)):
            with patch("httpx.AsyncClient", MagicMock()):
                yield TestClient(app), conn


# ─── /billing/plans ───────────────────────────────────────────────────────────

class TestListPlans:
    def test_returns_three_plans(self, client):
        c, conn = client
        resp = c.get("/billing/plans")
        assert resp.status_code == 200
        plans = resp.json()
        assert len(plans) == 3
        plan_ids = {p["id"] for p in plans}
        assert plan_ids == {"free", "standard", "pro"}

    def test_plans_have_expected_fields(self, client):
        c, conn = client
        resp = c.get("/billing/plans")
        for plan in resp.json():
            assert "name" in plan
            assert "price_inr" in plan
            assert "features" in plan
            assert "highlight" in plan
            # price_paise must NOT be exposed to frontend
            assert "price_paise" not in plan

    def test_standard_is_highlighted(self, client):
        c, conn = client
        resp = c.get("/billing/plans")
        standard = next(p for p in resp.json() if p["id"] == "standard")
        assert standard["highlight"] is True

    def test_free_plan_has_zero_price(self, client):
        c, conn = client
        resp = c.get("/billing/plans")
        free = next(p for p in resp.json() if p["id"] == "free")
        assert free["price_inr"] == 0


# ─── /billing/status ──────────────────────────────────────────────────────────

class TestBillingStatus:
    def test_returns_current_plan(self, client):
        c, conn = client
        token = _make_access_token()
        conn.fetchrow = AsyncMock(return_value={"plan": "standard"})

        resp = c.get("/billing/status", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert resp.json()["plan"] == "standard"

    def test_unauthenticated_rejected(self, client):
        c, conn = client
        resp = c.get("/billing/status")
        assert resp.status_code == 403

    def test_tenant_not_found(self, client):
        c, conn = client
        token = _make_access_token()
        conn.fetchrow = AsyncMock(return_value=None)

        resp = c.get("/billing/status", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 404


# ─── /billing/checkout ────────────────────────────────────────────────────────

class TestCheckout:
    def test_invalid_plan_rejected(self, client):
        c, conn = client
        token = _make_access_token()

        resp = c.post("/billing/checkout",
                      json={"plan": "enterprise"},
                      headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 400

    def test_free_plan_rejected(self, client):
        c, conn = client
        token = _make_access_token()

        resp = c.post("/billing/checkout",
                      json={"plan": "free"},
                      headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 400

    def test_razorpay_not_configured_503(self, client):
        c, conn = client
        token = _make_access_token()
        with patch("app.billing.settings") as mock_settings:
            mock_settings.RAZORPAY_KEY_ID = ""
            mock_settings.RAZORPAY_KEY_SECRET = ""
            resp = c.post("/billing/checkout",
                          json={"plan": "standard"},
                          headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 503

    def test_checkout_success(self, client):
        c, conn = client
        token = _make_access_token()
        mock_razorpay = MagicMock()
        mock_razorpay.order.create.return_value = {
            "id": "order_test123",
            "amount": 100,
            "currency": "INR",
        }
        with patch("app.billing.settings") as mock_settings:
            mock_settings.RAZORPAY_KEY_ID = "rzp_test_key"
            mock_settings.RAZORPAY_KEY_SECRET = "rzp_test_secret"
            with patch("razorpay.Client", return_value=mock_razorpay):
                resp = c.post("/billing/checkout",
                              json={"plan": "standard"},
                              headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        data = resp.json()
        assert "order_id" in data
        assert data["order_id"] == "order_test123"
        assert data["currency"] == "INR"


# ─── /billing/verify ──────────────────────────────────────────────────────────

class TestVerifyPayment:
    def _make_signature(self, order_id: str, payment_id: str, secret: str) -> str:
        msg = f"{order_id}|{payment_id}"
        return hmac.new(secret.encode(), msg.encode(), hashlib.sha256).hexdigest()

    def test_valid_signature_upgrades_plan(self, client):
        c, conn = client
        token = _make_access_token()
        conn.execute = AsyncMock()
        order_id = "order_abc"
        payment_id = "pay_xyz"
        secret = "rzp_test_secret"
        sig = self._make_signature(order_id, payment_id, secret)

        mock_razorpay = MagicMock()
        mock_razorpay.utility.verify_payment_signature = MagicMock()  # does not raise

        with patch("app.billing.settings") as mock_settings:
            mock_settings.RAZORPAY_KEY_ID = "rzp_test_key"
            mock_settings.RAZORPAY_KEY_SECRET = secret
            with patch("razorpay.Client", return_value=mock_razorpay):
                resp = c.post("/billing/verify", json={
                    "razorpay_order_id": order_id,
                    "razorpay_payment_id": payment_id,
                    "razorpay_signature": sig,
                    "plan": "pro",
                }, headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert resp.json()["plan"] == "pro"

    def test_invalid_signature_rejected(self, client):
        c, conn = client
        token = _make_access_token()
        import razorpay.errors
        mock_razorpay = MagicMock()
        mock_razorpay.utility.verify_payment_signature.side_effect = \
            razorpay.errors.SignatureVerificationError("bad sig", "")

        with patch("app.billing.settings") as mock_settings:
            mock_settings.RAZORPAY_KEY_ID = "rzp_test_key"
            mock_settings.RAZORPAY_KEY_SECRET = "secret"
            with patch("razorpay.Client", return_value=mock_razorpay):
                resp = c.post("/billing/verify", json={
                    "razorpay_order_id": "order_x",
                    "razorpay_payment_id": "pay_y",
                    "razorpay_signature": "tampered",
                    "plan": "pro",
                }, headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 400
        assert "signature" in resp.json()["detail"].lower()


# ─── /billing/activate ────────────────────────────────────────────────────────

class TestActivate:
    def test_activate_free_downgrade(self, client):
        c, conn = client
        token = _make_access_token()
        conn.execute = AsyncMock()

        resp = c.post("/billing/activate",
                      json={"plan": "free"},
                      headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert resp.json()["plan"] == "free"

    def test_activate_invalid_plan(self, client):
        c, conn = client
        token = _make_access_token()

        resp = c.post("/billing/activate",
                      json={"plan": "godmode"},
                      headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 400

