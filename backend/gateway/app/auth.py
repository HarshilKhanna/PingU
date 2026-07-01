"""JWT authentication — signup, login, refresh, and dependency."""
import uuid
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel

from app.config import settings
from app.database import get_pool

router = APIRouter()
security = HTTPBearer(auto_error=True)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ─── Pydantic schemas ─────────────────────────────────────────────

class SignupRequest(BaseModel):
    name: str          # tenant / org name
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class GoogleAuthRequest(BaseModel):
    code: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class UpdateProfileRequest(BaseModel):
    tenant_name: str


# ─── Token helpers ────────────────────────────────────────────────

def _make_access_token(payload: dict) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({**payload, "exp": exp, "type": "access"},
                      settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def _make_refresh_token(payload: dict) -> str:
    exp = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    return jwt.encode({**payload, "exp": exp, "type": "refresh"},
                      settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def _decode(token: str, expected_type: str) -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET,
                             algorithms=[settings.JWT_ALGORITHM])
        if payload.get("type") != expected_type:
            raise HTTPException(status_code=401, detail="Invalid token type")
        return payload
    except JWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc


# ─── FastAPI dependency ───────────────────────────────────────────

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    return _decode(credentials.credentials, "access")


# ─── Routes ───────────────────────────────────────────────────────

@router.post("/signup", response_model=TokenResponse, status_code=201)
async def signup(req: SignupRequest, request: Request):
    pool = await get_pool()

    async with pool.acquire() as conn:
        # Check duplicate email first
        existing = await conn.fetchval("SELECT id FROM users WHERE email = $1", req.email)
        if existing:
            raise HTTPException(status_code=400, detail="Email already registered")

        tenant_id = str(uuid.uuid4())
        user_id = str(uuid.uuid4())
        password_hash = pwd_context.hash(req.password)

        async with conn.transaction():
            await conn.execute(
                "INSERT INTO tenants (id, name) VALUES ($1, $2)",
                tenant_id, req.name,
            )
            await conn.execute(
                "INSERT INTO users (id, tenant_id, email, password_hash) VALUES ($1, $2, $3, $4)",
                user_id, tenant_id, req.email, password_hash,
            )

    # Provision the tenant in Monitor Config (fire-and-forget; retry on next login if it fails)
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(
                f"{settings.MONITOR_CONFIG_URL}/internal/tenants",
                json={"id": tenant_id, "name": req.name, "plan": "free"},
            )
    except Exception:
        pass  # Non-fatal; seed script also provisions

    token_payload = {"sub": user_id, "tenant_id": tenant_id, "email": req.email}
    return TokenResponse(
        access_token=_make_access_token(token_payload),
        refresh_token=_make_refresh_token(token_payload),
    )


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest):
    pool = await get_pool()

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, tenant_id, email, password_hash FROM users WHERE email = $1",
            req.email,
        )

    # password_hash could be null for oauth-only accounts
    if not row or not row["password_hash"] or not pwd_context.verify(req.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token_payload = {
        "sub": str(row["id"]),
        "tenant_id": str(row["tenant_id"]),
        "email": row["email"],
    }
    return TokenResponse(
        access_token=_make_access_token(token_payload),
        refresh_token=_make_refresh_token(token_payload),
    )


@router.get("/google/url")
async def get_google_auth_url():
    return {
        "url": f"https://accounts.google.com/o/oauth2/v2/auth?client_id={settings.GOOGLE_CLIENT_ID}&redirect_uri=http://localhost:3000/auth/callback&response_type=code&scope=openid email profile"
    }


@router.post("/google", response_model=TokenResponse)
async def google_auth(req: GoogleAuthRequest):
    async with httpx.AsyncClient() as client:
        token_res = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "code": req.code,
                "grant_type": "authorization_code",
                "redirect_uri": "http://localhost:3000/auth/callback"
            }
        )
        token_data = token_res.json()
        if "access_token" not in token_data:
            raise HTTPException(status_code=400, detail="Invalid Google OAuth code")

        user_res = await client.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {token_data['access_token']}"}
        )
        user_data = user_res.json()
        
        if "email" not in user_data:
            raise HTTPException(status_code=400, detail="Could not get email from Google")
            
        google_id = user_data["id"]
        email = user_data["email"]
        name = user_data.get("name", email.split('@')[0])
        avatar_url = user_data.get("picture")

    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, tenant_id FROM users WHERE email = $1", email
        )
        
        if row:
            # User exists, update google info
            await conn.execute(
                "UPDATE users SET google_id = $1, avatar_url = $2 WHERE email = $3",
                google_id, avatar_url, email
            )
            user_id = str(row["id"])
            tenant_id = str(row["tenant_id"])
        else:
            # Create new user and tenant
            tenant_id = str(uuid.uuid4())
            user_id = str(uuid.uuid4())
            
            async with conn.transaction():
                await conn.execute(
                    "INSERT INTO tenants (id, name) VALUES ($1, $2)",
                    tenant_id, name + "'s Org",
                )
                await conn.execute(
                    "INSERT INTO users (id, tenant_id, email, google_id, avatar_url) VALUES ($1, $2, $3, $4, $5)",
                    user_id, tenant_id, email, google_id, avatar_url
                )
                
            try:
                async with httpx.AsyncClient(timeout=5.0) as internal_client:
                    await internal_client.post(
                        f"{settings.MONITOR_CONFIG_URL}/internal/tenants",
                        json={"id": tenant_id, "name": name + "'s Org", "plan": "free"},
                    )
            except Exception:
                pass

    token_payload = {
        "sub": user_id,
        "tenant_id": tenant_id,
        "email": email,
    }
    return TokenResponse(
        access_token=_make_access_token(token_payload),
        refresh_token=_make_refresh_token(token_payload),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(req: RefreshRequest):
    payload = _decode(req.refresh_token, "refresh")
    token_payload = {
        "sub": payload["sub"],
        "tenant_id": payload["tenant_id"],
        "email": payload["email"],
    }
    return TokenResponse(
        access_token=_make_access_token(token_payload),
        refresh_token=_make_refresh_token(token_payload),
    )


@router.get("/me")
async def get_me(user: dict = Depends(get_current_user)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, tenant_id, email, google_id, avatar_url, created_at FROM users WHERE id = $1",
            uuid.UUID(user["sub"])
        )
        if not row:
            raise HTTPException(status_code=404, detail="User not found")
            
        tenant_row = await conn.fetchrow(
            "SELECT name, plan FROM tenants WHERE id = $1",
            uuid.UUID(user["tenant_id"])
        )
            
        return {
            "id": str(row["id"]),
            "tenant_id": str(row["tenant_id"]),
            "email": row["email"],
            "google_id": row["google_id"],
            "avatar_url": row["avatar_url"],
            "created_at": row["created_at"].isoformat(),
            "tenant_name": tenant_row["name"] if tenant_row else None,
            "tenant_plan": tenant_row["plan"] if tenant_row else None,
        }

@router.put("/me")
async def update_me(req: UpdateProfileRequest, user: dict = Depends(get_current_user)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE tenants SET name = $1 WHERE id = $2",
            req.tenant_name, uuid.UUID(user["tenant_id"])
        )
    return {"status": "ok", "tenant_name": req.tenant_name}

@router.get("/internal/tenants/{tenant_id}/email")
async def get_tenant_email(tenant_id: str):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT email FROM users WHERE tenant_id = $1 LIMIT 1",
            uuid.UUID(tenant_id)
        )
        if not row:
            raise HTTPException(status_code=404, detail="Tenant owner not found")
        return {"email": row["email"]}

