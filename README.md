# habits-cli

A small command-line tool to log daily habits and track streaks. It was built with **Spec-Driven Development (SDD)**, and an **AI coding agent** (Claude Code) wrote the code under human review.

The app is small on purpose. The interesting part is how it was built: every line of code traces back to a written requirement, the agent works inside rules that the tests enforce, and a person reviews each phase before it is merged.

```text
$ python -m habits create read books
Created habit "Read books".
$ python -m habits done "Read Books"
Marked "Read books" as done today. Streak: 1 day.
$ python -m habits create walk
Created habit "Walk".
$ python -m habits list
[x] Read books  1 day
[ ] Walk        0 days
```

---

## Spec-Driven Development

In SDD the specification is the source of truth, not the code. Behavior is written down and agreed on first. Code is then written to match it, and when the code and the spec disagree, the spec wins.

This project uses four layers of documents. Each one is derived from the one above it:

| Layer | File | What it holds |
|---|---|---|
| **Constitution** | [`docs/constitution.md`](docs/constitution.md) | Six principles that hold for every change, such as standard library only, no I/O in the domain layer, and only `storage.py` touches the JSON file. Each principle has a concrete check. |
| **Spec** | [`specs/001-habits-mvp/spec.md`](specs/001-habits-mvp/spec.md) | *What* to build: user stories, requirements in EARS style (`WHEN … the system SHALL …`), non-functional requirements, 12 limit cases, and what is out of scope. |
| **Plan** | [`specs/001-habits-mvp/plan.md`](specs/001-habits-mvp/plan.md) | *How* to build it: module APIs, the JSON format, the streak algorithm, exact CLI messages and exit codes, 12 technical decisions with the alternatives that were rejected, the test strategy, and a traceability matrix. |
| **Tasks** | [`specs/001-habits-mvp/tasks.md`](specs/001-habits-mvp/tasks.md) | 18 small tasks in dependency order. Each one lists the requirements it covers and ships with its tests. |

### Traceability

Every requirement has an ID, and the IDs follow it from the spec to the tests:

```text
spec.md      RF-3.2  "The current streak SHALL be the number of consecutive days..."
plan.md      §3 Streak algorithm  [RF-3.2, RF-3.3]
tasks.md     T04 Streak calculation · covers: RF-3.2, RF-3.3
code         habits/core.py → current_streak()
tests        tests/test_core.py → parametrized streak cases (LC-4, LC-5, LC-7, LC-12)
```

The spec's definition of done requires every requirement (RF-1.1 to RF-4.4) and every limit case (LC-1 to LC-12) to appear in at least one test name or docstring.

### The constitution is enforced by tests

The constitution is backed by [`tests/test_constitution.py`](tests/test_constitution.py), which parses the source with `ast` and fails the build if:

- `habits/` imports anything outside the standard library,
- `core.py` does I/O, reads the clock, or imports `sys`, `argparse`, `json` or `storage`,
- any module other than `storage.py` uses `json` or `open`.

The architecture rules can't drift without a test going red, whether a person or an agent made the change.

---

## Agentic AI workflow

The code was written by [Claude Code](https://claude.com/claude-code), an AI coding agent. A person owned the requirements and reviewed and merged every phase. The process works because the agent is guided by written context and checked by automated guardrails.

### 1. Agent instructions live in the repo

[`AGENTS.md`](AGENTS.md) is the agent's briefing (`CLAUDE.md` just points to it). It tells the agent to:

- read the constitution and the active spec **before touching code**,
- treat `specs/` as **read-only** unless the user explicitly asks for a change,
- update the spec **first** before adding a dependency or changing the JSON format,
- **finish green**: run `python -m pytest -q` after every code change and report the result.

Because these rules are files in the repo, every agent session starts from the same context and follows them the same way.

### 2. Work is split into phases, with a branch and a pull request for each

The agent worked through `tasks.md` one phase at a time. Each phase went on its own feature branch and pull request, and was merged only after review:

| PR | Phase | Tasks |
|---|---|---|
| #1 | Scaffold and core domain | T01–T06 |
| #2 | JSON persistence | T07–T09 |
| #3 | CLI commands | T10–T14 |
| #4 | End-to-end tests and guardrails | T15–T18 |

Small, task-sized PRs keep each change easy to review against the spec. Tasks are checked off in `tasks.md` as they are done, so the file doubles as a progress log. AI-assisted commits carry a `Co-Authored-By: Claude` trailer, so the history shows which work the agent did.

### 3. Guardrails turn "trust me" into "check it"

| Guardrail | What it catches |
|---|---|
| Spec with numbered requirements and limit cases | The agent inventing or skipping behavior |
| `specs/` read-only rule | The agent changing the requirements to fit its code |
| Constitution tests (`ast`-based) | Architecture drift and unwanted dependencies |
| "Finish green" rule (180 tests) | Regressions shipped as "done" |
| Exact message and exit-code contracts in the plan | Vague or inconsistent user-facing behavior |
| Human PR review per phase | Anything the checks above miss |

---

## Usage

Requires **Python 3.12+**. No packages are needed to run the app.

```bash
python -m habits create <name>   # create a habit ("read books" → "Read books")
python -m habits done <name>     # mark it done today (case-insensitive)
python -m habits list            # show every habit, its streak and today's status
python -m habits --help
```

- Names can be quoted or given as several words: `create read books` is the same as `create "read books"`.
- **Streaks** count consecutive days ending today, or yesterday if today isn't done yet. A habit you did yesterday still shows its streak this morning.
- Errors go to stderr and exit with code `1`. A failed command never changes your data.

### Data

All data is stored in one local JSON file, `~/.habits.json` by default. Set the `HABITS_FILE` environment variable to use a different file:

```json
{
  "version": 1,
  "habits": [
    { "name": "Read books", "checkins": ["2026-12-07", "2026-12-08"] }
  ]
}
```

Writes are atomic (temp file + `os.replace`). A corrupt file is reported and never overwritten.

---

## Development

```bash
pip install pytest        # the only dependency, and only for tests
python -m pytest -q       # 180 tests
```

### Architecture

```text
habits/
  core.py      domain logic: habits, check-ins, streaks. Pure functions, no I/O; "today" is passed in.
  storage.py   load/save of the JSON file. The only module that uses json or open.
  cli.py       argparse. Parses arguments, calls core and storage, prints, returns an exit code.
tests/
  test_core.py  test_storage.py  test_cli.py  test_constitution.py
```

Dependencies only point one way: `cli → core` and `cli → storage → core`. `core` imports nothing from the project.

### Contributing

Follow the same loop the agent does:

1. Read [`docs/constitution.md`](docs/constitution.md) and the active spec.
2. If the behavior changes, **update the spec first**, then the plan and tasks.
3. Write the code and tests together, with requirement IDs in test names or docstrings.
4. Run `python -m pytest -q` and make sure it passes before opening a PR.

### Out of scope (for now)

Deleting or renaming habits, undoing a check-in, history and longest streak, weekly habits, backfilling past dates, reminders, and sync. See spec §7.
