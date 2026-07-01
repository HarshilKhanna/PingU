"""Tests for executor probe implementations: HTTP, TCP, ICMP."""
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ─── HTTP Probe ───────────────────────────────────────────────────────────────

class TestProbeHttp:
    @pytest.mark.asyncio
    async def test_http_200_returns_up(self):
        from app.probes import probe_http
        mock_resp = MagicMock()
        mock_resp.status_code = 200

        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_resp)

        with patch("httpx.AsyncClient", return_value=mock_client):
            status, latency, error = await probe_http("https://example.com")

        assert status == "up"
        assert latency is not None
        assert latency >= 0
        assert error is None

    @pytest.mark.asyncio
    async def test_http_301_redirect_returns_up(self):
        """Redirects (3xx) should be followed and considered up."""
        from app.probes import probe_http
        mock_resp = MagicMock()
        mock_resp.status_code = 301

        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_resp)

        with patch("httpx.AsyncClient", return_value=mock_client):
            status, latency, error = await probe_http("https://example.com")

        assert status == "up"

    @pytest.mark.asyncio
    async def test_http_500_returns_down(self):
        from app.probes import probe_http
        mock_resp = MagicMock()
        mock_resp.status_code = 500

        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_resp)

        with patch("httpx.AsyncClient", return_value=mock_client):
            status, latency, error = await probe_http("https://example.com")

        assert status == "down"
        assert "500" in error

    @pytest.mark.asyncio
    async def test_http_503_returns_down(self):
        from app.probes import probe_http
        mock_resp = MagicMock()
        mock_resp.status_code = 503

        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_resp)

        with patch("httpx.AsyncClient", return_value=mock_client):
            status, latency, error = await probe_http("https://example.com")

        assert status == "down"

    @pytest.mark.asyncio
    async def test_http_timeout_returns_down(self):
        import httpx
        from app.probes import probe_http

        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=httpx.TimeoutException("timeout"))

        with patch("httpx.AsyncClient", return_value=mock_client):
            status, latency, error = await probe_http("https://example.com")

        assert status == "down"
        assert latency is None
        assert "timeout" in error.lower()

    @pytest.mark.asyncio
    async def test_http_connection_error_returns_down(self):
        from app.probes import probe_http

        mock_client = MagicMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=ConnectionRefusedError("refused"))

        with patch("httpx.AsyncClient", return_value=mock_client):
            status, latency, error = await probe_http("https://example.com")

        assert status == "down"
        assert latency is None


# ─── TCP Probe ────────────────────────────────────────────────────────────────

class TestProbeTcp:
    @pytest.mark.asyncio
    async def test_tcp_open_port_returns_up(self):
        from app.probes import probe_tcp

        mock_writer = MagicMock()
        mock_writer.close = MagicMock()
        mock_writer.wait_closed = AsyncMock()

        with patch("asyncio.open_connection", new_callable=AsyncMock,
                   return_value=(MagicMock(), mock_writer)):
            status, latency, error = await probe_tcp("https://example.com:443")

        assert status == "up"
        assert latency is not None
        assert error is None

    @pytest.mark.asyncio
    async def test_tcp_refused_returns_down(self):
        from app.probes import probe_tcp

        with patch("asyncio.wait_for", side_effect=ConnectionRefusedError("Connection refused")):
            status, latency, error = await probe_tcp("https://example.com:9999")

        assert status == "down"
        assert latency is None

    @pytest.mark.asyncio
    async def test_tcp_timeout_returns_down(self):
        from app.probes import probe_tcp

        with patch("asyncio.wait_for", side_effect=asyncio.TimeoutError()):
            status, latency, error = await probe_tcp("https://example.com:443")

        assert status == "down"
        assert "timeout" in error.lower()

    @pytest.mark.asyncio
    async def test_tcp_default_port_https(self):
        """https:// without explicit port should default to 443."""
        from app.probes import probe_tcp
        captured_args = {}

        mock_writer = MagicMock()
        mock_writer.close = MagicMock()
        mock_writer.wait_closed = AsyncMock()

        async def fake_open(host, port):
            captured_args["host"] = host
            captured_args["port"] = port
            return MagicMock(), mock_writer

        async def fake_wait_for(coro, timeout):
            return await coro

        with patch("asyncio.open_connection", side_effect=fake_open):
            with patch("asyncio.wait_for", side_effect=fake_wait_for):
                await probe_tcp("https://example.com")

        assert captured_args.get("port") == 443

    @pytest.mark.asyncio
    async def test_tcp_default_port_http(self):
        """http:// without explicit port should default to 80."""
        from app.probes import probe_tcp
        captured_args = {}

        mock_writer = MagicMock()
        mock_writer.close = MagicMock()
        mock_writer.wait_closed = AsyncMock()

        async def fake_open(host, port):
            captured_args["host"] = host
            captured_args["port"] = port
            return MagicMock(), mock_writer

        async def fake_wait_for(coro, timeout):
            return await coro

        with patch("asyncio.open_connection", side_effect=fake_open):
            with patch("asyncio.wait_for", side_effect=fake_wait_for):
                await probe_tcp("http://example.com")

        assert captured_args.get("port") == 80


# ─── ICMP Probe ───────────────────────────────────────────────────────────────

class TestProbeIcmp:
    @pytest.mark.asyncio
    async def test_icmp_success_returns_up(self):
        from app.probes import probe_icmp

        mock_proc = MagicMock()
        mock_proc.returncode = 0
        mock_proc.communicate = AsyncMock(return_value=(b"", b""))

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock,
                   return_value=mock_proc):
            status, latency, error = await probe_icmp("https://example.com")

        assert status == "up"
        assert latency is not None

    @pytest.mark.asyncio
    async def test_icmp_failure_returns_down(self):
        from app.probes import probe_icmp

        mock_proc = MagicMock()
        mock_proc.returncode = 1
        mock_proc.communicate = AsyncMock(return_value=(b"", b""))

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock,
                   return_value=mock_proc):
            status, latency, error = await probe_icmp("https://example.com")

        assert status == "down"
        assert "unreachable" in error.lower()

    @pytest.mark.asyncio
    async def test_icmp_ping_binary_not_found(self):
        from app.probes import probe_icmp

        with patch("asyncio.create_subprocess_exec", new_callable=AsyncMock,
                   side_effect=FileNotFoundError("ping not found")):
            status, latency, error = await probe_icmp("https://example.com")

        assert status == "down"
        assert "ping" in error.lower() or "net_raw" in error.lower()
