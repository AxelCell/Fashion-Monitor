# Tools

Each script here is a deterministic, single-purpose executor.

## Conventions
- One script = one task (e.g., fetch data, transform, send notification)
- Load credentials from `.env` at the project root (use `python-dotenv`)
- Write outputs to `.tmp/` unless the destination is a cloud service
- Exit with a non-zero code on failure so the agent can detect it

## Running a tool
```bash
python tools/<script_name>.py
```
