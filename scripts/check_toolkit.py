"""Verify the Toolkit wire contract with a synthetic event."""

import asyncio
import json
from urllib.parse import urlsplit

import httpx

from backend.settings import ToolkitSettings
from backend.toolkit_request import responses_request

CANDIDATE_URL = "https://api.toolkit.umgpt.umich.edu/v1"
CANDIDATE_MODEL = "gpt-6-luna"


async def read_json(client, method, url, **kwargs):
    async with asyncio.timeout(30):
        async with client.stream(method, url, **kwargs) as response:
            response.raise_for_status()
            if response.headers.get("content-encoding", "identity") != "identity":
                raise ValueError("Unsupported content encoding")
            body = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=8192):
                if len(body) + len(chunk) > 128 * 1024:
                    raise ValueError("Toolkit response exceeded the byte limit")
                body.extend(chunk)
    return json.loads(body)


async def list_available_models(client):
    payload = await read_json(client, "GET", "models")
    return {row["id"] for row in payload["data"]}


def select_cheap_model(available, verified_cheap_models):
    return next((model for model in verified_cheap_models if model in available), None)


async def probe_text_call(client, model):
    prompt = (
        "For a fictional club board game night on December 3, return only a JSON "
        "object with one string field called caption."
    )
    payload = await read_json(client, **responses_request(model, prompt))
    text = "".join(
        part["text"]
        for item in payload["output"] if item.get("type") == "message"
        for part in item["content"] if part.get("type") == "output_text"
    )
    result = json.loads(text)
    if payload.get("status") != "completed" or set(result) != {"caption"} or not isinstance(result["caption"], str) or not result["caption"].strip():
        raise ValueError("Toolkit response failed validation")


async def main(settings=None, transport=None, verified_cheap_models=()):
    settings = settings or ToolkitSettings.from_env()
    base_url = settings.base_url or CANDIDATE_URL
    model = settings.model or CANDIDATE_MODEL
    parsed = urlsplit(base_url)
    if not settings.api_key or parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        print("Toolkit check failed. Provide a key and a valid HTTPS base URL.")
        return 1

    async with httpx.AsyncClient(
        base_url=base_url.rstrip("/") + "/",
        headers={"Authorization": f"Bearer {settings.api_key}", "Accept-Encoding": "identity"},
        timeout=30,
        transport=transport,
    ) as client:
        try:
            await probe_text_call(client, model)
        except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError) as error:
            if isinstance(error, httpx.HTTPStatusError):
                print(f"Toolkit text probe returned HTTP {error.response.status_code}.")
            if not verified_cheap_models:
                print("Toolkit check failed.")
                return 1
            try:
                available = await list_available_models(client)
            except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
                print("Toolkit check failed. Model discovery was unavailable.")
                return 1
            fallback = select_cheap_model(available - {model}, verified_cheap_models)
            if fallback is None:
                print("Toolkit check failed. No verified low-cost fallback was available.")
                return 1
            try:
                await probe_text_call(client, fallback)
            except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
                print("Toolkit fallback check failed.")
                return 1
            model = fallback
            print("Selected an available model from the verified low-cost list.")

    print(f"Verified POST {base_url.rstrip('/')}/responses with model {model}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
