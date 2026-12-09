# Plan 001: Habits MVP

Implements `specs/001-habits-mvp/spec.md` under `docs/constitution.md`.
Tags like **[RF-x.y]** mark which spec requirement each part covers. **[C-n]** refers to constitution principle n.

## 1. Module structure

```text
habits/
  __init__.py     # empty package marker
  __main__.py     # `python -m habits` entry point: sys.exit(cli.main())
  core.py         # domain: Habit, name normalization, create, mark done, streak, list status. No I/O. [C-3]
  storage.py      # load/save of the single JSON file; the only module using json/open. [C-5]
  cli.py          # argparse, reads date.today() and the data path, calls core + storage, prints, returns exit code. [C-3]
tests/
  test_core.py
  test_storage.py
  test_cli.py
  test_constitution.py
```

Dependency direction: `cli → core`, `cli → storage → core` (storage builds `Habit` objects). `core` imports nothing from the project. **[C-3]**

### core.py public API

| Function / type | Purpose | RF |
|---|---|---|
| `Habit` (dataclass: `name: str`, `checkins: frozenset[date]`) | Domain entity | — |
| `HabitStatus` (dataclass: `name`, `streak: int`, `done_today: bool`) | One row of the list | RF-3.1 |
| `normalize_name(raw: str) -> str` | Trim, then first char upper, rest lower. Raises `InvalidNameError` if empty | RF-1.1, RF-1.3 |
| `create_habit(habits: list[Habit], raw_name: str) -> tuple[list[Habit], Habit]` | Returns a new list with the habit added. Raises `DuplicateHabitError(existing_name)` | RF-1.2, RF-1.4 |
| `mark_done(habits: list[Habit], raw_name: str, today: date) -> tuple[list[Habit], MarkResult]` | `MarkResult.MARKED` or `MarkResult.ALREADY_DONE`. Raises `HabitNotFoundError` | RF-2.1–2.4 |
| `current_streak(checkins: frozenset[date], today: date) -> int` | Streak algorithm (§3) | RF-3.2, RF-3.3 |
| `list_status(habits: list[Habit], today: date) -> list[HabitStatus]` | Sorted case-insensitively by name | RF-3.1 |
| `HabitError` ← `InvalidNameError`, `DuplicateHabitError`, `HabitNotFoundError` | Domain errors the CLI maps to exit 1 | RF-1.3, RF-1.4, RF-2.3 |

The core functions are pure: they never mutate their input and return new values. `today` is always a parameter. **[C-3, NFR-5]**

### storage.py public API

| Function / type | Purpose | RF |
|---|---|---|
| `load(path: Path) -> list[Habit]` | Missing file → `[]`. Invalid content → `StorageError` | RF-4.1, RF-4.2 |
| `save(path: Path, habits: list[Habit]) -> None` | Atomic write (temp file + `os.replace`) | RF-4.1, RF-4.3, NFR-4 |
| `StorageError` | Corrupt/unreadable data, with a reason | RF-4.2 |

### cli.py public API

- `main(argv: list[str] | None = None, *, today: date | None = None, data_path: Path | None = None) -> int`. Tests can inject `today` and `data_path`. In normal use it calls `date.today()` and `default_data_path()`.

## 2. JSON data model [C-5]

One file. The default path is `~/.habits.json`, and the `HABITS_FILE` environment variable overrides it.

```json
{
  "version": 1,
  "habits": [
    { "name": "Read books", "checkins": ["2026-12-06", "2026-12-07", "2026-12-08"] },
    { "name": "Walk",       "checkins": [] }
  ]
}
```

Rules:

- `version` is the integer `1`. Any other value is corrupt. **[RF-4.2]**
- `name` is a non-empty string that is already normalized. Normalized names are unique.
- `checkins` contains ISO `YYYY-MM-DD` strings (local dates). Saved sorted ascending, no duplicates. Dates after today may exist (clock moved back) and are kept but ignored. **[RF-2.2, LC-12]**
- `load` rejects the file as corrupt (**[RF-4.2, LC-10]**) if any of these fail: it's valid UTF-8, it's valid JSON, the top level is an object with exactly the right keys and types, every name is a normalized non-empty string, names are unique (case-insensitive), and every check-in parses with `date.fromisoformat` and has no duplicates.
- `load` never writes, so on a corrupt file every command exits 1 and the file stays byte-for-byte the same. **[RF-4.2, LC-10]**

## 3. Streak algorithm [RF-3.2, RF-3.3]

```text
function current_streak(checkins: set of dates, today: date) -> int:
    if today in checkins:
        cursor = today                 # streak includes today
    else:
        cursor = today - 1 day         # today still pending; streak may end yesterday
    streak = 0
    while cursor in checkins:
        streak = streak + 1
        cursor = cursor - 1 day        # date arithmetic handles month/year/leap days (LC-7)
    return streak                      # 0 if no check-ins or last one older than yesterday (RF-3.3, LC-5, LC-6)
```

- Because it only walks backward from today, future-dated check-ins are ignored without extra code. **[LC-12]**
- `done_today = today in checkins`. **[RF-3.1]**
- Cost is O(streak length) with set lookups, about 1,825 steps for 5 years. **[NFR-3]**

## 4. Name normalization [RF-1.1, RF-1.3]

```text
function normalize_name(raw) -> str:
    s = trim(raw)
    if s is empty: raise InvalidNameError
    return upper(s[0]) + lower(s[1:])   # "  read BOOKS " -> "Read books" (LC-1); "10k STEPS" -> "10k steps" (LC-11)
```

Lookups (duplicate check, mark done) compare `normalize_name(input).casefold()` with `name.casefold()`. **[RF-1.4, RF-2.1, LC-2]**

## 5. CLI contracts

Invocation: `python -m habits <command> [args]`. Names can be quoted or given as several words. Multiple words are joined with single spaces (`create read books` is the same as `create "read books"`).

Command flow (every command): load → core operation → save only if the data changed → print → return code. Any exception before `save` leaves the file untouched. **[RF-4.3]**

| Command | Case | stdout / stderr | Exit | RF |
|---|---|---|---|---|
| `create <name>` | ok | stdout: `Created habit "Read books".` | 0 | RF-1.1, RF-1.2 |
| | empty name | stderr: `Error: habit name cannot be empty.` | 1 | RF-1.3 |
| | duplicate | stderr: `Error: habit "Read books" already exists.` | 1 | RF-1.4 |
| `done <name>` | ok | stdout: `Marked "Read books" as done today. Streak: 3 days.` | 0 | RF-2.1, RF-2.4 |
| | already done | stdout: `"Read books" is already done today.` | 0 | RF-2.2 |
| | unknown | stderr: `Error: no habit named "Swim". Run "python -m habits list" to see your habits.` | 1 | RF-2.3 |
| `list` | habits exist | stdout, one line per habit (below) | 0 | RF-3.1–3.3 |
| | no habits | stdout: `No habits yet. Create one with: python -m habits create <name>` | 0 | RF-3.4 |
| any | corrupt data | stderr: `Error: cannot read <path>: <reason>. The file was not changed.` | 1 | RF-4.2 |
| any | data cannot be written (missing folder, no permission) | stderr: `Error: cannot save <path>: <reason>. The file was not changed.` | 1 | RF-4.3, NFR-2 |
| any | missing/unknown command or argument | stderr: argparse usage + `Error: <detail>` | 1 | RF-4.4 |
| `-h/--help` | help | stdout: usage | 0 | — |

`list` layout (names left-aligned and padded to the longest name, sorted case-insensitively): **[RF-3.1]**

```text
[x] Read books  3 days
[ ] Walk        1 day
[ ] Yoga        0 days
```

There's no `--date` option, because check-ins are only ever for today. **[RF-2.4]**

## 6. Technical decisions

| # | Decision | Why | Discarded alternative |
|---|---|---|---|
| D1 | `argparse` with subcommands | Standard library **[C-1]**, gives help and usage for free | `click`/`typer`: external dependency |
| D2 | Subclass `ArgumentParser` so `error()` exits with 1 | argparse exits with 2 by default, but the spec requires 1 **[RF-4.4]** | Accepting exit 2: breaks the spec |
| D3 | Pure core functions that return new lists; `today` passed in | No I/O, deterministic tests, nothing is mutated before a failure **[C-3, NFR-5, RF-4.3]** | A `HabitTracker` class with mutable state and an internal clock |
| D4 | Store check-ins as ISO date strings; `frozenset[date]` in memory | Readable JSON, O(1) lookup for streaks, and duplicates impossible **[RF-2.2]** | A cached streak counter field: can drift from the data and doesn't handle the "pending today" rule |
| D5 | Atomic save: write to a temp file in the same folder, then `os.replace` | An interrupted write can't corrupt the data **[NFR-4, RF-4.3]** | Writing in place: a crash midway leaves half a file |
| D6 | Save only when the data changed | A no-op (`ALREADY_DONE`, `list`) never touches the file **[RF-2.2, RF-4.1]** | Always saving: needless writes, and `list` would create the file |
| D7 | Data path `~/.habits.json`, overridable by `HABITS_FILE` | Same data from any folder; the env var isolates tests **[NFR-1]** | `./habits.json` in the current folder: data depends on where you run it. `platformdirs`: external dependency |
| D8 | `"version": 1` field in the JSON | Allows format changes later without guessing; anything unknown is treated as corrupt **[C-5, RF-4.2]** | No version: future migrations become ambiguous |
| D9 | Strict validation on load, never auto-repair | Corrupt data must not be overwritten **[RF-4.2]** | Resetting or repairing silently: data loss |
| D10 | ASCII `[x]`/`[ ]` markers | Safe on any Windows console code page | Unicode `✓`: can print as `?` or raise an encoding error |
| D11 | Normalize with explicit `upper(s[0]) + lower(s[1:])` | Exactly matches RF-1.1 | `str.title()`: capitalizes every word. `str.capitalize()`: the same result, but less clear |
| D12 | `main` switches stdout/stderr to UTF-8 before running a command | Names can hold any Unicode character. On Windows, piped or redirected output defaults to a legacy code page, and printing would crash after the data was already saved **[RF-4.3, NFR-2]** | Restricting names to ASCII: rejects valid names. Printing before saving: the confirmation would be wrong if the save then failed |

## 7. Test strategy [C-4]

pytest only. Every test fixes `today` (e.g. `date(2026, 12, 8)`) and never uses the real clock. **[NFR-5]**

- **`test_core.py`** (unit tests, pure, no files): at least one test per public function **[C-4]**.
  - `normalize_name`: LC-1, LC-11, empty and whitespace-only → error. **[RF-1.1, RF-1.3]**
  - `create_habit`: adds a habit with empty check-ins; duplicate in a different case → `DuplicateHabitError` naming the existing habit; input list not mutated. **[RF-1.2, RF-1.4, LC-1]**
  - `mark_done`: case-insensitive match (LC-2); second call returns `ALREADY_DONE` and leaves the set unchanged (LC-3); unknown → error. **[RF-2.1–2.4]**
  - `current_streak`, parametrized: no check-ins → 0 (LC-6); yesterday and the day before → 2, plus today → 3 (LC-4); gap yesterday → 0, then today → 1 (LC-5); Feb 28 → Feb 29 → Mar 1 in 2028 and Dec 31 → Jan 1 (LC-7); a future check-in is ignored (LC-12). **[RF-3.2, RF-3.3]**
  - `list_status`: alphabetical order is case-insensitive; `done_today` flag correct. **[RF-3.1]**
- **`test_storage.py`** (uses `tmp_path`):
  - missing file → `[]`, and no file is created by `load` (LC-9) **[RF-4.1]**
  - save → load round trip is equal; check-ins saved sorted
  - corrupt variants, parametrized: not JSON, wrong version, missing key, bad date, duplicate names, non-UTF-8 bytes → `StorageError`, and file bytes unchanged (LC-10) **[RF-4.2]**
  - `os.replace` monkeypatched to raise → the original file is intact **[RF-4.3, NFR-4]**
- **`test_cli.py`** (calls `main(argv, today=..., data_path=tmp_path/...)` and uses `capsys`): one test per row of the §5 contract table, checking stdout, stderr and the exit code. **[RF-1.x, RF-2.x, RF-3.x, RF-4.x]**
  - First run: `list` shows the empty message and creates no file; `create` then works (LC-9).
  - LC-8: `done` with `today=Dec 8`, then `today=Dec 9` → streak 2.
  - A failing command (duplicate, unknown, corrupt) leaves the file bytes unchanged. **[RF-4.3]**
  - Usage errors (no command, unknown command, `create` with no name) → exit 1. **[RF-4.4]**
  - One subprocess smoke test of `python -m habits` with `HABITS_FILE` set (end to end, spec §8).
  - Performance: 100 habits × 1,825 check-ins, `list` finishes in under 1 s. **[NFR-3]**
- **`test_constitution.py`** (uses `ast`, standard library): turns the constitution checks into tests.
  - `habits/` imports only standard-library modules **[C-1]**
  - `core.py` doesn't import `storage`, `sys`, `argparse`, `json` or `datetime.date.today`, and doesn't call `print`/`open`/`input` **[C-3]**
  - only `storage.py` imports `json` or calls `open` **[C-5]**

Done = `pytest -q` passes and every RF and LC is referenced in at least one test name or docstring (spec §8).

## 8. Traceability matrix

| RF | Implemented in | Tested in |
|---|---|---|
| RF-1.1 | `core.normalize_name` | test_core, test_cli |
| RF-1.2 | `core.create_habit`, `cli` create, `storage.save` | test_core, test_cli |
| RF-1.3 | `core.normalize_name` → `InvalidNameError`, `cli` exit 1 | test_core, test_cli |
| RF-1.4 | `core.create_habit` → `DuplicateHabitError`, `cli` exit 1 | test_core, test_cli |
| RF-2.1 | `core.mark_done`, `cli` done | test_core, test_cli |
| RF-2.2 | `core.mark_done` → `ALREADY_DONE`, `cli` skips save (D6) | test_core, test_cli |
| RF-2.3 | `core.mark_done` → `HabitNotFoundError`, `cli` exit 1 | test_core, test_cli |
| RF-2.4 | `today` comes only from `cli` (`date.today()`); no date argument | test_core, test_cli |
| RF-3.1 | `core.list_status`, `cli` list layout | test_core, test_cli |
| RF-3.2 | `core.current_streak` | test_core |
| RF-3.3 | `core.current_streak` | test_core |
| RF-3.4 | `cli` list, empty branch | test_cli |
| RF-4.1 | `storage.load` (missing → []), save on first change only | test_storage, test_cli |
| RF-4.2 | `storage.load` strict validation → `StorageError`, `cli` exit 1 | test_storage, test_cli |
| RF-4.3 | pure core (D3) + save last + atomic save (D5) | test_storage, test_cli |
| RF-4.4 | `ArgumentParser` subclass (D2) | test_cli |
