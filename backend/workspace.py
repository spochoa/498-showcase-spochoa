"""Workspace routes only access files through the authenticated agent container."""
from __future__ import annotations

import asyncio
import json
import tempfile
import uuid
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from backend.activity import record_activity
from backend.auth import require_same_origin, require_user
from backend.containers import ContainerCapacityError, DockerOperationError, ensure_agent_container, exec_in_agent
from backend.database import transaction
from backend.ownership import require_owned_agent

router = APIRouter(prefix='/api/agents/{agent_id}/workspace')
LIMIT_ERROR = 'File exceeds the 10 MiB upload limit.'


def validate_path(path, root_allowed=False):
    try:
        path.encode('utf-8')
    except UnicodeError:
        raise HTTPException(400, 'Invalid workspace path.')
    parts = path.split('/')
    if (not path or path.startswith('/') or path.endswith('/')
            or '\x00' in path or '\\' in path or '..' in parts or '' in parts
            or (not root_allowed and all(part == '.' for part in parts))):
        raise HTTPException(400, 'Invalid workspace path.')


def owned_agent(request, agent_id):
    user = require_user(request)
    return require_owned_agent(request.app.state.settings, user['id'], agent_id)


async def start_helper(request, agent, path, op, upload=None, size=None):
    settings = request.app.state.settings
    validate_path(path, op == 'list')
    try:
        await ensure_agent_container(agent['id'], agent['workspace_volume'], agent['codex_home_volume'], settings)
    except (DockerOperationError, ContainerCapacityError) as exc:
        raise HTTPException(503, 'The container could not start. Try again later.') from exc
    record_activity(agent['id'], settings)
    with transaction(settings.database_path) as db:
        db.execute("UPDATE agents SET container_state = 'running' WHERE id = ?", (agent['id'],))
    process = await exec_in_agent(agent['id'], settings)
    request_id = uuid.uuid4().hex
    frame = dict(id=request_id, op=op, path=path)
    if size is not None:
        frame['byte_count'] = size
    try:
        async with asyncio.timeout(settings.docker_operation_timeout_seconds):
            process.stdin.write(json.dumps(frame).encode() + b'\n')
            await process.stdin.drain()
            if upload:
                upload.seek(0)
                while chunk := upload.read(65536):
                    process.stdin.write(chunk)
                    await process.stdin.drain()
            process.stdin.close()
            # Directory metadata may exceed StreamReader's individual line limit.
            pieces = []
            while True:
                try:
                    pieces.append(await process.stdout.readuntil(b'\n'))
                    break
                except asyncio.LimitOverrunError as exc:
                    pieces.append(await process.stdout.readexactly(exc.consumed))
            line = b''.join(pieces)
            result = json.loads(line)
            if result.get('id') != request_id:
                raise ValueError('Mismatched helper response')
            if not result.get('ok'):
                error = result['error']
                raise HTTPException(404 if error['code'] == 'not_found' else 400, error['message'])
            return process, result['result']
    except BaseException as exc:
        await close_helper(process)
        if isinstance(exc, TimeoutError):
            raise HTTPException(504, 'The workspace operation timed out.') from exc
        if isinstance(exc, (ValueError, BrokenPipeError, ConnectionError, asyncio.IncompleteReadError)):
            raise HTTPException(503, 'The workspace operation could not be completed.') from exc
        raise


async def close_helper(process):
    if process.stdin and not process.stdin.is_closing():
        process.stdin.close()
    try:
        await asyncio.wait_for(process.wait(), 2)
    except TimeoutError:
        if process.returncode is None:
            process.kill()
        await process.wait()


@router.get('')
async def list_files(request: Request, agent_id: str, path: str = '.'):
    agent = owned_agent(request, agent_id)
    process, result = await start_helper(request, agent, path, 'list')
    await close_helper(process)
    return result


@router.put('/file')
async def upload_file(request: Request, agent_id: str, path: str):
    agent = owned_agent(request, agent_id)
    require_same_origin(request)
    validate_path(path)
    settings = request.app.state.settings
    declared = request.headers.get('content-length')
    if declared is not None:
        try:
            length = int(declared)
        except ValueError:
            raise HTTPException(400, 'Invalid content length.')
        if length < 0:
            raise HTTPException(400, 'Invalid content length.')
        if length > settings.max_upload_bytes:
            raise HTTPException(413, LIMIT_ERROR)
    # Stage a capped request so disconnects/oversize never replace the destination.
    with tempfile.SpooledTemporaryFile(max_size=1024 * 1024) as upload:
        size = 0
        try:
            async with asyncio.timeout(settings.docker_operation_timeout_seconds):
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > settings.max_upload_bytes:
                        raise HTTPException(413, LIMIT_ERROR)
                    upload.write(chunk)
        except TimeoutError as exc:
            raise HTTPException(504, 'The workspace operation timed out.') from exc
        process, result = await start_helper(request, agent, path, 'upload', upload, size)
        await close_helper(process)
        return result


async def read_response(request, agent_id, path, op):
    agent = owned_agent(request, agent_id)
    process, result = await start_helper(request, agent, path, op)
    size = result['byte_count']
    content_type = result['content_type']

    async def body():
        try:
            async with asyncio.timeout(request.app.state.settings.docker_operation_timeout_seconds):
                remaining = size
                while remaining:
                    chunk = await process.stdout.read(min(65536, remaining))
                    if not chunk:
                        raise RuntimeError('Workspace file changed or helper disconnected during transfer.')
                    remaining -= len(chunk)
                    yield chunk
        finally:
            await close_helper(process)

    headers = {'Content-Length': str(size), 'Content-Type': content_type,
               'X-Content-Type-Options': 'nosniff'}
    if op == 'download' or content_type == 'application/octet-stream':
        headers['Content-Disposition'] = "attachment; filename*=UTF-8''" + quote(path.split('/')[-1], safe='')
    return StreamingResponse(body(), headers=headers)


@router.get('/file')
async def open_file(request: Request, agent_id: str, path: str):
    return await read_response(request, agent_id, path, 'open')


@router.get('/download')
async def download_file(request: Request, agent_id: str, path: str):
    return await read_response(request, agent_id, path, 'download')
