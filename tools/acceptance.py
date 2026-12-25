"""Run end-to-end localhost Ansible acceptance in a disposable workspace."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from lab import LAB, PROJECT, config, request, write_json


def main():
    ansible = shutil.which("ansible-playbook")
    if not ansible:
        raise SystemExit("Install requirements and activate the virtual environment first.")
    LAB.mkdir(exist_ok=True)
    if LAB.is_symlink():
        raise RuntimeError(".lab must not be a symlink")
    with tempfile.TemporaryDirectory(prefix="run-", dir=LAB) as directory:
        root = Path(directory)
        initial = {"revision": "v1", "message": "Initial revision"}
        target = {"revision": "v2", "message": "Updated revision"}
        write_json(root / "active.json", initial)
        write_json(root / "candidate.json", target)
        process = subprocess.Popen([sys.executable, str(PROJECT / "tools/lab.py"), "serve", str(root)])
        try:
            deadline = time.monotonic() + 10
            while not (root / "service.json").exists():
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("service did not start")
                time.sleep(0.05)
            assert request(root)["revision"] == "v1"

            def deploy():
                command = [ansible, "deploy.yml", "-e", json.dumps({"lab_root": str(root)})]
                env = {**os.environ,
                       'ANSIBLE_HOME': str(root / 'ansible'),
                       'ANSIBLE_LOCAL_TEMP': str(root / 'ansible/local'),
                       'ANSIBLE_REMOTE_TEMP': str(root / 'ansible/remote')}
                result = subprocess.run(command, cwd=PROJECT, env=env, text=True, capture_output=True, timeout=90)
                print(result.stdout, end="")
                print(result.stderr, end="")
                return result

            first = deploy()
            assert first.returncode == 0
            active = (root / "active.json").read_bytes()
            assert config(root / "active.json") == target
            assert request(root)["revision"] == "v2"
            assert request(root)["reload_count"] == 1
            second = deploy()
            assert second.returncode == 0
            assert re.search(r"localhost\s+:.*changed=0\b", second.stdout), "unexpected changes on rerun"
            assert request(root)["reload_count"] == 1
            write_json(root / "candidate.json", {"revision": "INVALID", "message": "Rejected"})
            third = deploy()
            assert third.returncode != 0
            assert "revision must have form" in third.stdout + third.stderr
            assert (root / "active.json").read_bytes() == active
            assert request(root)["revision"] == "v2"
            assert request(root)["reload_count"] == 1
            print("PASS: deployed v2, unchanged rerun, invalid candidate rejected; served v2, exactly one reload.")
        finally:
            process.terminate()
            process.wait(timeout=5)


if __name__ == "__main__":
    main()
