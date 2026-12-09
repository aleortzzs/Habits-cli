# Spec 001: Habits MVP

## 1. Context and goal
A personal command-line tool to track daily habits. The user creates habits, marks them done each day, and sees how many consecutive days they have kept each one. It's a quick practice project: the goal is a minimal, reliable MVP with three commands (create, mark done, list).

## 2. Users
- A single person on their own computer, comfortable with a terminal. No accounts, no sharing, no network.

## 3. User stories
- US-1: As a user, I want to create a habit by name so I can start tracking it.
- US-2: As a user, I want to mark a habit as done today so my progress is recorded.
- US-3: As a user, I want to list my habits with their current streak and whether they're done today, so I know where I stand and what's pending.

## 4. Functional requirements

### RF-1 Create a habit (US-1)
- RF-1.1 WHEN the user creates a habit with a name, the system SHALL normalize the name by trimming surrounding whitespace, uppercasing the first character and lowercasing the rest.
- RF-1.2 WHEN the normalized name is not already in use, the system SHALL store the habit with no check-ins, confirm the creation by name, and exit with code 0.
- RF-1.3 IF the name is empty or only whitespace, THEN the system SHALL print an error on stderr, store nothing, and exit with code 1.
- RF-1.4 IF a habit with the same normalized name already exists, THEN the system SHALL print an error naming the existing habit on stderr, store nothing, and exit with code 1.

### RF-2 Mark a habit as done (US-2)
- RF-2.1 WHEN the user marks an existing habit as done, the system SHALL find the habit by normalized name (case-insensitive), record a check-in for today's local date, confirm it, and exit with code 0.
- RF-2.2 IF the habit already has a check-in for today, THEN the system SHALL leave the data unchanged, print a notice that it was already done today, and exit with code 0.
- RF-2.3 IF no habit matches the given name, THEN the system SHALL print an error on stderr, change nothing, and exit with code 1.
- RF-2.4 The system SHALL only record check-ins for today's date. Past or future dates can't be entered.

### RF-3 List habits (US-3)
- RF-3.1 WHEN the user lists habits, the system SHALL show every habit sorted alphabetically (case-insensitive), with its name, its current streak in days, and whether it is done today. It SHALL exit with code 0.
- RF-3.2 The current streak SHALL be the number of consecutive days with a check-in, ending today if today has one, or ending yesterday if today has none yet.
- RF-3.3 IF the most recent check-in is older than yesterday, or the habit has no check-ins, THEN the streak SHALL be 0.
- RF-3.4 WHEN there are no habits, the system SHALL print a message saying there are no habits yet (with a hint on how to create one) and exit with code 0.

### RF-4 Data and errors (all stories)
- RF-4.1 WHEN no saved data exists yet, the system SHALL behave as if there are no habits and SHALL create the data on the first successful change.
- RF-4.2 IF the saved data is unreadable or corrupt, THEN the system SHALL print an error on stderr, exit with code 1, and SHALL NOT modify or overwrite the data.
- RF-4.3 IF any command fails, THEN the system SHALL leave the stored data exactly as it was before the command.
- RF-4.4 IF a command or its arguments are missing or invalid, THEN the system SHALL print a usage message on stderr and exit with code 1.

## 5. Non-functional requirements
- NFR-1 Works fully offline and locally. Data stays on the user's machine.
- NFR-2 Every message the user sees is in English, short and clear about what happened.
- NFR-3 Each command finishes in under 1 second with up to 100 habits and 5 years of daily check-ins.
- NFR-4 Data survives between runs, and a failed or interrupted command never corrupts it.
- NFR-5 Results are deterministic for a given date, so streaks can be checked by tests that fix "today".

## 6. Limit cases
- LC-1 `"  read BOOKS "` is stored as `"Read books"`. Then creating `"READ books"` fails as a duplicate (RF-1.4).
- LC-2 Marking `"read books"` matches the habit `"Read books"` (RF-2.1).
- LC-3 Marking done twice on the same day leaves one check-in and a streak that doesn't change (RF-2.2).
- LC-4 Done yesterday and the day before, not today: streak 2, not done today. After marking today: streak 3, done today.
- LC-5 Done two days ago but not yesterday: streak 0 today, even before marking. After marking today: streak 1.
- LC-6 A habit that was just created has streak 0 and is not done today.
- LC-7 Streaks cross month and year boundaries and handle leap days (Feb 28 → Feb 29 → Mar 1; Dec 31 → Jan 1).
- LC-8 Day boundary: a check-in at 23:59 and another at 00:01 are two consecutive days (local date).
- LC-9 The first run with no saved data: list shows the empty message, and create works.
- LC-10 Corrupt data: every command fails with an error and the saved data stays byte-for-byte unchanged.
- LC-11 Names with leading digits or symbols (`"10k steps"`) are accepted. The first character has no uppercase, so only the rest is lowercased.
- LC-12 A check-in dated after today (clock moved backwards) is ignored: it doesn't count toward the streak or done-today, and it doesn't cause an error.

## 7. Out of scope (for now, possible later versions)
- Delete or rename a habit.
- Undo or remove a done mark.
- Check-in history and best/longest streak.
- Non-daily habits (weekly, N times per week).
- Marking past or future dates (backfill).
- Reminders, notifications, sync, multiple users, timezone settings.

## 8. Done criteria
- Every acceptance criterion in RF-1 to RF-4 has at least one automated test, and they all pass.
- All limit cases LC-1 to LC-12 are covered by tests.
- The three commands work end to end from a terminal on a clean machine, with no prior data.
- Every user-facing message is in English, and every error exits with code 1.
- Nothing listed in section 7 is implemented.

## 9. Open doubts
- Resolved: check-ins dated after "today" (system clock moved backwards) are ignored for the streak and done-today. They aren't an error and they're kept in the data (LC-12).
- Resolved: the list output shows a plain-text done marker (`[x]` done today, `[ ]` not yet), the name and the streak, in aligned columns, using "1 day" and "N days". The exact wording is fixed in the plan.
