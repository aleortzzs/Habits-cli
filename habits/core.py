"""Domain logic for habits: names, check-ins and streaks.

This module performs no I/O and never reads the system clock: "today" is
always passed in by the caller. Every function is pure and returns new
values instead of mutating its inputs.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum


@dataclass(frozen=True)
class Habit:
    """A tracked habit: its normalized name and the dates it was done."""

    name: str
    checkins: frozenset[date] = frozenset()


@dataclass(frozen=True)
class HabitStatus:
    """One row of the habit list."""

    name: str
    streak: int
    done_today: bool


class MarkResult(Enum):
    """Outcome of marking a habit as done."""

    MARKED = "marked"
    ALREADY_DONE = "already_done"


class HabitError(Exception):
    """Base class for domain errors."""


class InvalidNameError(HabitError):
    """The habit name is empty or only whitespace."""


class DuplicateHabitError(HabitError):
    """A habit with the same normalized name already exists."""

    def __init__(self, existing_name: str) -> None:
        super().__init__(existing_name)
        self.existing_name = existing_name


class HabitNotFoundError(HabitError):
    """No habit matches the given name."""

    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


def normalize_name(raw: str) -> str:
    """Trim whitespace, uppercase the first character and lowercase the rest.

    Raises InvalidNameError if nothing is left after trimming.
    """
    stripped = raw.strip()
    if not stripped:
        raise InvalidNameError("habit name cannot be empty")
    return stripped[0].upper() + stripped[1:].lower()


def _find(habits: list[Habit], name: str) -> Habit | None:
    """Return the habit whose name matches `name` (already normalized), ignoring case."""
    key = name.casefold()
    for habit in habits:
        if habit.name.casefold() == key:
            return habit
    return None


def create_habit(habits: list[Habit], raw_name: str) -> tuple[list[Habit], Habit]:
    """Return a new list with a new habit (no check-ins) added, plus that habit.

    Raises InvalidNameError for an empty name and DuplicateHabitError if the
    normalized name is already in use.
    """
    name = normalize_name(raw_name)
    existing = _find(habits, name)
    if existing is not None:
        raise DuplicateHabitError(existing.name)
    habit = Habit(name=name, checkins=frozenset())
    return [*habits, habit], habit


def mark_done(
    habits: list[Habit], raw_name: str, today: date
) -> tuple[list[Habit], MarkResult]:
    """Record a check-in for `today` on the matching habit.

    Returns a new list and MarkResult.MARKED, or the original list unchanged
    and MarkResult.ALREADY_DONE. Raises HabitNotFoundError if no habit
    matches (and InvalidNameError for an empty name).
    """
    name = normalize_name(raw_name)
    target = _find(habits, name)
    if target is None:
        raise HabitNotFoundError(name)
    if today in target.checkins:
        return list(habits), MarkResult.ALREADY_DONE
    updated = Habit(name=target.name, checkins=target.checkins | {today})
    new_habits = [updated if habit is target else habit for habit in habits]
    return new_habits, MarkResult.MARKED


def current_streak(checkins: frozenset[date], today: date) -> int:
    """Count consecutive days with a check-in, ending today or yesterday.

    If today has a check-in the streak includes it; otherwise it may end
    yesterday. Check-ins dated after today are ignored.
    """
    cursor = today if today in checkins else today - timedelta(days=1)
    streak = 0
    while cursor in checkins:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def list_status(habits: list[Habit], today: date) -> list[HabitStatus]:
    """Return one status row per habit, sorted by name ignoring case."""
    ordered = sorted(habits, key=lambda habit: habit.name.casefold())
    return [
        HabitStatus(
            name=habit.name,
            streak=current_streak(habit.checkins, today),
            done_today=today in habit.checkins,
        )
        for habit in ordered
    ]
