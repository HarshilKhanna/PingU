"""Billing router — Razorpay Payment Links integration for plan upgrades."""
import logging
import uuid

import razorpay
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.auth import get_current_user
from app.config import settings
from app.database import get_pool

logger = logging.getLogger("billing")

router = APIRouter()

# ─── Plan definitions ─────────────────────────────────────────────────────────

PLANS = {
    "free": {
        "name": "Free",
        "price_inr": 0,
        "price_paise": 0,
        "features": [
            "3 monitors",
            "5-minute check interval",
            "1 region",
            "Email alerts",
            "7-day incident history",
        ],
        "highlight": False,
    },
    "standard": {
        "name": "Standard",
        "price_inr": 1,
        "price_paise": 100,  # ₹1 in paise
        "features": [
            "10 monitors",
            "1-minute check interval",
            "3 regions",
            "Email + Webhook alerts",
            "30-day incident history",
            "Latency analytics",
        ],
        "highlight": True,  # most popular
    },
    "pro": {
        "name": "Pro",
        "price_inr": 1,
        "price_paise": 100,  # ₹1 in paise (test mode)
        "features": [
            "Unlimited monitors",
            "30-second check interval",
            "All global regions",
            "Email + Webhook + Slack alerts",
            "Unlimited incident history",
            "Advanced analytics",
            "Priority support",
        ],
        "highlight": False,
    },
}


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _razorpay_client() -> razorpay.Client:
    if not settings.RAZORPAY_KEY_ID or not settings.RAZORPAY_KEY_SECRET:
        raise HTTPException(status_code=503, detail="Razorpay is not configured on this server.")
    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


# ─── Routes ───────────────────────────────────────────────────────────────────

@router.get("/plans")
async def list_plans():
    """Return all plan definitions for the frontend to render."""
    return [
        {"id": plan_id, **{k: v for k, v in plan.items() if k != "price_paise"}}
        for plan_id, plan in PLANS.items()
    ]


@router.get("/status")
async def billing_status(user: dict = Depends(get_current_user)):
    """Return the current plan for the authenticated tenant."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT plan FROM tenants WHERE id = $1",
            uuid.UUID(user["tenant_id"]),
        )
    if not row:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return {"plan": row["plan"]}


class CheckoutRequest(BaseModel):
    plan: str  # "standard" | "pro"


@router.post("/checkout")
async def create_checkout(req: CheckoutRequest, user: dict = Depends(get_current_user)):
    """Create a Razorpay Order and return the order details for Standard Checkout."""
    if req.plan not in ("standard", "pro"):
        raise HTTPException(status_code=400, detail="Invalid plan. Choose 'standard' or 'pro'.")

    plan = PLANS[req.plan]
    client = _razorpay_client()

    try:
        # Create Razorpay Order
        order = client.order.create({
            "amount": plan["price_paise"],
            "currency": "INR",
            "receipt": f"receipt_{uuid.uuid4().hex[:8]}",
            "notes": {
                "tenant_id": user["tenant_id"],
                "plan": req.plan,
            }
        })
    except Exception as exc:
        logger.error("Razorpay order creation failed: %s", exc)
        raise HTTPException(status_code=502, detail="Failed to create Razorpay order") from exc

    return {
        "order_id": order["id"],
        "amount": plan["price_paise"],
        "currency": "INR",
        "key_id": settings.RAZORPAY_KEY_ID, # Frontend needs this to initialize checkout
        "plan_name": plan["name"],
        "customer_email": user["email"]
    }

class VerifyPaymentRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    plan: str

@router.post("/verify")
async def verify_payment(req: VerifyPaymentRequest, user: dict = Depends(get_current_user)):
    """Verify the Razorpay payment signature and upgrade the plan."""
    if req.plan not in PLANS:
        raise HTTPException(status_code=400, detail="Invalid plan.")

    client = _razorpay_client()
    try:
        # verify_payment_signature throws an exception if signature is invalid
        client.utility.verify_payment_signature({
            'razorpay_order_id': req.razorpay_order_id,
            'razorpay_payment_id': req.razorpay_payment_id,
            'razorpay_signature': req.razorpay_signature
        })
    except razorpay.errors.SignatureVerificationError:
        logger.warning("Invalid payment signature for order %s", req.razorpay_order_id)
        raise HTTPException(status_code=400, detail="Invalid payment signature")
    
    # Signature is valid, upgrade the plan
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE tenants SET plan = $1 WHERE id = $2",
            req.plan, uuid.UUID(user["tenant_id"]),
        )
    logger.info("Upgraded tenant %s to plan %s via Standard Checkout", user["tenant_id"], req.plan)
    return {"status": "success", "plan": req.plan}


@router.post("/activate")
async def activate_plan(req: CheckoutRequest, user: dict = Depends(get_current_user)):
    """
    Directly activate a plan. Used for:
    - Downgrading to Free (no payment needed)
    - After successful payment, the success page calls this to confirm upgrade
    """
    if req.plan not in PLANS:
        raise HTTPException(status_code=400, detail="Invalid plan.")

    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE tenants SET plan = $1 WHERE id = $2",
            req.plan, uuid.UUID(user["tenant_id"]),
        )
    logger.info("Activated plan %s for tenant %s", req.plan, user["tenant_id"])
    return {"plan": req.plan}
