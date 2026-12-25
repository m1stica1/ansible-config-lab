"""Small loopback-only service and deployment tools; no system configuration."""
import argparse
import hmac
import json
from pathlib import Path
import re
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.request import Request, build_opener, ProxyHandler

PROJECT = Path(__file__).resolve().parents[1]
LAB = PROJECT / ".lab"


def workspace(value):
    root = Path(value)
    if LAB.is_symlink() or root.is_symlink() or not root.is_dir():
        raise ValueError("workspace must be a real disposable directory")
    if root.resolve().parent != LAB or not root.name.startswith("run-"):
        raise ValueError("workspace must be .lab/run-* under this project")
    for name in ("active.json", "candidate.json", "service.json"):
        if (root / name).is_symlink():
            raise ValueError(f"{name} must not be a symlink")
    return root.resolve()


def config(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"revision", "message"}:
        raise ValueError("expected exactly revision and message")
    if not isinstance(data["revision"], str) or not re.fullmatch(r"v[1-9][0-9]*", data["revision"]):
        raise ValueError("revision must have form v1, v2, ...")
    if not isinstance(data["message"], str) or not 1 <= len(data["message"]) <= 120:
        raise ValueError("message must contain 1–120 characters")
    return data


def write_json(path, data):
    path.write_text(json.dumps(data, sort_keys=True) + "\n", encoding="utf-8")


def serve(root):
    current = config(root / "active.json")
    reload_count = 0
    token = secrets.token_hex(24)

    class Handler(BaseHTTPRequestHandler):
        def answer(self, code, payload):
            data = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path != "/health":
                self.answer(404, {"error": "not found"})
                return
            self.answer(200, {**current, "reload_count": reload_count, "instance": token})

        def do_POST(self):
            nonlocal current, reload_count
            if self.path != "/reload" or not hmac.compare_digest(self.headers.get("X-Lab-Token", ""), token):
                self.answer(403, {"error": "forbidden"})
                return
            try:
                new = config(root / "active.json")
            except (ValueError, OSError):
                self.answer(400, {"error": "invalid configuration"})
                return
            current = new
            reload_count += 1
            self.answer(200, {"revision": current["revision"]})

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        write_json(root / "service.json", {"port": server.server_port, "token": token})
        server.serve_forever()


def request(root, reload=False):
    state = json.loads((root / "service.json").read_text())
    port, token = state["port"], state["token"]
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("invalid service port")
    if not isinstance(token, str) or not re.fullmatch(r"[a-f0-9]{48}", token):
        raise ValueError("invalid instance token")
    # Ignore inherited HTTP proxies and never contact non-loopback hosts.
    opener = build_opener(ProxyHandler({}))
    base = f"http://127.0.0.1:{port}"
    with opener.open(base + "/health", timeout=3) as response:
        health = json.load(response)
    if not hmac.compare_digest(health["instance"], token):
        raise ValueError("service identity mismatch")
    if reload:
        cmd = Request(base + "/reload", data=b"", headers={"X-Lab-Token": token}, method="POST")
        with opener.open(cmd, timeout=3) as response:
            json.load(response)
    return health


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["validate", "serve", "guard", "reload", "verify"])
    parser.add_argument("path")
    args = parser.parse_args()
    if args.action == "validate":
        config(args.path)
        return
    root = workspace(args.path)
    if args.action == "serve":
        serve(root)
    elif args.action == "reload":
        request(root, reload=True)
    else:
        health = request(root)
        if args.action == "verify":
            expected = config(root / "candidate.json")
            if any(health[key] != value for key, value in expected.items()):
                raise ValueError("served configuration does not match candidate")


if __name__ == "__main__":
    main()
