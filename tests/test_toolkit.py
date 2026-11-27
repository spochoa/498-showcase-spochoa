import asyncio
import json

import httpx
import pytest

from backend.settings import ToolkitSettings
from backend.toolkit import build_draft_prompt, parse_draft_response, request_draft_text, ToolkitDraftError

SETTINGS = ToolkitSettings("https://toolkit.example/v1", "verified-test-model", "fake-secret")
EVENT = dict.fromkeys(("name", "event_date", "event_time", "event_type", "location",
                       "description", "speaker", "agenda_url", "attendance_url", "flyer_links"), "")
EVENT["name"] = "Synthetic game night"


def envelope(text):
    return {"status": "completed", "output": [
        {"type": "message", "content": [{"type": "output_text", "text": text}]},
    ]}


def call(transport, settings=SETTINGS):
    return asyncio.run(request_draft_text(settings, EVENT, ("caption",), transport=httpx.MockTransport(transport)))


def test_missing_key_is_plain_error():
    with pytest.raises(ToolkitDraftError, match="unavailable"):
        call(lambda request: pytest.fail("unexpected HTTP request"), ToolkitSettings("", "", ""))


def test_one_call_uses_configured_endpoint_and_model():
    calls = []

    def reply(request):
        calls.append(request)
        assert str(request.url) == "https://toolkit.example/v1/responses"
        assert json.loads(request.content)["model"] == "verified-test-model"
        assert request.headers["authorization"] == "Bearer fake-secret"
        return httpx.Response(200, json=envelope('{"caption":"Game night!"}'))

    assert call(reply) == {"caption": "Game night!"}
    assert len(calls) == 1


def test_prompt_omits_private_data():
    prompt = build_draft_prompt({**EVENT, "password": "private", "photos": "private", "email": "private"}, ("caption",))
    assert "private" not in prompt


def test_timeout_and_provider_error_redacted():
    def timeout(request):
        raise httpx.ReadTimeout("fake-secret")
    with pytest.raises(ToolkitDraftError, match="timed out") as result:
        call(timeout)
    assert "fake-secret" not in str(result.value)
    with pytest.raises(ToolkitDraftError, match="generation failed") as result:
        call(lambda request: httpx.Response(401, text="fake-secret"))
    assert "fake-secret" not in str(result.value)


@pytest.mark.parametrize("text", [
    "invalid", '{"caption":"hi","role":"core"}', '{"caption":""}', '{"caption":"' + "x" * 8001 + '"}',
    '{"caption":"one","caption":"two"}',
])
def test_invalid_extra_or_oversize_output_rejected(text):
    with pytest.raises(ToolkitDraftError, match="invalid draft"):
        parse_draft_response(envelope(text), ("caption",))


def test_no_automatic_retry():
    count = 0

    def unavailable(request):
        nonlocal count
        count += 1
        return httpx.Response(503)

    with pytest.raises(ToolkitDraftError):
        call(unavailable)
    assert count == 1


def test_decoded_response_limit_and_total_timeout(monkeypatch):
    class Chunks(httpx.AsyncByteStream):
        async def __aiter__(self):
            for _ in range(17):
                yield b"x" * 8192
            pytest.fail("read beyond byte cap")

    with pytest.raises(ToolkitDraftError):
        call(lambda request: httpx.Response(200, stream=Chunks()))
    timeout = asyncio.timeout
    monkeypatch.setattr(asyncio, "timeout", lambda seconds: timeout(.001))

    async def slow(request):
        await asyncio.sleep(1)

    with pytest.raises(ToolkitDraftError, match="timed out"):
        call(slow)


def test_context_and_note_bounds():
    with pytest.raises(ToolkitDraftError, match="revision note"):
        build_draft_prompt(EVENT, ("caption",), "x" * 1001)
    with pytest.raises(ToolkitDraftError, match="Shorten"):
        build_draft_prompt({**EVENT, "description": "x" * 20001}, ("caption",))


def test_probe_and_runtime_send_the_same_request_shape():
    from scripts.check_toolkit import main as probe

    requests = []

    def reply(request):
        requests.append((request.method, request.url, request.headers["authorization"], json.loads(request.content)))
        return httpx.Response(200, json=envelope('{"caption":"Game night!"}'))

    assert asyncio.run(probe(SETTINGS, httpx.MockTransport(reply))) == 0
    assert call(reply) == {"caption": "Game night!"}
    probe_request, runtime_request = requests
    assert probe_request[:3] == runtime_request[:3]
    for _, _, _, body in requests:
        assert set(body) == {"model", "input"}
        assert body["model"] == SETTINGS.model
        assert isinstance(body["input"], str) and body["input"]
