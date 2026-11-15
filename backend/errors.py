from __future__ import annotations


def failure_for_sdk_error(error: object) -> tuple[str, str]:
    text = str(error).lower()
    unreachable_markers = (
        "connection refused",
        "connection reset",
        "could not connect",
        "network is unreachable",
        "name or service not known",
        "timed out",
    )
    if any(marker in text for marker in unreachable_markers):
        return "model_unreachable", "The model could not be reached."
    return "model_failed", "The model is not working right now."


def summarize_turn_result(items: list[object], final_response: str | None) -> str:
    commands = [
        getattr(item, "root", item)
        for item in items
        if type(getattr(item, "root", item)).__name__ == "CommandExecutionThreadItem"
    ]
    if commands:
        failed = []
        for command in commands:
            status = getattr(command, "status", None)
            status = getattr(status, "value", status)
            exit_code = getattr(command, "exit_code", None)
            failed.append(status != "completed" or exit_code not in (None, 0))
        if all(failed):
            return "The agent couldn't run its commands."
    if final_response and final_response.strip():
        return final_response.strip()
    return "The agent couldn't complete the request."
