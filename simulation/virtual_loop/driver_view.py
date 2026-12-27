"""Local driver-view SIL with live 40 Hz RoadVision bridge output."""

import argparse
import json
import math
import os
import secrets
import subprocess
import threading
import time
import webbrowser
from collections.abc import Generator, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from simulation.virtual_loop.manual_drive import RATE as RATE
from simulation.virtual_loop.manual_drive import Controls, ManualDrive
from simulation.virtual_loop.run_virtual_glasses_e2e import Output, run, verify_stroke
from validation.hil.hil_replay_harness import bridge

ASSETS = Path(__file__).resolve().parent / "windshield"
ROOT = ASSETS.parents[2]
FILES = {
    "/": ("index.html", "text/html"),
    "/hazards.js": ("hazards.js", "application/javascript"),
    "/road.js": ("road.js", "application/javascript"),
    "/cockpit.js": ("cockpit.js", "application/javascript"),
}


class Traffic:
    """Continuous wet-road exercise. Gap derivative is the negative closing rate.
    Both vehicles follow prescribed motion. No control commands are issued.
    """

    tick = 0
    start = 1.25

    def read(self) -> tuple[float, float, float]:
        phase = self.start + self.tick / (2 * RATE)
        self.travel = 16 * self.tick / RATE + 6 * (
            math.cos(self.start + 0.4) - math.cos(phase + 0.4)
        )
        self.gap = 22 + 14 * math.cos(phase)
        self.closing = 7 * math.sin(phase)
        self.tick += 1
        return (16 + 3 * math.sin(phase + 0.4)) * 3.6, self.gap, self.closing


def telemetry(count: int) -> Iterator[dict[str, Any]]:
    flow = Traffic()
    for out in run("wet80", count, udp=True, carla=flow):
        yield {
            "t": out.tick / RATE,
            "speed": out.speed,
            "gap": flow.gap,
            "closing": flow.closing,
            "s": flow.travel,
            "strokes": out.strokes,
            "nits": out.nits,
            "ttc": out.ttc_ms,
            "state": out.state,
            "radio": out.bearer,
            "chime": out.chime,
            "bytes": out.wire_bytes,
        }


def warning(driver: ManualDrive, out: Output) -> dict[str, Any] | None:
    """Bind training labels and stereo cues to the active output. Never alter ICD-07."""
    limited = out.state == "VISION_DEGRADED"
    if driver.collision or not (limited or out.state == "NOMINAL_FUSION"):
        return None
    if out.optical_faults and not limited:
        return None
    extra: tuple[tuple[float, float, float, float], ...] = ()
    if out.chime and out.strokes:
        item = driver.actor
        # Radar confirms a closing track, never its optical class.
        name = item.kind if item and not limited else "vehicle"
        token = str(driver.target)
        # Consume the firmware chime direction to respect transport coalescing.
        side = {1: -1, 2: 1, 3: 0}[out.chime]
        distance = driver.gap
        closing = driver.closing
    elif driver.road_cue and not limited:
        cue = driver.road_cue
        name = cue.kind
        token = str(cue.uid)
        distance = cue.gap
        closing = driver.speed
        if name == "pothole" and out.strokes:
            side = -1 if cue.x < driver.lateral else 1
        elif name == "breaker" and not out.strokes and not out.chime:
            # Simulator-only, head-fixed hump at +8 degrees elevation. There is
            # no speed-breaker opcode. Do not repurpose lane or sign messages.
            side = 0
            extra = (
                (-0.75, 7.76, -0.49, 7.76),
                (-0.49, 7.76, -0.19, 8.23),
                (-0.19, 8.23, 0.19, 8.23),
                (0.19, 8.23, 0.49, 7.76),
                (0.49, 7.76, 0.75, 7.76),
            )
            for segment in extra:
                verify_stroke(*segment)
        else:
            return None
    else:
        return None
    return dict(
        kind=name,
        uid=("fcw" if out.chime else name) + token,
        radar_only=limited,
        side=side,
        range=distance,
        seconds=distance / closing if closing > 0 else None,
        source="SIL_PREVIEW" if extra else "FIRMWARE",
        preview=extra,
    )


def manual_telemetry(controls: Controls, course: int = 1) -> Generator[dict[str, Any], None, None]:
    driver = ManualDrive(course)
    stream = run("wet80", 10_000_000, driver=driver, udp=True)
    try:
        while True:
            current = controls.snapshot(time.monotonic())
            driver.inputs = current
            if current.paused or driver.collision:
                yield {
                    **driver.view(),
                    "paused": True,
                    "throttle": False,
                    "brake": False,
                    "nits": 0,
                    "strokes": (),
                    "chime": 0,
                    "bytes": 0,
                    "radio": None,
                    "ttc": None,
                    "state": "CRITICAL_FAULT" if driver.collision else "PAUSED",
                }
                continue
            out = next(stream)
            yield {
                **driver.view(),
                "alert": warning(driver, out),
                "optical": out.optical_faults,
                "paused": False,
                "nits": out.nits,
                "strokes": out.strokes,
                "chime": out.chime,
                "bytes": out.wire_bytes,
                "radio": out.bearer,
                "ttc": out.ttc_ms,
                "state": out.state,
            }
    finally:
        stream.close()


class DriverServer(ThreadingHTTPServer):
    def __init__(self) -> None:
        self.sessions: dict[str, Controls] = {}
        self.lock = threading.Lock()
        super().__init__(("127.0.0.1", 0), LocalOnly)


class LocalOnly(BaseHTTPRequestHandler):
    server: DriverServer
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def local_request(self, *, post: bool = False) -> bool:
        host = f"127.0.0.1:{self.connection.getsockname()[1]}"
        return (
            self.headers.get("Host") == host
            and self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin")
            and (not post or self.headers.get("Origin") == "http://" + host)
        )

    def do_POST(self) -> None:
        # Accept only key states. Position, timing, hazards and HUD strokes originate locally.
        if not self.local_request(post=True) or not self.path.startswith("/controls/"):
            self.send_error(403)
            return
        session = self.path.removeprefix("/controls/")
        with self.server.lock:
            controls = self.server.sessions.get(session)
        if controls is None:
            self.send_error(404)
            return
        try:
            self.connection.settimeout(3)
            length = int(self.headers.get("Content-Length", "0"))
            if (
                not 1 <= length <= 256
                or self.headers.get_content_type() != "application/json"
                or "Transfer-Encoding" in self.headers
            ):
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
            controls.apply(data, time.monotonic())
        except (ValueError, TimeoutError):
            self.send_error(400)
            return
        self.send_response(204)
        self.end_headers()

    def do_GET(self) -> None:
        if not self.local_request():
            self.send_error(403)
            return
        path = urlsplit(self.path).path
        if path in FILES:
            filename, mime = FILES[path]
            body = (ASSETS / filename).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'",
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path not in ("/drive", "/manual") or (
            path == "/manual"
            and urlsplit(self.path).query not in ("", "0", "1", "2", "3", "4", "5")
        ):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        self.connection.settimeout(3)
        session = secrets.token_hex(16)
        stream: Iterator[dict[str, Any]]
        try:
            if path == "/manual":
                controls = Controls()
                with self.server.lock:
                    self.server.sessions[session] = controls
                self.wfile.write(f"event: session\ndata: {session}\n\n".encode())
                stream = manual_telemetry(controls, int(urlsplit(self.path).query or 1))
            else:
                stream = telemetry(10_000_000)
            deadline = time.monotonic()
            for row in stream:
                self.wfile.write(
                    ("data: " + json.dumps(row, separators=(",", ":")) + "\n\n").encode()
                )
                deadline = max(time.monotonic(), deadline + 1 / RATE)
                time.sleep(max(0.0, deadline - time.monotonic()))
        except (ConnectionError, TimeoutError):
            return
        finally:
            with self.server.lock:
                self.server.sessions.pop(session, None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve-only", action="store_true")
    parser.add_argument("--night", action="store_true", help="Start the night monsoon encounter")
    args = parser.parse_args()
    bridge()
    for filename, _ in FILES.values():
        if not (ASSETS / filename).is_file():
            raise FileNotFoundError(filename)
    local = ROOT / "build" / "driver_view"
    local.mkdir(parents=True, exist_ok=True)
    with DriverServer() as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        if args.night:
            url += "?night"
        (local / "url.txt").write_text(url, encoding="ascii")
        browser = next(
            (
                p
                for p in (
                    Path(os.environ.get(k, "")) / rel
                    for k, rel in [
                        ("ProgramFiles", "Google/Chrome/Application/chrome.exe"),
                        ("ProgramFiles(x86)", "Microsoft/Edge/Application/msedge.exe"),
                    ]
                )
                if p.is_file()
            ),
            None,
        )
        if args.serve_only or not browser:
            if not args.serve_only:
                webbrowser.open(url)
            server.serve_forever()
        else:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                subprocess.run(
                    [
                        str(browser),
                        "--app=" + url,
                        "--start-maximized",
                        "--no-first-run",
                        "--no-default-browser-check",
                        "--disable-background-networking",
                        "--disable-sync",
                        "--disable-extensions",
                        "--disable-component-update",
                        "--user-data-dir="
                        + str(local / ("night-profile" if args.night else "hazards-profile")),
                    ],
                    check=True,
                )
            finally:
                server.shutdown()


if __name__ == "__main__":
    main()
