"""CLI entry point for osint-whiteboard."""

import uvicorn


def main() -> None:
    uvicorn.run("api:app", host="127.0.0.1", port=8000, reload=False)
