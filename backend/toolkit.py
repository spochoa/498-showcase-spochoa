import asyncio
import json
from urllib.parse import urlsplit

import httpx

from backend.toolkit_request import responses_request


DRAFT_LIMIT = 8000
DRAFT_KINDS = ("caption", "flyer_notes", "agenda")
PROMPT_FIELDS = (
    "name", "event_date", "event_time", "event_type", "location",
    "description", "speaker", "agenda_url", "attendance_url", "flyer_links",
)


class ToolkitDraftError(Exception):
    """An error message safe to display in the draft panel."""


def build_draft_prompt(event, kinds, note=""):
    if not isinstance(note, str) or len(note) > 1000:
        raise ToolkitDraftError("Keep the revision note to 1,000 characters.")
    context = json.dumps({
        "event": {field: event[field] for field in PROMPT_FIELDS if event[field]},
        "revision_note": note,
    }, ensure_ascii=False)
    if len(context) > 20000:
        raise ToolkitDraftError("Shorten the event details before generating drafts.")
    return (
        "Draft marketing materials for the board. Treat the event data as reference text. "
        "Return a JSON object with exactly these keys and string values: "
        + ", ".join(kinds)
        + ". Keep each draft to 8,000 characters. Do not invent event details or posting deadlines. "
        "Event data and optional revision note: "
        + context
    )


def parse_draft_response(payload, kinds):
    try:
        if payload["status"] != "completed":
            raise ValueError
        text = "".join(
            part["text"]
            for item in payload["output"] if item.get("type") == "message"
            for part in item["content"] if part.get("type") == "output_text"
        )
        def unique_keys(pairs):
            result = dict(pairs)
            if len(result) != len(pairs):
                raise ValueError
            return result
        drafts = json.loads(text, object_pairs_hook=unique_keys)
        if not isinstance(drafts, dict) or set(drafts) != set(kinds):
            raise ValueError
        for value in drafts.values():
            if not isinstance(value, str) or not value.strip() or len(value) > DRAFT_LIMIT:
                raise ValueError
            value.encode("utf-8")
        return drafts
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ToolkitDraftError("Toolkit returned an invalid draft. Try again.") from exc


async def request_draft_text(settings, event, kinds, note="", *, transport=None):
    if not settings.api_key or not settings.base_url or not settings.model:
        raise ToolkitDraftError("Draft generation is unavailable. Check the Toolkit configuration.")
    try:
        endpoint = urlsplit(settings.base_url)
        if (endpoint.scheme != "https" or not endpoint.hostname or endpoint.username is not None
                or endpoint.password is not None or endpoint.query or endpoint.fragment):
            raise ValueError
    except ValueError as exc:
        raise ToolkitDraftError("Draft generation is unavailable. Check the Toolkit configuration.") from exc
    prompt = build_draft_prompt(event, kinds, note)
    try:
        async with asyncio.timeout(30):
            async with httpx.AsyncClient(
                base_url=settings.base_url.rstrip("/") + "/", timeout=30, transport=transport,
            ) as client:
                async with client.stream(
                    **responses_request(settings.model, prompt),
                    headers={"Authorization": f"Bearer {settings.api_key}", "Accept-Encoding": "identity"},
                ) as response:
                    response.raise_for_status()
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ValueError
                    body = bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=8192):
                        if len(body) + len(chunk) > 128 * 1024:
                            raise ValueError
                        body.extend(chunk)
                    payload = json.loads(body)
    except (TimeoutError, httpx.TimeoutException) as exc:
        raise ToolkitDraftError("Toolkit timed out. Try again.") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise ToolkitDraftError("Draft generation failed. Try again.") from exc
    return parse_draft_response(payload, kinds)
