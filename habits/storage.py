"""Persistence of habits to a single local JSON file.

This is the only module that reads or writes the data file. `load` never
writes, and it validates strictly: anything unexpected raises StorageError
instead of being repaired. `save` is atomic: it writes a temporary file in the
same folder and then swaps it in with `os.replace`.

File format (version 1):

    {
      "version": 1,
      "habits": [
        {"name": "Read books", "checkins": ["2026-12-07", "2026-12-08"]}
      ]
    }
"""

import json
import os
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from habits.core import Habit, InvalidNameError, normalize_name

FORMAT_VERSION = 1
_TOP_KEYS = {"version", "habits"}
_HABIT_KEYS = {"name", "checkins"}


class StorageError(Exception):
    """The data file is unreadable or corrupt. The message is the reason."""


def load(path: Path) -> list[Habit]:
    """Read habits from `path`.

    A missing file means no habits yet: returns [] and creates nothing.
    Raises StorageError if the file cannot be read, is not UTF-8, is not
    valid JSON, or does not match the version 1 format exactly.
    """
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise StorageError(exc.strerror or str(exc)) from exc

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise StorageError("file is not valid UTF-8") from exc

    try:
        data = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise StorageError(f"invalid JSON at line {exc.lineno}, column {exc.colno}") from exc

    return _parse(data)


def save(path: Path, habits: list[Habit]) -> None:
    """Write `habits` to `path` atomically, with check-ins sorted ascending.

    The data goes to a temporary file in the same folder, which then replaces
    `path`. If anything fails, the previous file is left untouched and the
    temporary file is removed.
    """
    document = {
        "version": FORMAT_VERSION,
        "habits": [
            {
                "name": habit.name,
                "checkins": [day.isoformat() for day in sorted(habit.checkins)],
            }
            for habit in habits
        ],
    }
    content = json.dumps(document, indent=2, ensure_ascii=False) + "\n"

    folder = path.parent
    fd, tmp_name = tempfile.mkstemp(dir=folder, prefix=f".{path.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as tmp_file:
            tmp_file.write(content)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """json object hook: refuse objects that repeat a key."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise StorageError(f'duplicate key "{key}"')
        result[key] = value
    return result


def _parse(data: Any) -> list[Habit]:
    """Validate the decoded JSON document and build Habit objects."""
    if not isinstance(data, dict):
        raise StorageError("top level must be an object")
    _check_keys(data, _TOP_KEYS, "top level")

    version = data["version"]
    if type(version) is not int or version != FORMAT_VERSION:
        raise StorageError(f"unsupported version {version!r}, expected {FORMAT_VERSION}")

    entries = data["habits"]
    if not isinstance(entries, list):
        raise StorageError('"habits" must be a list')

    habits: list[Habit] = []
    seen: set[str] = set()
    for index, entry in enumerate(entries):
        habit = _parse_habit(entry, index)
        key = habit.name.casefold()
        if key in seen:
            raise StorageError(f'duplicate habit name "{habit.name}"')
        seen.add(key)
        habits.append(habit)
    return habits


def _parse_habit(entry: Any, index: int) -> Habit:
    """Validate one entry of the "habits" list."""
    where = f"habit #{index + 1}"
    if not isinstance(entry, dict):
        raise StorageError(f"{where} must be an object")
    _check_keys(entry, _HABIT_KEYS, where)

    name = entry["name"]
    if not isinstance(name, str):
        raise StorageError(f"{where}: name must be a string")
    try:
        normalized = normalize_name(name)
    except InvalidNameError as exc:
        raise StorageError(f"{where}: name is empty") from exc
    if normalized != name:
        raise StorageError(f'{where}: name "{name}" is not normalized')

    raw_checkins = entry["checkins"]
    if not isinstance(raw_checkins, list):
        raise StorageError(f'habit "{name}": checkins must be a list')
    checkins: set[date] = set()
    for value in raw_checkins:
        day = _parse_date(value, name)
        if day in checkins:
            raise StorageError(f'habit "{name}": duplicate check-in {value}')
        checkins.add(day)
    return Habit(name=name, checkins=frozenset(checkins))


def _parse_date(value: Any, habit_name: str) -> date:
    """Parse a strict YYYY-MM-DD check-in date."""
    if isinstance(value, str):
        try:
            day = date.fromisoformat(value)
        except ValueError:
            day = None
        # fromisoformat also accepts forms like "20261208"; require the canonical one.
        if day is not None and day.isoformat() == value:
            return day
    raise StorageError(f'habit "{habit_name}": invalid check-in date {value!r}')


def _check_keys(obj: dict[str, Any], expected: set[str], where: str) -> None:
    """Require `obj` to have exactly the `expected` keys."""
    missing = expected - obj.keys()
    if missing:
        raise StorageError(f"{where}: missing key {', '.join(sorted(missing))}")
    extra = obj.keys() - expected
    if extra:
        raise StorageError(f"{where}: unexpected key {', '.join(sorted(extra))}")
