# AGENTS.md

Python CLI to log daily habits and calculate streaks.

## Before touching code

Read `docs/constitution.md` and the active spec in `specs/` first. They are the source of truth: when code and spec disagree, the spec wins.

## Architecture

- `habits/core.py`: domain logic (habits, check-ins, streaks). Holds no I/O.
- `habits/cli.py`: CLI layer. Parses arguments, calls core, prints output.
- `habits/storage.py`: persistence to a local JSON file.

## Conventions

- Python 3.12+. Type hints on every public function.
- Standard library only. pytest is the single exception, and only for tests.
- Identifiers and user-facing messages in English.

## Commands

- Run: `python -m habits <command>`
- Test: `python -m pytest -q` (works even when the `pytest` launcher is not on PATH)

## Rules

- **Spec first:** update the spec before adding a dependency or changing the JSON format, then change the code.
- **`specs/` is read-only** unless the user explicitly asks you to edit it.
- **Finish green:** after any code change, run `python -m pytest -q` before you finish. Skip it for docs/spec-only changes. In your reply, say whether it passed and include the summary line.
