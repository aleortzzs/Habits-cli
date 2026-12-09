"""Tests for habits.cli (Phases 3-4: T10-T15, T17). Calls main() with fixed dates and tmp_path."""

import json
import os
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pytest

from habits import cli
from habits.core import Habit
from habits.storage import load, save

TODAY = date(2026, 12, 8)
PROG = "python -m habits"


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return tmp_path / "habits.json"


def run(
    capsys: pytest.CaptureFixture[str],
    data: Path,
    *argv: str,
    today: date = TODAY,
) -> tuple[int, str, str]:
    """Run main() and return (exit code, stdout, stderr)."""
    code = cli.main(list(argv), today=today, data_path=data)
    out, err = capsys.readouterr()
    return code, out, err


def days_ago(n: int) -> date:
    return TODAY - timedelta(days=n)


# --- T10: parser, main skeleton and data path (RF-4.4) ---


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param([], id="no_command"),
        pytest.param(["jump"], id="unknown_command"),
        pytest.param(["create"], id="create_without_name"),
        pytest.param(["done"], id="done_without_name"),
        pytest.param(["list", "extra"], id="list_with_extra_argument"),
        pytest.param(["--bogus"], id="unknown_option"),
    ],
)
def test_usage_errors_print_usage_and_exit_1_rf44(
    capsys: pytest.CaptureFixture[str], data: Path, argv: list[str]
) -> None:
    """RF-4.4: missing or invalid command/arguments -> usage on stderr, exit 1."""
    code, out, err = run(capsys, data, *argv)
    assert code == 1
    assert out == ""
    assert err.startswith(f"usage: {PROG}")
    assert "\nError: " in err
    assert not data.exists()


@pytest.mark.parametrize("argv", [["--help"], ["-h"], ["create", "--help"]])
def test_help_prints_usage_and_exits_0(
    capsys: pytest.CaptureFixture[str], data: Path, argv: list[str]
) -> None:
    code, out, err = run(capsys, data, *argv)
    assert code == 0
    assert out.startswith(f"usage: {PROG}")
    assert err == ""


def test_default_data_path_uses_env_var(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    target = tmp_path / "custom.json"
    monkeypatch.setenv("HABITS_FILE", str(target))
    assert cli.default_data_path() == target


@pytest.mark.parametrize("value", [None, ""])
def test_default_data_path_falls_back_to_home(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv("HABITS_FILE", raising=False)
    else:
        monkeypatch.setenv("HABITS_FILE", value)
    assert cli.default_data_path() == Path.home() / ".habits.json"


def test_main_uses_habits_file_when_no_data_path(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, data: Path
) -> None:
    monkeypatch.setenv("HABITS_FILE", str(data))
    assert cli.main(["create", "Walk"], today=TODAY) == 0
    assert load(data) == [Habit("Walk")]


# --- T11: create command (RF-1.1 to RF-1.4, RF-4.3) ---


def test_create_ok_normalizes_and_saves_rf11_rf12(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    """RF-1.1 / RF-1.2 / LC-1: name normalized, stored with no check-ins, confirmed, exit 0."""
    code, out, err = run(capsys, data, "create", "  read BOOKS ")
    assert (code, out, err) == (0, 'Created habit "Read books".\n', "")
    assert load(data) == [Habit("Read books", frozenset())]


def test_create_joins_multiple_words(capsys: pytest.CaptureFixture[str], data: Path) -> None:
    code, out, _ = run(capsys, data, "create", "read", "books")
    assert code == 0
    assert out == 'Created habit "Read books".\n'


def test_create_name_with_leading_digit_lc11(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    """LC-11: "10k STEPS" is accepted as "10k steps"."""
    code, out, _ = run(capsys, data, "create", "10k STEPS")
    assert code == 0
    assert out == 'Created habit "10k steps".\n'


@pytest.mark.parametrize("name", ["", "   "])
def test_create_empty_name_fails_and_stores_nothing_rf13(
    capsys: pytest.CaptureFixture[str], data: Path, name: str
) -> None:
    """RF-1.3: empty or whitespace name -> stderr error, nothing stored, exit 1."""
    code, out, err = run(capsys, data, "create", name)
    assert (code, out, err) == (1, "", "Error: habit name cannot be empty.\n")
    assert not data.exists()


def test_create_empty_name_leaves_existing_file_bytes_rf43(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    save(data, [Habit("Walk")])
    before = data.read_bytes()
    code, _, _ = run(capsys, data, "create", " ")
    assert code == 1
    assert data.read_bytes() == before


def test_create_duplicate_fails_naming_existing_rf14(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    """RF-1.4 / RF-4.3: duplicate in another case names the existing habit; file unchanged."""
    save(data, [Habit("Read books", frozenset({days_ago(1)}))])
    before = data.read_bytes()
    code, out, err = run(capsys, data, "create", "READ books")
    assert (code, out, err) == (1, "", 'Error: habit "Read books" already exists.\n')
    assert data.read_bytes() == before


# --- T12: done command (RF-2.1 to RF-2.4, RF-4.3) ---


def test_done_ok_records_today_and_prints_streak_rf21(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    """RF-2.1 / RF-2.4 / LC-2 / LC-4: case-insensitive match, today recorded, streak shown."""
    save(data, [Habit("Read books", frozenset({days_ago(1), days_ago(2)}))])
    code, out, err = run(capsys, data, "done", "rEAD", "BOOKS")
    assert (code, out, err) == (0, 'Marked "Read books" as done today. Streak: 3 days.\n', "")
    assert load(data) == [Habit("Read books", frozenset({TODAY, days_ago(1), days_ago(2)}))]


def test_done_first_checkin_says_1_day(capsys: pytest.CaptureFixture[str], data: Path) -> None:
    save(data, [Habit("Walk")])
    code, out, _ = run(capsys, data, "done", "walk")
    assert code == 0
    assert out == 'Marked "Walk" as done today. Streak: 1 day.\n'


def test_done_after_gap_restarts_streak_lc5(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    """LC-5: a missed yesterday means today starts a new streak of 1."""
    save(data, [Habit("Walk", frozenset({days_ago(2), days_ago(3)}))])
    _, out, _ = run(capsys, data, "done", "Walk")
    assert out == 'Marked "Walk" as done today. Streak: 1 day.\n'


def test_done_twice_same_day_does_not_rewrite_file_rf22(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    """RF-2.2 / LC-3: already done today -> notice on stdout, exit 0, file untouched."""
    save(data, [Habit("Walk", frozenset({TODAY}))])
    before = data.read_bytes()
    before_mtime = data.stat().st_mtime_ns
    code, out, err = run(capsys, data, "done", "walk")
    assert (code, out, err) == (0, '"Walk" is already done today.\n', "")
    assert data.read_bytes() == before
    assert data.stat().st_mtime_ns == before_mtime


def test_done_unknown_habit_fails_rf23(capsys: pytest.CaptureFixture[str], data: Path) -> None:
    """RF-2.3 / RF-4.3: unknown name -> stderr error with hint, exit 1, file unchanged."""
    save(data, [Habit("Walk")])
    before = data.read_bytes()
    code, out, err = run(capsys, data, "done", "swim")
    assert code == 1
    assert out == ""
    assert err == f'Error: no habit named "Swim". Run "{PROG} list" to see your habits.\n'
    assert data.read_bytes() == before


def test_done_unknown_habit_with_no_data_creates_no_file(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    code, _, _ = run(capsys, data, "done", "Swim")
    assert code == 1
    assert not data.exists()


def test_done_whitespace_name_fails(capsys: pytest.CaptureFixture[str], data: Path) -> None:
    save(data, [Habit("Walk")])
    code, _, err = run(capsys, data, "done", "  ")
    assert code == 1
    assert err == "Error: habit name cannot be empty.\n"


def test_done_on_consecutive_days_lc8(capsys: pytest.CaptureFixture[str], data: Path) -> None:
    """LC-8: done on Dec 8 then on Dec 9 -> streak 2."""
    save(data, [Habit("Walk")])
    _, out1, _ = run(capsys, data, "done", "Walk", today=date(2026, 12, 8))
    _, out2, _ = run(capsys, data, "done", "Walk", today=date(2026, 12, 9))
    assert out1 == 'Marked "Walk" as done today. Streak: 1 day.\n'
    assert out2 == 'Marked "Walk" as done today. Streak: 2 days.\n'
    assert load(data) == [Habit("Walk", frozenset({date(2026, 12, 8), date(2026, 12, 9)}))]


# --- T13: list command (RF-3.1 to RF-3.4, RF-4.1) ---


def test_list_layout_sorted_and_aligned_rf31(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    """RF-3.1 / RF-3.2 / RF-3.3: exact layout from Plan §5, sorted case-insensitively."""
    save(
        data,
        [
            Habit("Yoga", frozenset({days_ago(5)})),
            Habit("Walk", frozenset({days_ago(1)})),
            Habit("Read books", frozenset({TODAY, days_ago(1), days_ago(2)})),
        ],
    )
    before = data.read_bytes()
    code, out, err = run(capsys, data, "list")
    assert code == 0
    assert err == ""
    assert out == (
        "[x] Read books  3 days\n"
        "[ ] Walk        1 day\n"
        "[ ] Yoga        0 days\n"
    )
    assert data.read_bytes() == before  # list never writes


def test_list_ignores_future_checkins_lc12(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    """LC-12: a check-in after today doesn't count as done today or toward the streak."""
    save(data, [Habit("Walk", frozenset({TODAY + timedelta(days=1)}))])
    _, out, _ = run(capsys, data, "list")
    assert out == "[ ] Walk  0 days\n"


def test_list_first_run_shows_empty_message_and_creates_no_file_lc9(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    """LC-9 / RF-3.4 / RF-4.1: first run lists nothing, creates no file; create then works."""
    code, out, err = run(capsys, data, "list")
    assert (code, out, err) == (0, f"No habits yet. Create one with: {PROG} create <name>\n", "")
    assert not data.exists()

    assert run(capsys, data, "create", "Walk")[0] == 0
    assert data.exists()
    _, out, _ = run(capsys, data, "list")
    assert out == "[ ] Walk  0 days\n"


def test_list_empty_habit_file_shows_empty_message_rf34(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    save(data, [])
    _, out, _ = run(capsys, data, "list")
    assert out == f"No habits yet. Create one with: {PROG} create <name>\n"


# --- T14: corrupt data in every command (RF-4.2, RF-4.3, LC-10) ---

CORRUPT = {
    "not_json": b"{ not json",
    "wrong_version": json.dumps({"version": 2, "habits": []}).encode(),
    "non_utf8": b"\xff\xfe\x00",
}


@pytest.mark.parametrize("content", CORRUPT.values(), ids=CORRUPT.keys())
@pytest.mark.parametrize(
    "argv",
    [["create", "Swim"], ["done", "Walk"], ["list"]],
    ids=["create", "done", "list"],
)
def test_corrupt_data_fails_every_command_and_keeps_bytes_lc10(
    capsys: pytest.CaptureFixture[str], data: Path, argv: list[str], content: bytes
) -> None:
    """RF-4.2 / RF-4.3 / LC-10: error on stderr, exit 1, file byte-for-byte unchanged."""
    data.write_bytes(content)
    code, out, err = run(capsys, data, *argv)
    assert code == 1
    assert out == ""
    assert err.startswith(f"Error: cannot read {data}: ")
    assert err.endswith(". The file was not changed.\n")
    assert data.read_bytes() == content
    assert list(data.parent.iterdir()) == [data]


# --- Pure formatting helpers ---


@pytest.mark.parametrize(("count", "text"), [(0, "0 days"), (1, "1 day"), (2, "2 days")])
def test_format_days(count: int, text: str) -> None:
    assert cli.format_days(count) == text


# --- T15: entry point, end-to-end smoke test (spec §8: RF-1.2, RF-2.1, RF-3.1) ---

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def run_module(data: Path, *argv: str) -> subprocess.CompletedProcess[str]:
    """Run `python -m habits <argv>` in a real subprocess with HABITS_FILE=data."""
    env = {**os.environ, "HABITS_FILE": str(data)}
    return subprocess.run(
        [sys.executable, "-m", "habits", *argv],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_end_to_end_create_done_list_rf12_rf21_rf31(data: Path) -> None:
    """RF-1.2 / RF-2.1 / RF-3.1 / LC-9: the three commands work end to end with no prior data."""
    assert not data.exists()

    created = run_module(data, "create", "read", "BOOKS")
    assert (created.returncode, created.stdout, created.stderr) == (
        0,
        'Created habit "Read books".\n',
        "",
    )

    done = run_module(data, "done", "read books")
    assert (done.returncode, done.stdout, done.stderr) == (
        0,
        'Marked "Read books" as done today. Streak: 1 day.\n',
        "",
    )

    listed = run_module(data, "list")
    assert (listed.returncode, listed.stdout, listed.stderr) == (0, "[x] Read books  1 day\n", "")

    assert [h.name for h in load(data)] == ["Read books"]


def test_end_to_end_errors_exit_1_rf23_rf44(data: Path) -> None:
    """RF-2.3 / RF-4.4: errors from the real process exit with code 1 and write to stderr."""
    unknown = run_module(data, "done", "swim")
    assert unknown.returncode == 1
    assert unknown.stdout == ""
    assert unknown.stderr.startswith('Error: no habit named "Swim".')

    usage = run_module(data)
    assert usage.returncode == 1
    assert usage.stderr.startswith(f"usage: {PROG}")
    assert not data.exists()


# --- T17: performance (NFR-3) ---


def test_list_with_100_habits_and_5_years_is_fast_nfr3(
    capsys: pytest.CaptureFixture[str], data: Path
) -> None:
    """NFR-3: load + list with 100 habits x 1,825 daily check-ins finishes in under 1 s."""
    five_years = frozenset(TODAY - timedelta(days=n) for n in range(1825))
    save(data, [Habit(name=f"Habit {i:03d}", checkins=five_years) for i in range(100)])

    start = time.perf_counter()
    code, out, err = run(capsys, data, "list")
    elapsed = time.perf_counter() - start

    assert (code, err) == (0, "")
    lines = out.splitlines()
    assert len(lines) == 100
    assert lines[0] == "[x] Habit 000  1825 days"
    assert elapsed < 1.0, f"list took {elapsed:.3f} s"


# --- Write errors and Unicode output (Plan §5 "cannot save" row, D12; RF-4.3, NFR-2) ---


def test_create_in_missing_folder_fails_cleanly_rf43(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """RF-4.3 / NFR-2: a save error is a short stderr message, exit 1, and nothing is created."""
    data = tmp_path / "missing" / "habits.json"
    code, out, err = run(capsys, data, "create", "Walk")
    assert code == 1
    assert out == ""
    assert err.startswith(f"Error: cannot save {data}: ")
    assert err.endswith(". The file was not changed.\n")
    assert "Traceback" not in err
    assert not data.parent.exists()


def test_done_save_failure_keeps_file_bytes_rf43(
    capsys: pytest.CaptureFixture[str], data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RF-4.3: if writing fails (e.g. no permission), done exits 1 and the file is unchanged."""
    save(data, [Habit("Walk")])
    before = data.read_bytes()

    def deny(*args: object, **kwargs: object) -> None:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(os, "replace", deny)
    code, out, err = run(capsys, data, "done", "walk")
    assert code == 1
    assert out == ""
    assert err == f"Error: cannot save {data}: Permission denied. The file was not changed.\n"
    assert data.read_bytes() == before
    assert list(data.parent.iterdir()) == [data]


def test_non_ascii_names_print_on_a_legacy_code_page_rf12_rf31(data: Path) -> None:
    """RF-1.2 / RF-3.1 / Plan D12: piped output on a legacy code page still prints any name."""
    env = {**os.environ, "HABITS_FILE": str(data), "PYTHONIOENCODING": "cp1252"}

    def run_bytes(*argv: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(
            [sys.executable, "-m", "habits", *argv],
            cwd=PROJECT_ROOT, env=env, capture_output=True, timeout=30,
        )

    created = run_bytes("create", "ñandú 読書")
    assert created.returncode == 0, created.stderr.decode("utf-8", "replace")
    assert created.stdout.decode("utf-8").strip() == 'Created habit "Ñandú 読書".'

    listed = run_bytes("list")
    assert listed.returncode == 0, listed.stderr.decode("utf-8", "replace")
    assert listed.stdout.decode("utf-8").strip() == "[ ] Ñandú 読書  0 days"
