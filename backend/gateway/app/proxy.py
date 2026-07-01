"""Async reverse-proxy client used by the Gateway to forward requests."""
import httpx
from fastapi import Request
from fastapi.responses import JSONResponse


class ProxyClient:
    def __init__(self) -> None:
        self._client = httpx.AsyncClient(timeout=30.0)

    async def close(self) -> None:
        await self._client.aclose()

    async def forward(
        self,
        request: Request,
        base_url: str,
        path: str,
        tenant_id: str,
    ) -> JSONResponse:
        url = f"{base_url.rstrip('/')}{path}"

        # Copy headers, inject tenant identity, strip hop-by-hop headers
        headers = {
            k: v
            for k, v in request.headers.items()
            if k.lower() not in {"host", "content-length", "transfer-encoding"}
        }
        headers["X-Tenant-ID"] = tenant_id

        body: bytes | None = None
        if request.method in ("POST", "PUT", "PATCH"):
            body = await request.body()

        try:
            resp = await self._client.request(
                method=request.method,
                url=url,
                headers=headers,
                content=body,
                params=dict(request.query_params),
            )
            try:
                payload = resp.json()
            except Exception:
                payload = {"detail": resp.text}
            return JSONResponse(content=payload, status_code=resp.status_code)
        except httpx.RequestError as exc:
            return JSONResponse(
                content={"detail": f"Upstream service unavailable: {exc}"},
                status_code=503,
            )
