"""Constitution checks as tests (T16: C-1, C-3, C-5) and spec traceability (T18, spec §8).

The checks read the source with `ast`, so nothing in `habits/` is imported or run.
"""

import ast
import re
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PACKAGE = PROJECT_ROOT / "habits"
TESTS = PROJECT_ROOT / "tests"
SPEC = PROJECT_ROOT / "specs" / "001-habits-mvp" / "spec.md"

MODULES = sorted(PACKAGE.glob("*.py"))

# C-3: core.py must not do I/O, read the clock, or reach other layers.
CORE_FORBIDDEN_MODULES = {
    "argparse", "io", "json", "os", "pathlib", "shutil", "subprocess", "sys",
    "tempfile", "time", "habits.cli", "habits.storage",
}
CORE_FORBIDDEN_CALLS = {"print", "open", "input"}
CLOCK_ATTRIBUTES = {"today", "now", "utcnow"}

# C-5: ways of touching a file that only storage.py may use.
FILE_ACCESS_ATTRIBUTES = {
    "open", "fdopen", "read_text", "write_text", "read_bytes", "write_bytes",
}


def parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def imported_modules(tree: ast.Module) -> set[str]:
    """Full dotted names of every module imported (relative imports resolve to `habits`)."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = "habits" if node.level else (node.module or "")
            if node.level and node.module:
                base = f"habits.{node.module}"
            names.add(base)
            # `from habits import storage` imports the module habits.storage.
            names.update(f"{base}.{alias.name}" for alias in node.names)
    return names


def called_names(tree: ast.Module) -> set[str]:
    """Bare function names called directly, e.g. `print(...)`."""
    return {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }


def called_attributes(tree: ast.Module) -> set[str]:
    """Method/attribute names called, e.g. `date.today()` -> "today"."""
    return {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }


def test_package_has_the_planned_modules() -> None:
    """Plan §1: the checks below actually see the modules they are meant to guard."""
    assert {p.name for p in MODULES} >= {"__init__.py", "__main__.py", "cli.py", "core.py", "storage.py"}


# --- C-1: minimal stack ---


@pytest.mark.parametrize("module", MODULES, ids=lambda p: p.name)
def test_package_imports_only_standard_library_c1(module: Path) -> None:
    """C-1: `habits/` imports nothing outside the standard library (and itself)."""
    outside = {
        name
        for name in imported_modules(parse(module))
        if name.split(".")[0] not in sys.stdlib_module_names and name.split(".")[0] != "habits"
    }
    assert outside == set(), f"{module.name} imports non-standard modules: {sorted(outside)}"


# --- C-3: logic separate from UI ---


def test_core_imports_no_io_clock_or_other_layers_c3() -> None:
    """C-3: core.py doesn't import storage, cli, sys, argparse, json or I/O / clock modules."""
    imports = imported_modules(parse(PACKAGE / "core.py"))
    forbidden = {
        name for name in imports
        if name in CORE_FORBIDDEN_MODULES or name.split(".")[0] in CORE_FORBIDDEN_MODULES
    }
    assert forbidden == set(), f"core.py imports {sorted(forbidden)}"


def test_core_does_no_io_c3() -> None:
    """C-3: core.py never calls print, open or input."""
    calls = called_names(parse(PACKAGE / "core.py")) & CORE_FORBIDDEN_CALLS
    assert calls == set(), f"core.py calls {sorted(calls)}"


def test_core_never_reads_the_clock_c3() -> None:
    """C-3 / NFR-5: core.py never calls date.today(), datetime.now() or similar."""
    calls = called_attributes(parse(PACKAGE / "core.py")) & CLOCK_ATTRIBUTES
    assert calls == set(), f"core.py reads the clock via {sorted(calls)}"


# --- C-5: local JSON storage ---


@pytest.mark.parametrize(
    "module", [p for p in MODULES if p.name != "storage.py"], ids=lambda p: p.name
)
def test_only_storage_uses_json_or_files_c5(module: Path) -> None:
    """C-5: only storage.py imports json or opens/reads/writes files."""
    tree = parse(module)
    assert "json" not in imported_modules(tree), f"{module.name} imports json"
    assert "open" not in called_names(tree), f"{module.name} calls open()"
    file_calls = called_attributes(tree) & FILE_ACCESS_ATTRIBUTES
    assert file_calls == set(), f"{module.name} accesses files via {sorted(file_calls)}"


def test_storage_is_the_module_that_uses_json_c5() -> None:
    """C-5: sanity check that the json check above would catch real usage."""
    assert "json" in imported_modules(parse(PACKAGE / "storage.py"))


# --- T18: every RF and LC from the spec is referenced by a test (spec §8) ---


def spec_ids() -> list[str]:
    """Requirement and limit-case ids defined in the spec, e.g. RF-1.1 and LC-1."""
    text = SPEC.read_text(encoding="utf-8")
    ids = re.findall(r"^- (RF-\d+\.\d+|LC-\d+)\b", text, flags=re.MULTILINE)
    return sorted(set(ids), key=lambda i: (i[:2], [int(n) for n in re.findall(r"\d+", i)]))


def test_spec_defines_all_requirements_and_limit_cases() -> None:
    """Spec §4 and §6: the parser finds RF-1.1 to RF-4.4 and LC-1 to LC-12."""
    ids = spec_ids()
    assert sum(i.startswith("RF-") for i in ids) == 16
    assert {i for i in ids if i.startswith("LC-")} == {f"LC-{n}" for n in range(1, 13)}


@pytest.mark.parametrize("spec_id", spec_ids())
def test_every_spec_id_is_referenced_by_a_test(spec_id: str) -> None:
    """Spec §8: every RF and LC appears in at least one test name, id or docstring."""
    test_text = "\n".join(
        p.read_text(encoding="utf-8")
        for p in TESTS.glob("test_*.py")
        if p.name != Path(__file__).name
    )
    # Negative lookahead so LC-1 doesn't match LC-10, LC-11 or LC-12.
    pattern = re.escape(spec_id) + r"(?!\d)"
    assert re.search(pattern, test_text), f"{spec_id} is not referenced by any test"
