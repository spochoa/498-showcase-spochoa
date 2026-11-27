from fastapi import APIRouter, HTTPException, Request

from backend import toolkit
from backend.auth import authorize_request, json_object
from backend.club_events import database_path, get_event_record, require_version
from backend.database import transaction, utc_timestamp

router = APIRouter(prefix="/api/events/{id}/drafts")


def validate_draft_kind(kind):
    if kind not in toolkit.DRAFT_KINDS:
        raise HTTPException(404, "Draft type not found.")


def read_drafts(db, event_id):
    return {row["kind"]: dict(row) for row in db.execute(
        "SELECT kind, text, state, version, updated_at FROM event_drafts WHERE event_id = ?",
        (event_id,),
    )}


def draft_versions(drafts, kinds):
    return {kind: drafts.get(kind, {}).get("version", 0) for kind in kinds}


def check_replacement_confirmation(drafts, kinds, expected, confirmed):
    if not isinstance(expected, dict) or set(expected) != set(kinds):
        raise HTTPException(400, "Provide an expected version for every requested draft.")
    if any(type(value) is not int or value < 0 for value in expected.values()):
        raise HTTPException(400, "Provide a valid expected draft version.")
    current = draft_versions(drafts, kinds)
    if expected != current:
        raise HTTPException(409, {"code": "stale_version", "current_versions": current,
                                  "error": "Drafts changed. Review the latest text."})
    if any(drafts.get(kind, {}).get("state") in {"accepted", "edited"} for kind in kinds) and not confirmed:
        raise HTTPException(409, {"code": "confirmation_required", "current_versions": current,
                                  "error": "Confirm replacement of accepted or edited drafts."})


def snapshot_draft_versions(request, event_id, kinds, payload):
    with transaction(database_path(request), immediate=False) as db:
        event = get_event_record(db, event_id)
        drafts = read_drafts(db, event_id)
        check_replacement_confirmation(drafts, kinds, payload.get("expected_versions"), payload.get("confirm_replace"))
        return event, draft_versions(drafts, kinds)


def save_draft_change(db, event_id, kind, text, state):
    db.execute(
        "INSERT INTO event_drafts(event_id, kind, text, state, updated_at) VALUES (?, ?, ?, ?, ?) "
        "ON CONFLICT(event_id, kind) DO UPDATE SET text = excluded.text, state = excluded.state, "
        "version = event_drafts.version + 1, updated_at = excluded.updated_at",
        (event_id, kind, text, state, utc_timestamp()),
    )


def save_generated_drafts(request, event, expected, outputs):
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        event_id = event["id"]
        fresh = get_event_record(db, event_id)
        require_version(event["version"], fresh["version"])
        current = draft_versions(read_drafts(db, event_id), expected)
        if current != expected:
            raise HTTPException(409, {"code": "stale_version", "current_versions": current,
                                      "error": "Drafts changed. Review the latest text."})
        for kind, text in outputs.items():
            save_draft_change(db, event_id, kind, text, "proposed")
        return {"drafts": read_drafts(db, event_id)}


async def generate_and_save(request, event_id, kinds, payload, note=""):
    confirmed = payload.get("confirm_replace", False)
    if type(confirmed) is not bool:
        raise HTTPException(400, "Confirmation must be a boolean.")
    if not isinstance(note, str) or len(note) > 1000:
        raise HTTPException(400, "Keep the revision note to 1,000 characters.")
    event, versions = snapshot_draft_versions(request, event_id, kinds, payload)
    try:
        text = await toolkit.request_draft_text(request.app.state.settings.toolkit, event, kinds, note)
    except toolkit.ToolkitDraftError as exc:
        raise HTTPException(503, str(exc)) from exc
    return save_generated_drafts(request, event, versions, text)


@router.get("")
def list_drafts(id: str, request: Request):
    with transaction(database_path(request), immediate=False) as db:
        get_event_record(db, id)
        return {"drafts": read_drafts(db, id)}


@router.post("/generate")
async def generate_drafts(id: str, request: Request):
    payload = await json_object(request)
    agenda = payload.get("include_agenda", False)
    if set(payload) - {"include_agenda", "expected_versions", "confirm_replace"} or type(agenda) is not bool:
        raise HTTPException(400, "Invalid Generate options.")
    kinds = toolkit.DRAFT_KINDS if agenda else toolkit.DRAFT_KINDS[:2]
    return await generate_and_save(request, id, kinds, payload)


@router.post("/{kind}/redo")
async def redo_draft(id: str, kind: str, request: Request):
    validate_draft_kind(kind)
    payload = await json_object(request)
    if set(payload) - {"note", "expected_versions", "confirm_replace"}:
        raise HTTPException(400, "Invalid Redo options.")
    return await generate_and_save(request, id, (kind,), payload, payload.get("note", ""))


@router.post("/{kind}/accept")
async def accept_draft(id: str, kind: str, request: Request):
    validate_draft_kind(kind)
    payload = await json_object(request)
    if set(payload) != {"expected_version"}:
        raise HTTPException(400, "Provide an expected draft version.")
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        get_event_record(db, id)
        draft = read_drafts(db, id).get(kind)
        if draft is None:
            raise HTTPException(404, "Draft not found.")
        require_version(payload["expected_version"], draft["version"])
        save_draft_change(db, id, kind, draft["text"], "accepted")
        return {"drafts": read_drafts(db, id)}


@router.put("/{kind}")
async def edit_draft(id: str, kind: str, request: Request):
    validate_draft_kind(kind)
    payload = await json_object(request)
    if set(payload) != {"text", "expected_version"}:
        raise HTTPException(400, "Provide draft text and an expected version.")
    text = payload["text"]
    if not isinstance(text, str) or not text.strip() or len(text) > toolkit.DRAFT_LIMIT:
        raise HTTPException(400, "Enter draft text of 1–8,000 characters.")
    with transaction(database_path(request)) as db:
        authorize_request(request, db)
        get_event_record(db, id)
        draft = read_drafts(db, id).get(kind)
        require_version(payload["expected_version"], draft["version"] if draft else 0, allow_zero=True)
        save_draft_change(db, id, kind, text, "edited")
        return {"drafts": read_drafts(db, id)}
