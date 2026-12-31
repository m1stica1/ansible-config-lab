# Ansible Config Lab

[![GitHub Actions on main](https://github.com/m1stica1/ansible-config-lab/actions/workflows/acceptance.yml/badge.svg?branch=main)](https://github.com/m1stica1/ansible-config-lab/actions/workflows/acceptance.yml)

Deploy a JSON configuration to a running Python service with Ansible. A valid change triggers one reload. Reapplying the same file skips the reload, and a rejected revision leaves the working configuration intact in memory and on disk.

[Architecture](#architecture) · [Quick start](#quick-start) · [Verified results](#verified-results) · [Scope](#scope-and-limitations)

## Architecture

```mermaid
flowchart LR
    A["Candidate JSON"] --> B["Ansible copy + validation"]
    B -->|Invalid| C["Keep active configuration"]
    B -->|Valid and changed| D["Notify reload handler"]
    B -->|Unchanged| E["No reload"]
    D --> F["Live HTTP service"]
    E --> F
    F --> G["Verify served revision"]
```

### Deployment flow

1. The [playbook](deploy.yml) checks the disposable workspace and confirms the identity of the local service using its instance token.
2. `ansible.builtin.copy` validates the candidate before replacing `active.json`. The [validator](tools/lab.py) requires exactly two fields, a revision such as `v2` and a message of 1–120 characters.
3. Only a file change notifies the handler. `flush_handlers` runs any pending `POST /reload` before verification.
4. The service holds its configuration in memory. Ansible checks both the revision and the message returned by `GET /health` against the candidate.

## Quick start

Use Linux or WSL2 with Python 3.12 or later and a virtual environment. The initial install needs access to PyPI. The lab runs on localhost without Docker, SSH, root access or a cloud account.

### Run locally

Clone the repository, install the [pinned dependencies](requirements.txt) and run the [acceptance suite](tools/acceptance.py).

```bash
git clone https://github.com/m1stica1/ansible-config-lab.git
cd ansible-config-lab
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ansible-playbook --syntax-check deploy.yml
python tools/acceptance.py
```

The runner creates a temporary `.lab/run-*` directory, starts the service on a random loopback port and supplies the workspace path to Ansible. It stops the service and removes the directory when the suite finishes.

**Expect a failed play in the last step.** The runner deliberately submits an invalid revision. Look for the final `PASS` line and exit code `0` to confirm that the rejection and the other checks succeeded.

## Verified results

### Local verification on 2026-12-30

In a disposable Linux container with Python 3.12.16 and ansible-core 2.20.12, the syntax check and **all three acceptance scenarios** passed. Reapplying v2 reported `changed=0`. The invalid candidate produced the expected `failed=1`, the service kept serving v2 and the suite exited with code 0 after exactly one reload.

### GitHub Actions

<!-- ci:results:start -->

[Run #4](https://github.com/m1stica1/ansible-config-lab/actions/runs/52914925179) **passed** on 2026-12-31 UTC at commit [`660c785`](https://github.com/m1stica1/ansible-config-lab/commit/660c78558ec0bd2591be227e59b2906a7ff986b5). [Workflow](.github/workflows/acceptance.yml)

`actions/checkout` v7.0.1 ran on **Node.js 24**. The job log contained no Node.js 20 deprecation warnings.

The [Ubuntu 24.04 job](https://github.com/m1stica1/ansible-config-lab/actions/runs/52914925179/job/163821013879) used ansible-core 2.20.12. The syntax check and **all three acceptance scenarios** passed with **one reload**. The expected validation failure in the last play left v2 in service.

<!-- ci:results:end -->

| Scenario | Ansible recap | Observed service state |
| --- | --- | --- |
| Upgrade v1 to v2 | `changed=2`, `failed=0` | Ansible updated the file and ran the handler. `GET /health` reported v2. |
| Apply v2 again | `changed=0`, `failed=0` | The service kept v2. The reload count stayed at one. |
| Submit `INVALID` | `changed=0`, `failed=1` (expected) | Validation rejected the candidate. The file stayed byte-for-byte unchanged and `GET /health` still reported v2. |

The [GitLab CI configuration](.gitlab-ci.yml) defines equivalent checks. No GitLab run is reported here.

## Scope and limitations

- The [inventory](inventory.ini) targets one disposable local instance. Use the runner to supply its workspace and start the service.
- Validation protects the active file before replacement. The playbook has no automatic rollback if a reload or verification fails afterward.
- The exercise covers neither rolling deployments nor sustained traffic. The demo service has no TLS or production authentication.
- In the original local sandbox, ansible-core 2.21.7 passed dependency and syntax checks, but the sandbox blocked the Unix-domain sockets needed for its local RPC service. The lab pins 2.20.12 for the tested setup.

This AI-assisted lab demonstrates Ansible behavior in a controlled learning environment.
