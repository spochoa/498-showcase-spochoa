from fastapi import APIRouter, HTTPException, Request, Response

from backend.auth import PASSWORD_HASHER, authorize_request, json_object, normalize_join_code, public_user, run_password_work
from backend.database import transaction, utc_timestamp

router = APIRouter(prefix="/api")


@router.get("/accounts")
def list_accounts(request: Request):
    with transaction(request.app.state.settings.database_path, immediate=False) as db:
        return {"accounts": [public_user(row) for row in db.execute(
            "SELECT id, email, display_name, role FROM users ORDER BY display_name, id"
        )]}


@router.put("/club/join-code", status_code=204)
async def change_join_code(request: Request):
    payload = await json_object(request)
    if set(payload) != {"join_code"}:
        raise HTTPException(400, "Provide a new join code.")
    code_hash = await run_password_work(PASSWORD_HASHER.hash, normalize_join_code(payload["join_code"]))
    with transaction(request.app.state.settings.database_path) as db:
        authorize_request(request, db)
        db.execute("UPDATE club_settings SET join_code_hash = ? WHERE singleton = 1", (code_hash,))
    return Response(status_code=204)


@router.post("/accounts/{id}/promote")
def promote_account(id: str, request: Request):
    with transaction(request.app.state.settings.database_path) as db:
        authorize_request(request, db)
        row = db.execute("SELECT * FROM users WHERE id = ?", (id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Account not found.")
        if row["role"] != "eboard":
            raise HTTPException(409, "Only e-board accounts can be promoted.")
        db.execute("UPDATE users SET role = 'core' WHERE id = ?", (id,))
        return {"user": {**public_user(row), "role": "core"}}


@router.delete("/accounts/{id}", status_code=204)
def remove_account(id: str, request: Request):
    with transaction(request.app.state.settings.database_path) as db:
        authorize_request(request, db)
        row = db.execute("SELECT role FROM users WHERE id = ?", (id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Account not found.")
        if db.execute("SELECT 1 FROM club_president WHERE user_id = ?", (id,)).fetchone():
            raise HTTPException(409, "Transfer the presidency before removing this account.")
        if row["role"] == "core" and db.execute("SELECT COUNT(*) FROM users WHERE role = 'core'").fetchone()[0] == 1:
            raise HTTPException(409, "Keep at least one core board account.")
        db.execute(
            "UPDATE club_events SET version = version + 1, updated_at = ? "
            "WHERE director_id = ? OR marketing_id = ? OR food_id = ?",
            (utc_timestamp(), id, id, id),
        )
        db.execute("DELETE FROM users WHERE id = ?", (id,))
    return Response(status_code=204)
