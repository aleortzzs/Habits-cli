"""Unit tests for habits.core (Phase 1: T02-T06). No files, fixed dates."""

from datetime import date, timedelta

import pytest

from habits.core import (
    DuplicateHabitError,
    Habit,
    HabitError,
    HabitNotFoundError,
    HabitStatus,
    InvalidNameError,
    MarkResult,
    create_habit,
    current_streak,
    list_status,
    mark_done,
    normalize_name,
)

TODAY = date(2026, 12, 8)


def days_ago(n: int, today: date = TODAY) -> date:
    return today - timedelta(days=n)


# --- T02: domain types and normalize_name (RF-1.1, RF-1.3) ---


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  read BOOKS ", "Read books"),  # LC-1
        ("10k STEPS", "10k steps"),  # LC-11
        ("walk", "Walk"),
        ("W", "W"),
        ("\tyOGA\n", "Yoga"),
    ],
)
def test_normalize_name_rf_1_1(raw: str, expected: str) -> None:
    """RF-1.1, LC-1, LC-11: trim, first char upper, rest lower."""
    assert normalize_name(raw) == expected


@pytest.mark.parametrize("raw", ["", " ", "   \t\n "])
def test_normalize_name_empty_raises_rf_1_3(raw: str) -> None:
    """RF-1.3: empty or whitespace-only names are rejected."""
    with pytest.raises(InvalidNameError):
        normalize_name(raw)


def test_domain_errors_share_base_class() -> None:
    """The CLI catches HabitError to map every domain error to exit 1."""
    assert issubclass(InvalidNameError, HabitError)
    assert issubclass(DuplicateHabitError, HabitError)
    assert issubclass(HabitNotFoundError, HabitError)


# --- T03: create_habit (RF-1.2, RF-1.4) ---


def test_create_habit_adds_normalized_habit_without_checkins_rf_1_2() -> None:
    """RF-1.2, LC-6: a new habit has its normalized name and no check-ins."""
    habits, habit = create_habit([], "  read BOOKS ")
    assert habit == Habit(name="Read books", checkins=frozenset())
    assert habits == [habit]


def test_create_habit_duplicate_different_case_lc_1_rf_1_4() -> None:
    """RF-1.4, LC-1: "READ books" duplicates "Read books"; error names the existing habit."""
    habits, _ = create_habit([], "  read BOOKS ")
    with pytest.raises(DuplicateHabitError) as exc_info:
        create_habit(habits, "READ books")
    assert exc_info.value.existing_name == "Read books"


def test_create_habit_empty_name_rf_1_3() -> None:
    """RF-1.3: create_habit rejects an empty name."""
    with pytest.raises(InvalidNameError):
        create_habit([], "   ")


def test_create_habit_does_not_mutate_input() -> None:
    """Pure function: the input list is left as it was."""
    original = [Habit(name="Walk")]
    snapshot = list(original)
    new_habits, _ = create_habit(original, "yoga")
    assert original == snapshot
    assert new_habits is not original
    assert [h.name for h in new_habits] == ["Walk", "Yoga"]


def test_create_habit_does_not_mutate_input_on_duplicate() -> None:
    """RF-4.3: a failed create leaves the input untouched."""
    original = [Habit(name="Walk")]
    snapshot = list(original)
    with pytest.raises(DuplicateHabitError):
        create_habit(original, "WALK")
    assert original == snapshot


# --- T04: current_streak (RF-3.2, RF-3.3) ---


@pytest.mark.parametrize(
    ("checkins", "today", "expected"),
    [
        pytest.param(set(), TODAY, 0, id="LC-6 no check-ins"),
        pytest.param({days_ago(1), days_ago(2)}, TODAY, 2, id="LC-4 yesterday and day before"),
        pytest.param({TODAY, days_ago(1), days_ago(2)}, TODAY, 3, id="LC-4 plus today"),
        pytest.param({days_ago(2)}, TODAY, 0, id="LC-5 gap yesterday"),
        pytest.param({TODAY, days_ago(2)}, TODAY, 1, id="LC-5 today after gap"),
        pytest.param({days_ago(10)}, TODAY, 0, id="RF-3.3 old check-in"),
        pytest.param({TODAY}, TODAY, 1, id="today only"),
        pytest.param({days_ago(1)}, TODAY, 1, id="yesterday only"),
        pytest.param(
            {TODAY, days_ago(1), days_ago(3), days_ago(4), days_ago(5)},
            TODAY,
            2,
            id="gap stops the count",
        ),
        pytest.param(
            {date(2028, 2, 28), date(2028, 2, 29), date(2028, 3, 1)},
            date(2028, 3, 1),
            3,
            id="LC-7 leap day",
        ),
        pytest.param(
            {date(2026, 12, 31), date(2027, 1, 1)},
            date(2027, 1, 1),
            2,
            id="LC-7 year boundary",
        ),
        pytest.param(
            {date(2026, 11, 30), date(2026, 12, 1)},
            date(2026, 12, 1),
            2,
            id="LC-7 month boundary",
        ),
        pytest.param({TODAY + timedelta(days=1)}, TODAY, 0, id="LC-12 future only"),
        pytest.param(
            {days_ago(1), TODAY + timedelta(days=1)},
            TODAY,
            1,
            id="LC-12 future ignored",
        ),
    ],
)
def test_current_streak_rf_3_2_rf_3_3(
    checkins: set[date], today: date, expected: int
) -> None:
    """RF-3.2, RF-3.3: streak ends today or yesterday; otherwise 0."""
    assert current_streak(frozenset(checkins), today) == expected


def test_current_streak_consecutive_local_dates_lc_8() -> None:
    """LC-8: check-ins on two consecutive local dates count as two days."""
    checkins = frozenset({date(2026, 12, 8), date(2026, 12, 9)})
    assert current_streak(checkins, date(2026, 12, 9)) == 2


# --- T05: mark_done (RF-2.1 to RF-2.4) ---


def test_mark_done_case_insensitive_match_lc_2_rf_2_1() -> None:
    """RF-2.1, LC-2: "read books" matches "Read books" and records today."""
    habits = [Habit(name="Read books")]
    new_habits, result = mark_done(habits, "read books", TODAY)
    assert result is MarkResult.MARKED
    assert new_habits == [Habit(name="Read books", checkins=frozenset({TODAY}))]


def test_mark_done_twice_same_day_lc_3_rf_2_2() -> None:
    """RF-2.2, LC-3: second mark the same day is ALREADY_DONE with one check-in."""
    habits, _ = mark_done([Habit(name="Walk")], "walk", TODAY)
    again, result = mark_done(habits, "WALK", TODAY)
    assert result is MarkResult.ALREADY_DONE
    assert again == habits
    assert again[0].checkins == frozenset({TODAY})
    assert current_streak(again[0].checkins, TODAY) == 1


def test_mark_done_unknown_name_rf_2_3() -> None:
    """RF-2.3: an unknown name raises HabitNotFoundError."""
    with pytest.raises(HabitNotFoundError) as exc_info:
        mark_done([Habit(name="Walk")], "swim", TODAY)
    assert exc_info.value.name == "Swim"


def test_mark_done_empty_name_raises() -> None:
    """An empty name can't match a habit."""
    with pytest.raises(InvalidNameError):
        mark_done([Habit(name="Walk")], "  ", TODAY)


def test_mark_done_records_only_today_rf_2_4() -> None:
    """RF-2.4: only the passed-in today is added; other check-ins are kept."""
    existing = frozenset({days_ago(1), days_ago(2)})
    habits = [Habit(name="Walk", checkins=existing)]
    new_habits, _ = mark_done(habits, "walk", TODAY)
    assert new_habits[0].checkins - existing == {TODAY}


def test_mark_done_streak_progression_lc_4_and_lc_5() -> None:
    """LC-4: streak 2 -> 3 after marking. LC-5: streak 0 -> 1 after marking."""
    lc4 = [Habit(name="A", checkins=frozenset({days_ago(1), days_ago(2)}))]
    assert current_streak(lc4[0].checkins, TODAY) == 2
    lc4, _ = mark_done(lc4, "a", TODAY)
    assert current_streak(lc4[0].checkins, TODAY) == 3

    lc5 = [Habit(name="B", checkins=frozenset({days_ago(2)}))]
    assert current_streak(lc5[0].checkins, TODAY) == 0
    lc5, _ = mark_done(lc5, "b", TODAY)
    assert current_streak(lc5[0].checkins, TODAY) == 1


def test_mark_done_does_not_mutate_input() -> None:
    """Pure function: input list and other habits are unchanged."""
    walk = Habit(name="Walk")
    yoga = Habit(name="Yoga", checkins=frozenset({days_ago(1)}))
    original = [walk, yoga]
    new_habits, _ = mark_done(original, "walk", TODAY)
    assert original == [walk, yoga]
    assert walk.checkins == frozenset()
    assert new_habits[1] is yoga
    assert [h.name for h in new_habits] == ["Walk", "Yoga"]


# --- T06: list_status (RF-3.1) ---


def test_list_status_sorted_case_insensitively_rf_3_1() -> None:
    """RF-3.1: rows are sorted alphabetically ignoring case."""
    habits = [Habit(name="Yoga"), Habit(name="10k steps"), Habit(name="Read books"), Habit(name="Walk")]
    names = [row.name for row in list_status(habits, TODAY)]
    assert names == ["10k steps", "Read books", "Walk", "Yoga"]


def test_list_status_case_insensitive_order_with_mixed_case() -> None:
    """RF-3.1: sorting uses casefold, not raw code points."""
    # Built directly (bypassing normalization) so case actually differs.
    habits = [Habit(name="beta"), Habit(name="Alpha"), Habit(name="Gamma")]
    assert [row.name for row in list_status(habits, TODAY)] == ["Alpha", "beta", "Gamma"]


def test_list_status_streak_and_done_today_rf_3_1() -> None:
    """RF-3.1, LC-6, LC-12: each row has the right streak and done-today flag."""
    habits = [
        Habit(name="Read books", checkins=frozenset({TODAY, days_ago(1), days_ago(2)})),
        Habit(name="Walk", checkins=frozenset({days_ago(1)})),
        Habit(name="Yoga"),
        Habit(name="Zen", checkins=frozenset({TODAY + timedelta(days=1)})),
    ]
    assert list_status(habits, TODAY) == [
        HabitStatus(name="Read books", streak=3, done_today=True),
        HabitStatus(name="Walk", streak=1, done_today=False),
        HabitStatus(name="Yoga", streak=0, done_today=False),
        HabitStatus(name="Zen", streak=0, done_today=False),
    ]


def test_list_status_empty() -> None:
    """No habits gives no rows."""
    assert list_status([], TODAY) == []


def test_list_status_does_not_mutate_input() -> None:
    """Pure function: input order is preserved."""
    habits = [Habit(name="Walk"), Habit(name="Alpha")]
    list_status(habits, TODAY)
    assert [h.name for h in habits] == ["Walk", "Alpha"]
