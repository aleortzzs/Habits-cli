"""Command-line interface: parse arguments, call core and storage, print results.

Every command follows the same flow: load -> core operation -> save only if
the data changed -> print -> return an exit code. Nothing is saved before the
core operation succeeds, so a failing command leaves the data file untouched.
"""

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import NoReturn

from habits import core, storage

PROG = "python -m habits"
DEFAULT_FILE_NAME = ".habits.json"
ENV_VAR = "HABITS_FILE"


class HabitsArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that exits with code 1 (not 2) on usage errors."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(1, f"Error: {message}\n")


def build_parser() -> HabitsArgumentParser:
    """Build the parser with the `create`, `done` and `list` subcommands."""
    parser = HabitsArgumentParser(prog=PROG, description="Log daily habits and track streaks.")
    commands = parser.add_subparsers(dest="command", metavar="<command>", required=True)

    create = commands.add_parser("create", help="create a new habit")
    create.add_argument("name", nargs="+", help="habit name (several words allowed)")

    done = commands.add_parser("done", help="mark a habit as done today")
    done.add_argument("name", nargs="+", help="habit name (case-insensitive)")

    commands.add_parser("list", help="list habits with their streaks")
    return parser


def default_data_path() -> Path:
    """Return the data file path: $HABITS_FILE if set, else ~/.habits.json."""
    override = os.environ.get(ENV_VAR)
    if override:
        return Path(override)
    return Path.home() / DEFAULT_FILE_NAME


def format_days(count: int) -> str:
    """Return "1 day" or "N days"."""
    return "1 day" if count == 1 else f"{count} days"


def format_list(rows: list[core.HabitStatus]) -> list[str]:
    """Render list rows: marker, name padded to the longest name, streak."""
    width = max(len(row.name) for row in rows)
    return [
        f"{'[x]' if row.done_today else '[ ]'} {row.name:<{width}}  {format_days(row.streak)}"
        for row in rows
    ]


def use_utf8_output() -> None:
    """Make stdout/stderr UTF-8 so any habit name can be printed (Plan D12).

    On Windows, piped or redirected output defaults to a legacy code page
    that cannot encode many characters.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")


def main(
    argv: Sequence[str] | None = None,
    *,
    today: date | None = None,
    data_path: Path | None = None,
) -> int:
    """Run one command and return the process exit code.

    `today` and `data_path` can be injected by tests; by default they come
    from the system clock and default_data_path().
    """
    use_utf8_output()
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # usage error (1) or --help (0)
        return exc.code if isinstance(exc.code, int) else 0

    today = today if today is not None else date.today()
    path = data_path if data_path is not None else default_data_path()

    try:
        habits = storage.load(path)
        if args.command == "create":
            return _create(path, habits, " ".join(args.name))
        if args.command == "done":
            return _done(path, habits, " ".join(args.name), today)
        return _list(habits, today)
    except storage.StorageError as exc:
        _error(f"cannot read {path}: {exc}. The file was not changed.")
    except OSError as exc:  # load wraps its own OS errors, so this comes from save
        _error(f"cannot save {path}: {exc.strerror or exc}. The file was not changed.")
    except core.InvalidNameError:
        _error("habit name cannot be empty.")
    except core.DuplicateHabitError as exc:
        _error(f'habit "{exc.existing_name}" already exists.')
    except core.HabitNotFoundError as exc:
        _error(f'no habit named "{exc.name}". Run "{PROG} list" to see your habits.')
    return 1


def _create(path: Path, habits: list[core.Habit], raw_name: str) -> int:
    new_habits, habit = core.create_habit(habits, raw_name)
    storage.save(path, new_habits)
    print(f'Created habit "{habit.name}".')
    return 0


def _done(path: Path, habits: list[core.Habit], raw_name: str, today: date) -> int:
    new_habits, result = core.mark_done(habits, raw_name, today)
    key = core.normalize_name(raw_name).casefold()
    habit = next(h for h in new_habits if h.name.casefold() == key)
    if result is core.MarkResult.ALREADY_DONE:
        print(f'"{habit.name}" is already done today.')
        return 0
    storage.save(path, new_habits)
    streak = core.current_streak(habit.checkins, today)
    print(f'Marked "{habit.name}" as done today. Streak: {format_days(streak)}.')
    return 0


def _list(habits: list[core.Habit], today: date) -> int:
    if not habits:
        print(f"No habits yet. Create one with: {PROG} create <name>")
        return 0
    for line in format_list(core.list_status(habits, today)):
        print(line)
    return 0


def _error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr)
