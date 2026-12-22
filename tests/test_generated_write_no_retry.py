"""A generated write is sent exactly once, even on 5xx or 429 (no double execution)."""
import httpx
import pytest

from cork_mcp.api_client import CorkClient, GeneratedClient
from cork_mcp.errors import CorkApiError


@pytest.mark.parametrize("status", [429, 500, 503])
async def test_write_not_retried(monkeypatch, status):
    calls = []

    async def send(self, request, **kw):
        calls.append(request)
        return httpx.Response(status, json={"e": 1}, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    gc = GeneratedClient(CorkClient("t", "https://api.corkinc.com/api/v1"))
    with pytest.raises(CorkApiError):
        await gc.request("POST", "/integrations/abc/resync")
    assert len(calls) == 1
