"""Stateless MCP JSON-RPC; bearer authentication establishes the sole tool scope."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import re
from contextvars import ContextVar
from dataclasses import dataclass

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from backend.jobs import create_agent_job, list_agent_jobs, cancel_agent_job

router = APIRouter()
LOGGER = logging.getLogger('personal_assistant.mcp')


@dataclass(frozen=True)
class AgentToolContext:
    app: object
    agent_id: str


current_agent_context: ContextVar[AgentToolContext] = ContextVar('authenticated_agent_tool_context')


def derive_agent_token(settings, agent_id):
    return hmac.new(settings.mcp_token_secret.encode('utf-8'), agent_id.encode('utf-8'), hashlib.sha256).hexdigest()


def verify_agent_token(settings, agent_id, bearer_token):
    expected = derive_agent_token(settings, agent_id)
    # Always compare equal-length candidates, including missing or malformed tokens.
    valid_shape = isinstance(bearer_token, str) and re.fullmatch('[0-9a-f]{64}', bearer_token) is not None
    candidate = bearer_token if valid_shape else '0' * 64
    return hmac.compare_digest(expected, candidate) and valid_shape


def list_agent_tools():
    schedule_schema = {
        'oneOf': [
            {'type': 'object', 'properties': {'type': {'const': 'once'}, 'run_at': {'type': 'string', 'format': 'date-time'}}, 'required': ['type', 'run_at'], 'additionalProperties': False},
            {'type': 'object', 'properties': {'type': {'const': 'cron'}, 'expression': {'type': 'string'}}, 'required': ['type', 'expression'], 'additionalProperties': False},
        ]
    }
    return [
        {'name': 'create_job', 'description': 'Schedule a standalone prompt for this agent only. Use an RFC3339 UTC time for once, or five-field UTC cron for recurrence.',
         'inputSchema': {'type': 'object', 'properties': {'prompt': {'type': 'string', 'minLength': 1}, 'schedule': schedule_schema}, 'required': ['prompt', 'schedule'], 'additionalProperties': False}},
        {'name': 'list_jobs', 'description': 'List this agent\'s user-created and agent-created jobs and their IDs, schedules, and status.',
         'inputSchema': {'type': 'object', 'properties': {}, 'additionalProperties': False}},
        {'name': 'cancel_job', 'description': 'Cancel a job belonging to this agent; disable future runs and interrupt any active run.',
         'inputSchema': {'type': 'object', 'properties': {'job_id': {'type': 'string', 'minLength': 1}}, 'required': ['job_id'], 'additionalProperties': False}},
    ]


def handle_initialize():
    return {'protocolVersion': '2025-03-26', 'capabilities': {'tools': {}},
            'serverInfo': {'name': 'personal-assistant-jobs', 'version': '1'}}


async def call_agent_tool(name, arguments):
    # Validate the same closed shapes we advertise; tool input can never select an agent.
    shapes = {'create_job': {'prompt', 'schedule'}, 'list_jobs': set(), 'cancel_job': {'job_id'}}
    try:
        if name not in shapes or not isinstance(arguments, dict) or set(arguments) != shapes[name]:
            raise HTTPException(400, 'Invalid tool arguments.')
        if name == 'create_job':
            payload = {'job': create_agent_job(arguments['prompt'], arguments['schedule'])}
        elif name == 'list_jobs':
            payload = {'jobs': list_agent_jobs()}
        else:
            if not isinstance(arguments['job_id'], str) or not arguments['job_id']:
                raise HTTPException(400, 'Invalid tool arguments.')
            payload = await cancel_agent_job(arguments['job_id'])
        return {'content': [{'type': 'text', 'text': json.dumps(payload)}], 'isError': False}
    except HTTPException as exc:
        return {'content': [{'type': 'text', 'text': str(exc.detail)}], 'isError': True}


def rpc_error(request_id, code, message, status=200):
    return JSONResponse({'jsonrpc': '2.0', 'id': request_id, 'error': {'code': code, 'message': message}},
                        status_code=status, headers={'Cache-Control': 'no-store'})


@router.post('/mcp/agents/{agent_id}')
async def handle_mcp(request: Request, agent_id: str):
    settings = request.app.state.settings
    authorization = request.headers.get('authorization', '')
    token = authorization[7:] if authorization.startswith('Bearer ') else None
    if not verify_agent_token(settings, agent_id, token):
        return rpc_error(None, -32001, 'Authentication required.', 401)
    request_id = None
    scope = current_agent_context.set(AgentToolContext(request.app, agent_id))
    try:
        async with asyncio.timeout(settings.mcp_request_timeout_seconds):
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > settings.max_json_body_bytes:
                    return rpc_error(None, -32600, 'Request is too large.', 413)
            try:
                envelope = json.loads(body)
            except (ValueError, UnicodeError):
                return rpc_error(None, -32700, 'Invalid JSON.')
            if not isinstance(envelope, dict) or envelope.get('jsonrpc') != '2.0' or not isinstance(envelope.get('method'), str):
                return rpc_error(None, -32600, 'Invalid request.')
            request_id = envelope.get('id')
            if isinstance(request_id, (dict, list, bool)):
                return rpc_error(None, -32600, 'Invalid request.')
            if 'id' not in envelope:
                return Response(status_code=202)
            method = envelope['method']
            params = envelope.get('params', {})
            if not isinstance(params, dict):
                return rpc_error(request_id, -32602, 'Invalid parameters.')
            if method == 'initialize':
                result = handle_initialize()
            elif method == 'tools/list':
                result = {'tools': list_agent_tools()}
            elif method == 'tools/call':
                if set(params) - {'name', 'arguments', '_meta'} or not isinstance(params.get('name'), str):
                    return rpc_error(request_id, -32602, 'Invalid parameters.')
                result = await call_agent_tool(params['name'], params.get('arguments', {}))
            elif method == 'ping':
                result = {}
            else:
                return rpc_error(request_id, -32601, 'Method not found.')
            return JSONResponse({'jsonrpc': '2.0', 'id': request_id, 'result': result}, headers={'Cache-Control': 'no-store'})
    except TimeoutError:
        return rpc_error(request_id, -32000, 'The tool request timed out.', 504)
    except Exception as exc:
        LOGGER.error('Agent tool request failed (%s)', type(exc).__name__)
        return rpc_error(request_id, -32603, 'The tool request could not be completed.')
    finally:
        current_agent_context.reset(scope)
