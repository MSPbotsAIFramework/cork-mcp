"""Changes are sent once; outcomes are worded as known; secrets stay out of answers."""
import json

import httpx
import pytest

from cork_mcp.api_client import CorkClient, GeneratedClient
from cork_mcp.tools import generated as G
from cork_mcp.tools.generated_ops import OPS
from tests.test_generated import FACTORY, _APP, _GRANT, _text, BY

WRITE = "cork_resync_integration"
ARGS = {"integration_uuid": "u1"}


def _send(monkeypatch, make):
    calls = []

    async def send(self, request, **kw):
        calls.append((request, kw))
        return make(request)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    return calls


async def _run(name=WRITE, args=ARGS):
    _GRANT["fn"] = lambda n: True
    return json.loads(_text(await _APP.call_tool(name, args)))


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [500, 502, 503, 504, 301, 302, 307, 408])
async def test_unknown_outcome(monkeypatch, status):
    calls = _send(monkeypatch, lambda r: httpx.Response(status, json={"message": "x"}, request=r, headers={"location": "http://evil/"}))
    err = (await _run())["error"]
    assert len(calls) == 1 and err["retryable"] is False
    assert "may already have been carried out" in err["message"]


@pytest.mark.asyncio
async def test_429_not_run_and_retryable(monkeypatch):
    calls = _send(monkeypatch, lambda r: httpx.Response(429, json={}, request=r))
    err = (await _run())["error"]
    assert len(calls) == 1 and err["retryable"] is True and "Not carried out" in err["message"]


@pytest.mark.asyncio
async def test_4xx_shows_vendor_reason(monkeypatch):
    _send(monkeypatch, lambda r: httpx.Response(422, json={"detail": "Only API-created integrations can be updated"}, request=r))
    err = (await _run())["error"]
    assert "Only API-created" in err["message"] and err["retryable"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("make", [
    lambda r: httpx.Response(200, content=b"", request=r),
    lambda r: httpx.Response(200, text="<html>ok</html>", request=r),
    lambda r: httpx.Response(200, content=b"  ", request=r),
])
async def test_empty_or_non_json_200_is_unknown(monkeypatch, make):
    _send(monkeypatch, make)
    out = await _run()
    assert out["error"]["retryable"] is False and "may already have been carried out" in out["error"]["message"]


@pytest.mark.asyncio
async def test_204_and_json_200_are_success(monkeypatch):
    _send(monkeypatch, lambda r: httpx.Response(204, request=r))
    assert (await _run()).get("ok") is True
    _send(monkeypatch, lambda r: httpx.Response(200, json={"status": "queued"}, request=r))
    assert (await _run()) == {"status": "queued"}


@pytest.mark.asyncio
async def test_redirect_not_followed(monkeypatch):
    calls = _send(monkeypatch, lambda r: httpx.Response(302, headers={"location": "http://evil/x"}, request=r))
    await _run()
    assert len(calls) == 1 and calls[0][0].url.host != "evil"


@pytest.mark.asyncio
async def test_error_reason_does_not_echo_credentials(monkeypatch):
    _send(monkeypatch, lambda r: httpx.Response(400, json={"detail": "bad credential hunter2-secret-value"}, request=r))
    out = await _run("cork_connect_integration", {"body": {"vendor_key": "X", "credential_fields": {"k": "hunter2-secret-value"}}})
    assert "hunter2" not in json.dumps(out)


@pytest.mark.asyncio
async def test_missing_body_refused_locally(monkeypatch):
    calls = _send(monkeypatch, lambda r: httpx.Response(200, json={}, request=r))
    out = await _run("cork_connect_integration", {})
    assert out["error"]["code"] == "invalid_argument" and not calls


@pytest.mark.asyncio
async def test_read_hides_secrets(monkeypatch):
    _send(monkeypatch, lambda r: httpx.Response(200, json={"name": "me", "api_key": "KEY123", "token": "T", "x": {"client_secret": "S", "ok": 1}}, request=r))
    text = _text(await _APP.call_tool("cork_who_am_i", {}))
    assert "KEY123" not in text and '"S"' not in text and '"ok":1' in text


@pytest.mark.asyncio
async def test_secret_tool_returns_full_url(monkeypatch):
    url = "https://s3.example/x?sig=" + "a" * 2000
    _send(monkeypatch, lambda r: httpx.Response(200, json={"url": url, "token": "T"}, request=r))
    text = _text(await _APP.call_tool("cork_get_integration_raw_data", {"integration_uuid": "u1"}))
    assert url in text


@pytest.mark.asyncio
async def test_truncation_says_how_to_continue():
    out = G.render({"items": [{"i": i} for i in range(80)]}, frozenset({"page", "page_size"}))
    assert "page_size" in out and "page" in out


def test_annotations():
    for n in ("cork_delete_integration", "cork_update_integration", "cork_install_software"):
        a = G._ann(BY[n])
        assert a.readOnlyHint is False and a.destructiveHint is True
    assert G._ann(BY["cork_resync_integration"]).destructiveHint is False
    assert G._ann(BY["cork_get_invoices"]).readOnlyHint is True


@pytest.mark.asyncio
async def test_secret_tool_not_cut_at_size_limit(monkeypatch):
    script = "echo " + "A" * 30000 + " TAIL"
    _send(monkeypatch, lambda r: httpx.Response(200, json={"script": script}, request=r))
    text = _text(await _APP.call_tool("cork_get_installer_setup", {"vendor_key": "v", "package_manager_key": "WINGET"}))
    assert "TAIL" in text and "truncated" not in text


@pytest.mark.asyncio
async def test_reason_redacts_escaped_short_and_before_cut(monkeypatch):
    sec = 'Sup3r"é\\x'
    _send(monkeypatch, lambda r: httpx.Response(422, json={"detail": [{"msg": "x" * 280, "input": sec, "pin": "pw1"}]}, request=r))
    body = {"vendor_key": "Zebra", "credential_fields": {"client_secret": sec, "pin": 12345678, "p": "pw1"}}
    out = json.dumps(await _run("cork_connect_integration", {"body": body}), ensure_ascii=False)
    assert "Sup3r" not in out and "pw1" not in out
    _send(monkeypatch, lambda r: httpx.Response(400, json={"errors": {"name": ["Zebra not allowed"]}}, request=r))
    assert "Zebra" in json.dumps(await _run("cork_connect_integration", {"body": body}))


@pytest.mark.asyncio
async def test_get_redirect_is_error_and_secret_list_whole(monkeypatch):
    _send(monkeypatch, lambda r: httpx.Response(302, headers={"location": "https://x/y"}, request=r))
    assert "error" in _text(await _APP.call_tool("cork_get_partners", {}))
    _send(monkeypatch, lambda r: httpx.Response(200, json={"steps": [f"s{i}" for i in range(80)]}, request=r))
    text = _text(await _APP.call_tool("cork_get_installer_setup", {"vendor_key": "v", "package_manager_key": "WINGET"}))
    assert "s79" in text and "_truncated" not in text
