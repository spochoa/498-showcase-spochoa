def responses_request(model: str, prompt: str) -> dict:
    """Build the same Responses request for the app and the standalone probe."""
    return {"method": "POST", "url": "responses", "json": {"model": model, "input": prompt}}
