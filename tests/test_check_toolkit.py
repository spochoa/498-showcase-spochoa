import asyncio
import json
import subprocess
import sys

import httpx

from backend.settings import ToolkitSettings
from scripts.check_toolkit import main


SETTINGS = ToolkitSettings("https://toolkit.example/v1", "luna", "fake-key")


def test_probe_independent_of_app():
    subprocess.run([sys.executable, "-c",
        "import sys; import scripts.check_toolkit; "
        "assert not ({'backend.main', 'backend.toolkit', 'backend.database'} & sys.modules.keys())"],
        check=True)


def test_probe_failure_does_not_block_non_ai(capsys):
    calls = []

    def rejected(request):
        calls.append(request.method)
        return httpx.Response(401, text="sensitive upstream body")

    assert asyncio.run(main(SETTINGS, httpx.MockTransport(rejected))) == 1
    assert calls == ["POST"]
    output = capsys.readouterr().out
    assert "401" in output
    assert "sensitive" not in output and "fake-key" not in output


def test_fallback_selection_is_recorded(capsys):
    calls = []

    def gateway(request):
        calls.append(request.url.path)
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "cheap"}]})
        if len(calls) == 1:
            return httpx.Response(404)
        return httpx.Response(200, json={
            "status": "completed",
            "output": [{"type": "message", "content": [
                {"type": "output_text", "text": '{"caption":"Board game night"}'},
            ]}],
        })

    assert asyncio.run(main(SETTINGS, httpx.MockTransport(gateway), ("cheap",))) == 0
    assert calls == ["/v1/responses", "/v1/models", "/v1/responses"]
    assert "model cheap" in capsys.readouterr().out


def test_probe_posts_exact_responses_request():
    calls = []

    def gateway(request):
        calls.append((request.method, str(request.url)))
        assert request.headers["Authorization"] == "Bearer fake-key"
        body = json.loads(request.content)
        assert set(body) == {"model", "input"}
        assert body["model"] == "gpt-6-luna"
        assert "fictional club board game night" in body["input"]
        return httpx.Response(200, json={
            "status": "completed",
            "output": [{"type": "message", "content": [
                {"type": "output_text", "text": '{"caption":"Board game night"}'},
            ]}],
        })

    settings = ToolkitSettings("", "", "fake-key")
    assert asyncio.run(main(settings, httpx.MockTransport(gateway))) == 0
    assert calls == [("POST", "https://api.toolkit.umgpt.umich.edu/v1/responses")]
