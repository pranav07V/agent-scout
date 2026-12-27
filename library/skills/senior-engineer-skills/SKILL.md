---
name: archaeology
description: >
  Find the truth about a rule or behaviour before changing it: evidence levels, a caller inventory,
  finding rule copies by shape not name. Load before changing old code, before consolidating, or
  when unsure how the system really behaves. (/nohell-dig scans all history; this digs one topic
  deep.)
license: MIT
---

# archaeology — before you change it, find out how it really is today

See principal-engineer § Overrides.

`search-first` comes before this skill: it is the broad, shallow pass (does it exist, was it decided,
what is installed). This skill is the deep dig into one rule.

The code you are reading only tells you **what the repo thinks the system is**, not what production
really does. This is especially true of systems that have had hotfixes applied directly on the
server, SPs that never went into git, and copied-and-renamed code.

The job of this skill is to **stop guessing**, not to make things pretty.

---

## Core rule: label the evidence level every time you describe system behaviour (AI-19)

```
PROD      real behaviour/data in the running system        most reliable
DB        schema / SPs / data on the real database
TEST      a test asserts it and that test actually passes
HISTORY   git log, change history, related commits
SOURCE    source code in the repo only
ASSUMED   guessed from names, patterns, experience         do not hand over work with this left open on anything important
```

**Do not say "the system works like this" on evidence below `DB`.** At `SOURCE`, say only "the code
in the repo says ...".

Why this strict: the repo and production can always drift apart. SPs edited in SSMS and never
committed (SQL-24), hotfixes never merged back (SHIP-10), a feature flag switching that code off, and
code that still exists but nothing calls any more.

**Quick ways to raise the evidence level:** check whether the definition in the DB matches the file
in the repo (`sys.sql_modules` against the file), compare the object's last-modified date with the
commit date, and check from the call graph whether it is really called.

---

## Procedure: investigate one topic to the end

### 1. Ask a question narrow enough to answer

"How does the system calculate tax?" cannot be answered. "Which tax rate does a sales document issued
on July 15 use, and if the rate changes today, does the old document change too?" can.

### 2. Find the owner of the truth, then find every copy

This is the heart of the work, and the step most often missed. Find the copies by shape, not by
name (see Rule-drift archaeology below).

### 3. Build a complete caller inventory before touching anything (SSOT-04)

- DB side: `sp_call_graph` in `detect-sqlserver.sql`
- Application side: search for the object name in source, in dynamic SQL (strings that assemble SP
  names), in config, in job schedulers, in report definitions
- External side: mobile apps, spreadsheets connected directly, an ERP, integrations via linked servers
- **Commonly forgotten:** a job set up on someone's own machine, and reports whose formulas a user
  copied into their own spreadsheet

If a name search finds suspiciously few hits, suspect dynamic calls first.

### 4. Confirm with real behaviour, not by reading

- Run each copy's formula against real historical data and compare the results row by row.
- All results match → an SSOT candidate that passes gate C1.
- Results differ → **stop**. This is a business question, not a technical one. Do not decide which
  copy is right yourself.

---

## Rule-drift archaeology — search by shape, not by name (LEG-16)

When people copy code they always rename it, but they **rarely change the shape of the rule**. So
searching by function name almost always misses copies. Search by these fingerprints instead:

| Fingerprint | What to search for | Why it works |
|---|---|---|
| Constants and thresholds | `0.07`, `1000`, `30`, `1.07`, credit-term days | Business numbers are rarely changed when copied |
| Status sets that appear together | `'01','02','99'` or the same `IN (1,3,5)` | A set of values is the rule's signature |
| The same CASE/IF structure | Same condition order and number of branches | Copiers do not reorder |
| Date boundaries | The same `DATEADD`, `EOMONTH`, `>= @from AND < @to` | Time-boundary logic is copied whole |
| Calculation formulas | The same order of multiply/divide/round | The order of operations is a signature |
| Sets of tables touched together | `duplicate_sp_dependencies` in `detect-sqlserver.sql` | Copies always touch the same data |
| File pairs routinely changed together | `cochange.csv` from `/nohell-dig` | If you must edit both every time, it is one rule |
| User-facing text | Duplicated error messages or labels | Messages are usually copied as whole sentences |

**Semantic drift** is the most painful case: the copies were identical, then someone edited one side
two years ago. Now they differ slightly and **both are in real use**. Only comparing results on real
data catches it. Reading the code side by side is not enough, because the difference usually hides in
a single condition.

When you find it, record straight away **how many rows the difference affects, and over what period**.
That number is what lets someone decide whether to correct history or leave it.

---

## Deliverable

Write to `docs/archaeology/<topic>.md`. It can be short but must contain:

```
Question:       <a question narrow enough to answer>
Answer:         <one sentence> [evidence level]
Owner:          <the object that should be the single source>
Copies found:   <list + where they differ + rows affected>
Callers:        <list + what has not been checked yet>
Unknown:        <what cannot be answered yet, and who to ask>
Ruled out:      <suspicions rejected + the mechanism that prevents them>
Next:           <the C cycle to open, or the question to ask a person>
```

**Do not fill the fields by guessing.** An honest "Unknown" is worth more than an invented answer,
because an invented answer gets used for real decisions.

---

## Keep what you ruled out, not only what you confirmed

Most investigation reports keep only what was found and drop what was checked and turned out not to
be the case. Yet the second saves repeated work more directly, because the thing that *looks like the
cause but is not* is exactly what the next person will walk into.

Each time you reject a suspicion, record three things:

```
Suspicion:     <what you thought was the problem, written so others would think so too>
How checked:   <command/file/data used to check, with evidence level>
Why not:       <the mechanism that prevents it, not just "tried and didn't see it">
```

**The "Why not" field is the most valuable.** "Tried and didn't see it" means you still do not know
why, and a small change in conditions tomorrow can bring it back. "It cannot happen because X enforces
it" is an answer that still holds next year, and it also says that if X is removed, the problem
returns at once.

Keep it in the same place as the investigation (`docs/archaeology/`), under its own heading, not in a
separate file. If a rejection later proves wrong, edit that line with the date and new evidence;
do not delete it. **A history of misunderstanding is data**, not an embarrassment.

### When the checker corrects the finder, record what was corrected

If two people (or two agents) split the work, one finding and one checking, and the checker finds the
conclusion right but **the cited evidence wrong**, write down that the conclusion rests on different
evidence from what was first offered. Do not absorb the correction silently.

What gets quoted in meetings is the *evidence*, not the conclusion. If the evidence is wrong but the
conclusion right, whoever quotes it will be caught out, and the correct conclusion gets dismissed with
it.

---

## Related

- `/nohell-dig` — digs the whole repo's history for recurring pain (backward-looking, wide). This
  skill digs one topic deep before acting (present-day, narrow).
- `detect-sqlserver.sql` — the current picture on the database side; use it to raise evidence from
  SOURCE to DB.
- `CONSOLIDATIONS.yaml` — where copies you find end up. Open a C cycle at status `C0` and leave the
  evidence field empty for a person to decide.
- `business-rules/SKILL.md` — once copies give different results, the question moves to the business
  side at once.
