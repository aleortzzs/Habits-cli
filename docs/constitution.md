# Constitution: habits-cli

Non-negotiable principles. A change that breaks any of them is not done.

1. **Minimal stack.** Python 3.12+ and the standard library only. pytest is the only dependency, and only for tests.
   *Check:* `habits/` imports nothing outside the standard library.
2. **Spec before code.** Every behavior is described in `specs/` before it is built. When the code and the spec disagree, the spec wins.
   *Check:* every CLI command traces back to a section of a spec.
3. **Logic separate from UI.** `core.py` holds the domain logic and does no I/O: no `print`, `input`, `open`, or system clock (today's date is passed in as an argument). `cli.py` only parses arguments, calls core, and prints.
   *Check:* `core.py` doesn't import `storage`, `sys`, or `argparse`.
4. **Tested logic.** Every public function in `core.py` has at least one pytest test, and streak tests include edge cases (gaps, same-day repeats). `pytest -q` passes before any code change is finished.
   *Check:* the test suite passes.
5. **Local JSON storage.** All data lives in one local JSON file, and only `storage.py` reads or writes it. Changing the JSON format means updating the spec first.
   *Check:* `storage.py` is the only module that uses `json` or `open`.
6. **English everywhere.** Identifiers, comments, and user-facing messages are in English.
   *Check:* code review.
