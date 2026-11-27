import asyncio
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
    def rejected(request):
        return httpx.Response(401, text="sensitive upstream body")

    assert asyncio.run(main(SETTINGS, httpx.MockTransport(rejected))) == 1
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
