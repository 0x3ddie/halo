"""Loopback-only practice console. Reconstruct each run from user inputs without persistent sessions."""

import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .unified import Episode, _object
from .unified_run import scripted

DIST = Path(__file__).parent / "site/dist"


def practice(request):
    if (
        set(request) != {"task", "board", "answers"}
        or not isinstance(request["answers"], list)
        or len(request["answers"]) > 188
    ):
        raise ValueError("expected a task, development board and answer list")
    e = Episode(request["task"], request["board"])
    for answer in request["answers"]:
        e.step(answer)
    view = e.observe()
    sample = None
    if not view["done"]:
        if e.phase == "act":
            sample = {"type": "follow", "seconds": 1}
        elif e.phase == "scout":
            sample = {"hall": [0, 0], "coverage": dict.fromkeys("NESW", 0), "side": "S"}
        else:
            sample = scripted(view)
    return {
        "view": view,
        "state": {k: v for k, v in e.obs.items() if k != "id"} if view["done"] else None,
        "example": sample,
        "actions": e.actions,
    }


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST), **kwargs)

    def do_POST(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if (
            self.path != "/api/episode"
            or self.headers.get("Host") != host
            or self.headers.get("Origin") != "http://" + host
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send_error(403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 262144:
                raise ValueError("invalid payload size")
            output = practice(_object(self.rfile.read(length).decode()))
            code = 200
        except (ValueError, KeyError, TypeError, RecursionError) as exc:
            output = {"error": str(exc)}
            code = 400
        data = json.dumps(output, allow_nan=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    print("http://127.0.0.1:8894/agents.html", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8894), Handler).serve_forever()
