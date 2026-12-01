"""Serve the local-only observation endpoints configured for Vite development."""

import os
from pathlib import Path
import socket

from dotenv import dotenv_values
import uvicorn


def run() -> None:
    frontend = Path(__file__).resolve().parents[2] / "SecLab-FrontEnd-2"
    env_file = frontend / ".env.development.local"
    key = "VITE_VIDEO_OBSERVATION_DEV_AGENT_PORT"
    configured_port = os.getenv(key) or dotenv_values(env_file).get(key)
    if not configured_port:
        return

    if not configured_port.isdecimal() or not 1 <= int(configured_port) <= 65535:
        raise SystemExit(f"Invalid local port in {key}")
    port = int(configured_port)
    host = "127.0.0.1"
    with socket.socket() as probe:
        if probe.connect_ex((host, port)) == 0:
            print(f"Video observation port {port} is already in use.")
            return

    from main import app

    app.router.routes[:] = [
        route for route in app.router.routes
        if route.path in {"/health", "/openapi.json"}
        or "video-observation" in route.path.split("/")
    ]
    uvicorn.run(app, host=host, port=port, lifespan="off")


if __name__ == "__main__":
    run()
