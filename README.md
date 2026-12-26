# Ansible configuration deployment lab

A small, runnable configuration-management exercise: deploy a revision to a live HTTP service without editing operating-system configuration or restarting an unrelated process.

> **Learning lab · Ansible · Python · GitHub Actions / GitLab CI**  
> Local verification: all 3 acceptance scenarios passed. No successful hosted CI run is claimed.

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

**What to look for:** valid changes trigger exactly one reload, identical changes are idempotent, and invalid candidates leave the active file and served revision unchanged.

[Run locally](#run-locally) · [Deployment flow](#deployment-flow) · [Scope and limitations](#scope-and-limitations)

## Run locally

Requires Linux or WSL2, Python 3.12+ and access to PyPI for the initial dependency installation. No Docker, SSH server, root privileges or cloud account is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ansible-playbook --syntax-check deploy.yml
python tools/acceptance.py
```

The acceptance runner creates an isolated directory under `.lab/run-*`, starts a temporary service on a random loopback port, and removes its files and stops the process when the test ends.

## Deployment flow

1. A local Ansible play verifies that the target workspace belongs to the project and the running service matches its generated instance token.
2. Ansible's `copy` module validates the candidate before replacing the active JSON file.
3. Only a changed file notifies the reload handler. The handler reloads the in-memory service configuration over loopback.
4. The play checks the actual HTTP response after flushing handlers.

The service intentionally keeps config in memory: a successful file write alone cannot satisfy acceptance.

| Scenario | Expected result |
| --- | --- |
| Valid v2 after v1 | Active and served revision v2; one reload |
| Same v2 again | Ansible reports `changed=0`; reload count stays one |
| Invalid revision | Play fails validation; active bytes and served v2 remain unchanged |

An invalid candidate is an expected negative test, so the complete runner still exits successfully when all assertions pass. The same runner is configured for GitHub Actions and GitLab CI. No hosted CI run is claimed here.

Local verification: Python 3.12.16 and ansible-core 2.20.12, with pinned resolved dependencies. The syntax check and all three acceptance scenarios passed (play recaps: changed=2 / failed=0; changed=0 / failed=0; changed=0 / failed=1 expected). The acceptance runner exited 0. Ansible-core 2.21.7 passed dependency and syntax checks, but its local RPC service requires Unix-domain sockets, which were blocked by the test sandbox; 2.20.12 is the tested dependency for this lab.

## Scope and limitations

This is a disposable single-instance lab, not a production deployment strategy. The toy HTTP service has no external clients, persistent traffic, rolling deployment, TLS, or production authentication. Validation prevents an invalid candidate from replacing the active file; a separate rollback mechanism for failures **after** replacement is not implemented. Run the provided acceptance entry point rather than deploying to arbitrary hosts.

AI-assisted learning and portfolio lab. The exercise illustrates Ansible concepts and provides reproducible acceptance checks; it is not evidence of prior commercial project experience.
