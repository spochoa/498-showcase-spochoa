from __future__ import annotations

import asyncio
import logging
import uuid
from pathlib import Path

from openai_codex import ApprovalMode, AsyncCodex, CodexConfig, Sandbox


LOGGER = logging.getLogger("personal_assistant.codex")


class ModelProbeError(RuntimeError):
    pass


class ContainerCodex(AsyncCodex):
    def __init__(self, container_name: str):
        self.container_name = container_name
        self.process_session = uuid.uuid4().hex
        self.process_program = (Path(__file__).resolve().parents[1] / 'agent/codex_process.py').read_text()
        self._close_lock = asyncio.Lock()
        self._remote_stopped = False
        config = CodexConfig(
            launch_args_override=(
                "docker", "exec", "-i", container_name,
                "python3", "-u", "-c", self.process_program, 'run', self.process_session,
                'codex', 'app-server', '--listen', 'stdio://',
            )
        )
        super().__init__(config)

    async def close(self):
        async with self._close_lock:
            if not self._remote_stopped:
                process = await asyncio.create_subprocess_exec(
                    'docker', 'exec', self.container_name, 'python3', '-c',
                    self.process_program, 'stop', self.process_session,
                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
                )
                try:
                    await asyncio.wait_for(process.wait(), 5)
                    if process.returncode:
                        raise RuntimeError('Could not stop the Codex process')
                    self._remote_stopped = True
                finally:
                    if process.returncode is None:
                        process.kill()
                        await asyncio.wait_for(process.wait(), 1)
            await super().close()


def new_chat_client(container_name: str) -> AsyncCodex:
    return ContainerCodex(container_name)


async def open_chat_thread(codex: AsyncCodex, model: str, thread_id: str | None):
    if thread_id:
        return await codex.thread_resume(
            thread_id,
            cwd="/workspace",
            model=model,
            sandbox=Sandbox.full_access,
            approval_mode=ApprovalMode.deny_all,
        )
    return await codex.thread_start(
        cwd="/workspace",
        model=model,
        sandbox=Sandbox.full_access,
        approval_mode=ApprovalMode.deny_all,
    )


async def read_chat_thread(container_name: str, model: str, thread_id: str):
    async with new_chat_client(container_name) as codex:
        thread = await open_chat_thread(codex, model, thread_id)
        return await thread.read(include_turns=True)


def changed_workspace_files(items):
    paths = set()
    for wrapped in items:
        item = getattr(wrapped, 'root', wrapped)
        if type(item).__name__ != 'FileChangeThreadItem':
            continue
        for change in item.changes:
            kind = getattr(change.kind, 'root', change.kind)
            if getattr(kind, 'type', None) == 'delete':
                continue
            path = getattr(kind, 'move_path', None) or change.path
            if path.startswith('/workspace/'):
                path = path[len('/workspace/'):]
            if path.startswith('/') or '\\' in path or '\x00' in path or any(part in ('', '..') for part in path.split('/')):
                continue
            path = '/'.join(part for part in path.split('/') if part != '.')
            if path:
                paths.add(path)
    return sorted(paths)


def messages_from_thread(thread_response) -> list[dict]:
    messages: list[dict] = []
    for turn in thread_response.thread.turns:
        last_reply = None
        for wrapped_item in turn.items:
            item = getattr(wrapped_item, "root", wrapped_item)
            item_type = type(item).__name__
            if item_type == "UserMessageThreadItem":
                parts = []
                for content in item.content:
                    # SDK user inputs wrap each text/image variant in a root model.
                    text = getattr(getattr(content, "root", content), "text", None)
                    if text:
                        parts.append(text)
                if parts:
                    messages.append({"role": "user", "text": "".join(parts)})
            elif item_type == "AgentMessageThreadItem" and item.text:
                last_reply = {"role": "assistant", "text": item.text}
                messages.append(last_reply)
        status = getattr(turn, 'status', None)
        if last_reply is not None and getattr(status, 'value', status) in ('completed', 'interrupted', 'failed'):
            # Reconstruct each turn's downloads from durable SDK items on every reload.
            last_reply['finished'] = True
            last_reply['changed_files'] = changed_workspace_files(turn.items)
    return messages


async def test_model(container_name: str, model: str, timeout_seconds: int) -> bool:
    try:
        async with asyncio.timeout(timeout_seconds):
            async with new_chat_client(container_name) as codex:
                thread = await codex.thread_start(
                    cwd="/workspace",
                    model=model,
                    sandbox=Sandbox.full_access,
                    approval_mode=ApprovalMode.deny_all,
                )
                result = await thread.run("Reply with exactly: OK")
        return result.status.value == "completed" and (result.final_response or "").strip() == "OK"
    except TimeoutError as exc:
        raise ModelProbeError("The model probe timed out.") from exc
    except Exception as exc:
        LOGGER.exception("Codex model probe failed")
        raise ModelProbeError("The model probe failed.") from exc


def new_scheduled_client(agent_id: str) -> AsyncCodex:
    return new_chat_client(f"agent-{agent_id}")


async def start_scheduled_thread(client: AsyncCodex, model: str):
    # No thread ID is supplied: each scheduled run has its own conversation.
    return await open_chat_thread(client, model, None)


async def read_scheduled_thread(agent_id: str, model: str, thread_id: str):
    async with new_scheduled_client(agent_id) as client:
        thread = await open_chat_thread(client, model, thread_id)
        return await thread.read(include_turns=True)
