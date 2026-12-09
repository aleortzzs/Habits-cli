"""Tests for habits.storage (Phase 2: T07-T09). Uses tmp_path, fixed dates."""

import json
import os
from datetime import date
from pathlib import Path

import pytest

from habits.core import Habit
from habits.storage import StorageError, load, save

D6 = date(2026, 12, 6)
D7 = date(2026, 12, 7)
D8 = date(2026, 12, 8)


def write_json(path: Path, document: object) -> None:
    path.write_text(json.dumps(document), encoding="utf-8")


# --- T07: load basics (RF-4.1, RF-4.2) ---


def test_load_missing_file_returns_empty_and_creates_nothing_lc9(tmp_path: Path) -> None:
    """LC-9 / RF-4.1: no saved data behaves as no habits; load never creates the file."""
    path = tmp_path / "habits.json"
    assert load(path) == []
    assert not path.exists()
    assert list(tmp_path.iterdir()) == []


def test_load_valid_file_returns_habits(tmp_path: Path) -> None:
    path = tmp_path / "habits.json"
    write_json(
        path,
        {
            "version": 1,
            "habits": [
                {"name": "Read books", "checkins": ["2026-12-06", "2026-12-08"]},
                {"name": "Walk", "checkins": []},
            ],
        },
    )
    assert load(path) == [
        Habit("Read books", frozenset({D6, D8})),
        Habit("Walk", frozenset()),
    ]


def test_load_empty_habit_list(tmp_path: Path) -> None:
    path = tmp_path / "habits.json"
    write_json(path, {"version": 1, "habits": []})
    assert load(path) == []


def test_load_accepts_future_checkins_lc12(tmp_path: Path) -> None:
    """LC-12: dates after today are kept on load (core ignores them)."""
    path = tmp_path / "habits.json"
    write_json(path, {"version": 1, "habits": [{"name": "Walk", "checkins": ["2099-01-01"]}]})
    assert load(path) == [Habit("Walk", frozenset({date(2099, 1, 1)}))]


def test_load_unreadable_path_raises_storage_error(tmp_path: Path) -> None:
    """RF-4.2: a path that exists but cannot be read as a file is an error, not []."""
    with pytest.raises(StorageError):
        load(tmp_path)  # a directory


# --- T08: strict validation on load (RF-4.2, LC-10) ---

VALID_HABIT = {"name": "Walk", "checkins": ["2026-12-08"]}

CORRUPT_CONTENTS: dict[str, bytes] = {
    "non_utf8": b'{"version": 1, "habits": [{"name": "Caf\xe9", "checkins": []}]}',
    "not_json": b"this is not json",
    "truncated_json": b'{"version": 1, "habits": [',
    "empty_file": b"",
    "duplicate_json_key": b'{"version": 1, "version": 1, "habits": []}',
}

CORRUPT_DOCUMENTS: dict[str, object] = {
    "top_level_list": [],
    "top_level_string": "habits",
    "missing_version": {"habits": []},
    "missing_habits": {"version": 1},
    "extra_top_key": {"version": 1, "habits": [], "extra": True},
    "version_2": {"version": 2, "habits": []},
    "version_0": {"version": 0, "habits": []},
    "version_string": {"version": "1", "habits": []},
    "version_float": {"version": 1.0, "habits": []},
    "version_bool": {"version": True, "habits": []},
    "habits_not_list": {"version": 1, "habits": {}},
    "habit_not_object": {"version": 1, "habits": ["Walk"]},
    "habit_missing_name": {"version": 1, "habits": [{"checkins": []}]},
    "habit_missing_checkins": {"version": 1, "habits": [{"name": "Walk"}]},
    "habit_extra_key": {"version": 1, "habits": [{**VALID_HABIT, "streak": 3}]},
    "name_not_string": {"version": 1, "habits": [{"name": 5, "checkins": []}]},
    "name_empty": {"version": 1, "habits": [{"name": "", "checkins": []}]},
    "name_whitespace": {"version": 1, "habits": [{"name": "   ", "checkins": []}]},
    "name_lowercase": {"version": 1, "habits": [{"name": "walk", "checkins": []}]},
    "name_not_lowercased": {"version": 1, "habits": [{"name": "Read Books", "checkins": []}]},
    "name_untrimmed": {"version": 1, "habits": [{"name": " Walk", "checkins": []}]},
    "duplicate_names": {"version": 1, "habits": [VALID_HABIT, VALID_HABIT]},
    "checkins_not_list": {"version": 1, "habits": [{"name": "Walk", "checkins": "2026-12-08"}]},
    "checkin_not_string": {"version": 1, "habits": [{"name": "Walk", "checkins": [20261208]}]},
    "checkin_bad_date": {"version": 1, "habits": [{"name": "Walk", "checkins": ["2026-02-30"]}]},
    "checkin_garbage": {"version": 1, "habits": [{"name": "Walk", "checkins": ["yesterday"]}]},
    "checkin_compact_format": {"version": 1, "habits": [{"name": "Walk", "checkins": ["20261208"]}]},
    "checkin_with_time": {
        "version": 1,
        "habits": [{"name": "Walk", "checkins": ["2026-12-08T10:00:00"]}],
    },
    "duplicate_checkins": {
        "version": 1,
        "habits": [{"name": "Walk", "checkins": ["2026-12-08", "2026-12-08"]}],
    },
}

ALL_CORRUPT: dict[str, bytes] = {
    **CORRUPT_CONTENTS,
    **{key: json.dumps(doc).encode("utf-8") for key, doc in CORRUPT_DOCUMENTS.items()},
}


@pytest.mark.parametrize("content", ALL_CORRUPT.values(), ids=ALL_CORRUPT.keys())
def test_load_corrupt_raises_and_leaves_bytes_unchanged_lc10(
    tmp_path: Path, content: bytes
) -> None:
    """RF-4.2 / LC-10: corrupt data raises StorageError and the file is not modified."""
    path = tmp_path / "habits.json"
    path.write_bytes(content)
    with pytest.raises(StorageError) as excinfo:
        load(path)
    assert str(excinfo.value)  # carries a reason for the CLI message
    assert path.read_bytes() == content
    assert list(tmp_path.iterdir()) == [path]


# --- T09: atomic save (RF-4.1, RF-4.3, NFR-4) ---


def test_save_then_load_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "habits.json"
    habits = [
        Habit("Read books", frozenset({D6, D7, D8})),
        Habit("Walk", frozenset()),
        Habit("10k steps", frozenset({date(2028, 2, 29)})),
    ]
    save(path, habits)
    assert load(path) == habits


def test_save_creates_file_on_first_change_rf41(tmp_path: Path) -> None:
    """RF-4.1: data is created on the first successful change."""
    path = tmp_path / "habits.json"
    save(path, [Habit("Walk")])
    assert path.exists()
    assert load(path) == [Habit("Walk")]


def test_save_writes_version_1_format_with_sorted_checkins(tmp_path: Path) -> None:
    path = tmp_path / "habits.json"
    save(path, [Habit("Walk", frozenset({D8, D6, D7}))])
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "version": 1,
        "habits": [{"name": "Walk", "checkins": ["2026-12-06", "2026-12-07", "2026-12-08"]}],
    }


def test_save_keeps_non_ascii_names(tmp_path: Path) -> None:
    path = tmp_path / "habits.json"
    save(path, [Habit("Café")])
    assert load(path) == [Habit("Café")]


def test_save_overwrites_previous_content(tmp_path: Path) -> None:
    path = tmp_path / "habits.json"
    save(path, [Habit("Walk")])
    save(path, [Habit("Walk", frozenset({D8})), Habit("Yoga")])
    assert load(path) == [Habit("Walk", frozenset({D8})), Habit("Yoga")]
    assert list(tmp_path.iterdir()) == [path]  # no temp files left behind


def test_save_failure_leaves_original_intact_rf43(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RF-4.3 / NFR-4: if the final replace fails, the old file is untouched and no temp remains."""
    path = tmp_path / "habits.json"
    save(path, [Habit("Walk", frozenset({D7}))])
    original = path.read_bytes()

    def failing_replace(src: object, dst: object) -> None:
        raise OSError("simulated crash")

    monkeypatch.setattr(os, "replace", failing_replace)
    with pytest.raises(OSError, match="simulated crash"):
        save(path, [Habit("Walk", frozenset({D7, D8})), Habit("Yoga")])

    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_save_failure_on_first_save_creates_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "habits.json"

    def failing_replace(src: object, dst: object) -> None:
        raise OSError("simulated crash")

    monkeypatch.setattr(os, "replace", failing_replace)
    with pytest.raises(OSError):
        save(path, [Habit("Walk")])
    assert list(tmp_path.iterdir()) == []
