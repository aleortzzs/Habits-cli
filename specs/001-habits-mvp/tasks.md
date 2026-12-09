# Tasks 001: Habits MVP

Derived from `spec.md` and `plan.md`. Tasks are listed in dependency order and each takes about 20–30 minutes.
Every task ships with its tests and ends with `pytest -q` passing **[C-4]**. Section numbers like "Plan §1" refer to `plan.md`.

## Phase 0: Setup

- [x] **T01 Scaffold the project**: deps: none · covers: none (setup)
  - Create `habits/__init__.py` (empty), a stub `habits/__main__.py`, and `tests/`.
  - Install pytest (the only dependency, test-only **[C-1]**).
  - Done when `pytest -q` runs and reports no tests.

## Phase 1: Core domain (`core.py`, no I/O)

- [x] **T02 Domain types and name normalization**: deps: T01 · covers: **RF-1.1, RF-1.3**
  - `Habit`, `HabitStatus`, `MarkResult`, plus `HabitError` and its subclasses (`InvalidNameError`, `DuplicateHabitError`, `HabitNotFoundError`).
  - `normalize_name`: trim, then first character upper and the rest lower (Plan §4).
  - Tests: LC-1 (`"  read BOOKS "` → `"Read books"`), LC-11 (`"10k STEPS"` → `"10k steps"`), empty and whitespace-only → `InvalidNameError`.

- [x] **T03 Create a habit**: deps: T02 · covers: **RF-1.2, RF-1.4**
  - `create_habit(habits, raw_name)` returns a new list plus the new habit, with no check-ins.
  - Tests: a duplicate in a different case raises `DuplicateHabitError` naming the existing habit (LC-1); the input list is not mutated.

- [x] **T04 Streak calculation**: deps: T02 · covers: **RF-3.2, RF-3.3**
  - `current_streak(checkins, today)` per the pseudocode in Plan §3.
  - Parametrized tests: no check-ins → 0 (LC-6); done yesterday and the day before → 2, plus today → 3 (LC-4); gap yesterday → 0, today only → 1 (LC-5); Feb 28 → Feb 29 → Mar 1 2028 and Dec 31 → Jan 1 (LC-7); a future check-in is ignored (LC-12).

- [x] **T05 Mark a habit done**: deps: T03 · covers: **RF-2.1, RF-2.2, RF-2.3, RF-2.4**
  - `mark_done(habits, raw_name, today)` returns `MARKED` or `ALREADY_DONE` and never mutates its input.
  - Tests: case-insensitive match (LC-2); a second call the same day returns `ALREADY_DONE` with one check-in (LC-3); an unknown name raises `HabitNotFoundError`; only `today` is ever recorded.

- [x] **T06 List status**: deps: T04, T05 · covers: **RF-3.1**
  - `list_status(habits, today)` returns `HabitStatus` rows sorted case-insensitively by name.
  - Tests: order is case-insensitive; `done_today` and `streak` are correct for each row.

## Phase 2: Persistence (`storage.py`)

- [x] **T07 Load basics**: deps: T02 · covers: **RF-4.1, RF-4.2**
  - `load(path)`: a missing file returns `[]` and creates nothing (LC-9). A valid file returns `Habit` objects.
  - Non-UTF-8 content or invalid JSON raises `StorageError`.

- [x] **T08 Strict validation on load**: deps: T07 · covers: **RF-4.2**
  - Reject a wrong `version`, missing or extra keys, wrong types, non-normalized names, duplicate names, bad or duplicate dates (Plan §2).
  - Parametrized tests: every variant raises `StorageError` and the file bytes stay the same (LC-10).

- [x] **T09 Atomic save**: deps: T07 · covers: **RF-4.1, RF-4.3**, NFR-4
  - `save(path, habits)` writes a temp file in the same folder, then `os.replace`. Check-ins are saved sorted.
  - Tests: save → load round trip is equal; with `os.replace` monkeypatched to raise, the original file is intact.

## Phase 3: CLI (`cli.py`)

- [ ] **T10 Parser, `main` skeleton and data path**: deps: T01 · covers: **RF-4.4**
  - An `ArgumentParser` subclass whose `error()` prints usage and exits with 1 (D2). Subcommands `create`, `done` and `list`, where names can be several words.
  - `main(argv, *, today=None, data_path=None) -> int`; `default_data_path()` reads `HABITS_FILE`, falling back to `~/.habits.json`.
  - Tests: no command, an unknown command, or `create` with no name → usage on stderr and exit 1; `--help` → exit 0.

- [ ] **T11 `create` command**: deps: T03, T09, T10 · covers: **RF-1.1, RF-1.2, RF-1.3, RF-1.4, RF-4.3**
  - Flow: load → `create_habit` → save → print (Plan §5). Map `HabitError` to stderr and exit 1.
  - Tests: every `create` row in the Plan §5 contract table; a duplicate or empty name leaves the file bytes unchanged.

- [ ] **T12 `done` command**: deps: T05, T11 · covers: **RF-2.1, RF-2.2, RF-2.3, RF-2.4, RF-4.3**
  - Save only on `MARKED` (D6). Print the streak after marking.
  - Tests: every `done` row in the contract table; LC-8 (`today=Dec 8`, then `Dec 9` → streak 2); `ALREADY_DONE` doesn't rewrite the file.

- [ ] **T13 `list` command**: deps: T06, T10 · covers: **RF-3.1, RF-3.2, RF-3.3, RF-3.4, RF-4.1**
  - Aligned layout with `[x]`/`[ ]` and "1 day" / "N days" (Plan §5). Shows the empty-state message.
  - Tests: exact layout output; the first run shows the empty message and creates no file (LC-9).

- [ ] **T14 Corrupt data in every command**: deps: T08, T11, T12, T13 · covers: **RF-4.2, RF-4.3**
  - Catch `StorageError` in `main` → `Error: cannot read <path>: <reason>. The file was not changed.`, exit 1.
  - Tests: `create`, `done` and `list` on a corrupt file all exit 1 and leave the file bytes unchanged (LC-10).

## Phase 4: End-to-end and guardrails

- [ ] **T15 Entry point and smoke test**: deps: T14 · covers: **RF-1.2, RF-2.1, RF-3.1** (end to end, spec §8)
  - `__main__.py` calls `sys.exit(cli.main())`.
  - Subprocess test: `python -m habits create`, then `done`, then `list`, with `HABITS_FILE` pointing at `tmp_path`.

- [ ] **T16 Constitution tests**: deps: T14 · covers: **C-1, C-3, C-5**
  - `test_constitution.py` uses `ast` to check that `habits/` imports only the standard library, that `core.py` has no I/O, clock, `sys`, `argparse`, `json` or `storage`, and that only `storage.py` uses `json`/`open`.

- [ ] **T17 Performance check**: deps: T13 · covers: NFR-3
  - With 100 habits × 1,825 check-ins, load plus `list` finishes in under 1 s.

- [ ] **T18 Final verification**: deps: T15, T16, T17 · covers: **all RFs** (spec §8)
  - Every RF-1.1 to RF-4.4 and every LC-1 to LC-12 is referenced in at least one test name or docstring.
  - Manual run from a terminal with no prior data. Every message is in English.
  - `pytest -q` passes. Nothing from spec §7 (out of scope) is implemented.
