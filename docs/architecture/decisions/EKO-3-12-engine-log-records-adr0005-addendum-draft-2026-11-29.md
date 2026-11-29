# EKO-3-12 — In-process log records, statement text, and the application engine's log boundary — ADR-0005 addendum draft — 2026-11-29

**Status:** Draft — pending approval
<!-- Only a human changes this status. The "Addendum text" section below is appended to ADR-0005
as a dated addendum (date = human acceptance) in this task's gate-3 documentation PR. This file is
never itself appended to or edited inside an accepted text. -->

## Context

EKO-3-12 (Issue #277) removes customer and staff values from SQLAlchemy's DEBUG result-row
records (`Row %r`, the whole row as the argument) of every engine the application builds. At
gate 1 the Product Owner answered two clarifications on the Issue:

- C-1 A: an in-process log record counts under ADR-0005-C3; "the record must not carry a customer
  value even at DEBUG".
- C-2 A: the boundary is every row read through the application engine, whatever the table.

What the accepted decisions already settle:

- ADR-0005 *What may appear in logs*: "**Never written to any log**, by any component, at any
  level, on any path, error paths included", followed by the never-list, which includes "SQL
  statement text and statement parameters, and a database error's detail".
- ADR-0005 addendum of 2026-11-02, *Lines of other libraries* (Q-5 A): "A record from a logger
  outside `app` and `app.*` is written with its format string as `msg`. Its arguments are never
  interpolated." "Loggers outside `app` are at `WARNING`, except `uvicorn.error` at `INFO`." "The
  logging configuration names no SQLAlchemy logger, because ADR-0002-C4 (as restated on
  2026-10-29) allows the text `sqlalchemy` only under `backend/app/data/`. SQLAlchemy's `echo`
  and `echo_pool` stay off."
- ADR-0005, the same addendum: "No log setting is read from the environment".
- ADR-0002-C4 as restated on 2026-10-29: "`grep -rl "sqlalchemy" backend/app` lists only files
  under the directory `backend/app/data/`".

What they leave open:

1. **Whether "log" includes the in-process record.** Every accepted rule and control on the
   backend's log speaks of the written line (ADR-0005-C2: "the marker appears in no line the
   backend logs"). Q-5 A makes the written line safe by never interpolating a foreign record's
   arguments; it does not claim the record itself is clean. C-1 A reads "any log" as the record.
   That reading is recorded only in an Issue unless it is recorded here.
2. **Statement text under that reading.** SQLAlchemy's statement record at INFO carries the SQL
   text as its message. Under C-1 A, keeping that record (EKO-3-12 K-03, Definition of done item 5:
   "the captured SQL text still contains the statement") keeps "SQL statement text" in a log,
   which the never-list forbids as written. The EKO-3-09 K-06 carrier (capabilities row on
   PRH-5) already asserts the lookup's SQL text among captured INFO records, and its mutation
   M-32 (a value interpolated into SQL text) is killed through that capture.
3. **Which engines the protection binds, and where it may live.** No accepted text names
   `hide_parameters` or the application engine as a log boundary; the capability register does
   (the EKO-3-06 K-07 row: "`hide_parameters` is set on the application engine only, the
   migration and revision-check engines binding no customer value").

## Decision (proposed)

### 1. A log is the record as well as the line (ADR-0005; adds a reading, C-1 A)

- In `backend`, `migrate`, `worker` and the operator seed, a log record of any logger (its
  message, its arguments and every attribute it carries) is a log under *What may appear in
  logs*, at any level that code or a test can set, whether or not a handler writes it.
- A rule of this decision is claimed to hold for records only where a control says so. At this
  date that is ADR-0005-C24 (below), for the result-row records of the application engine. The
  DEBUG records of other libraries (`psycopg`, `uvicorn`, `starlette`, `sqlalchemy.pool`) are not
  claimed; a value of the never-list found in one of them is a new Issue, and the task that finds
  it stops for the human. No test excludes a logger from a capture without that decision.
- The written line is unchanged: Q-5 A, the released levels and the line form stay as they are.

### 2. Statement text in an in-process record (ADR-0005; G-1)

Proposed, option A (a declared deviation: the never-list item is restated):

- The never-list item reads: "SQL statement text that holds a value of a request or of a row,
  statement parameters, and a database error's detail (PostgreSQL's `DETAIL` of a unique
  violation names the duplicated value, for example the NIP of a CUS-6 conflict)".
- SQL text that the application composes with every value sent as a bind parameter holds no such
  value, and may be in an in-process record of a SQLAlchemy engine logger at `INFO` or below.
  Its parameters are never in a record (`hide_parameters`, part 3).
- No written line holds statement text: SQLAlchemy loggers stay at `WARNING` in the released
  configuration, and no level is read from the environment. Raising a SQLAlchemy logger's level
  in released code is a change to this decision.
- PostgreSQL's own log is unchanged: it writes no statement text (*What each component may
  write*, ADR-0005-C3).

Options B and C are under *Options considered*.

### 3. The application engine is one log boundary; its protection lives in `data` (ADR-0005; adds a rule, C-2 A)

- Every engine built by the application's engine construction in `backend/app/data/` (reached
  through `Database.from_settings` by `backend`, `worker` and the operator seed) is created with
  statement parameters hidden and with no value of a row it returns in any log record of any
  level. That covers every table, and rows returned by a write as well as by a read.
- The protection lives under `backend/app/data/` (ADR-0002-C4). The logging configuration
  (`backend/app/core/logs.py`: `log_config` and `install_process_logging`) names no SQLAlchemy
  logger and sets no level for one; no level of a logger outside `app` changes; `echo` and
  `echo_pool` stay off. The protection changes what a log record carries, never the value a read
  returns to its caller and never a stored row, and it does not silence the engine's statement
  records (part 2).
- **Not this boundary:** the engine of `backend/migrations/env.py` and the revision-check engine
  of `backend/app/data/schema_revision.py`. They read revision identifiers and counts, which
  *What each component may write* allows the backend to write. A revision or check that reads a
  row holding personal data brings its engine into this boundary first, by addendum.

## Controls (proposed)

| Control | Acceptance criterion |
|---|---|
| ADR-0005-C24 | With every in-process logger at DEBUG, `sqlalchemy.engine` and its children included, a customer create, edit, read and list, and reads of staff, visit, session and login-transaction rows and of a table no store reads, through an engine built by `Database.from_settings`, leave no marker value in any captured record's message, arguments or attributes; the same run with the protection removed captures a result-row record holding a marker; at INFO the engine's records still hold each statement's SQL text with its parameters hidden; the API answers and every stored row are the same with the protection on and off; the logging configuration names no SQLAlchemy logger. |

## Options considered

### Statement text in an in-process record (G-1)

| Option | Cost | Closes off |
|---|---|---|
| **A. Restate the never-list item: statement text holding a value is never logged; bound-parameter SQL text may stay in an in-process INFO record** (proposed) | A declared deviation from accepted text. The safety of SQL text then rests on every value being a bind parameter, which only review and the EKO-3-09 static test (`test_eko309_qa_k02_no_sent_value_is_written_into_the_lookups_sql_text`) guard for the lookup, and nothing guards generically. | Nothing: K-03 and the EKO-3-09 K-06 statement assertion keep their carrier. |
| B. Keep the never-list as written: no statement text in any record either | The protection must also remove the SQL text from every engine record, or silence them; K-03 and Definition of done item 5 are inverted; the EKO-3-09 K-06 assertion on the lookup's SQL text becomes a violation, and the M-32 kill path (interpolated SQL text caught in the INFO capture) is lost. The task grows enough that a split is likely. | The in-process statement record as a diagnostic and as a non-vacuity check. |
| C. Record C-1 A for values only and read the statement-text item as written lines only, with no restatement | No text changes, but one list then means two things ("any log" is the record for some items and the line for others); a later task cannot tell which reading binds a new item. | A single reading of the never-list. |

### Where C-1 A is recorded

| Option | Cost | Closes off |
|---|---|---|
| **A. In this decision, as part 1** (proposed) | Every later task on a process of the backend reads "log" as the record; other libraries' DEBUG records become stated, unproven claims. | Nothing. |
| B. In Issue #277 only | No text changes; the registry says "line" while the tests of this task prove "record", and the next task does not know which binds. | A registry that matches its controls. |

## Changes to accepted decisions

- ADR-0005: part 1 adds a reading of *What may appear in logs*; part 2 under option A restates
  one never-list item and is a declared deviation; part 3 adds a rule and new control
  ADR-0005-C24. *Lines of other libraries*, the released levels, the line form and every other
  rule and control are unchanged.
- ADR-0002: unchanged. ADR-0002-C4 as restated on 2026-10-29 holds as it stands.

## Addendum text

### <date of acceptance> — In-process log records, statement text, and the application engine's log boundary

**Status:** Accepted <date> (gate 1 of EKO-3-12, Issue #277)<, as a declared deviation for the
never-list item on statement text — if option A of G-1 is chosen>.

**What it adds and restates.** The text of parts 1 to 3 of *Decision (proposed)* of
[`EKO-3-12-engine-log-records-adr0005-addendum-draft-2026-11-29.md`](EKO-3-12-engine-log-records-adr0005-addendum-draft-2026-11-29.md),
as the human decides them, and new control ADR-0005-C24. Every other rule and control of this
decision is unchanged.

**Why.** With the `sqlalchemy.engine` logger at DEBUG, the application engine's result-row
records carried whole rows holding customer and staff values, which a test capture or a handler
an operator adds reads (EKO-3-09 stop S-1, #254). The Product Owner's C-1 A and C-2 A make the
record and every row through the application engine the boundary; this addendum records that
reading so the decision matches the controls that prove it.
