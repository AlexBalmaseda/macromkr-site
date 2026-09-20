# Threshold

**Decide your red lines before you need them.**

A private, local-first early-warning tool for households whose safety depends on
political conditions. It watches the public record for the administrative steps
that historically precede persecution, matches them against a household profile
that never leaves your machine, and holds you to decisions you made while calm.

Built for the mixed-status case: a family where one member is a citizen, another
is a dual national, and another is neither — and where the household can only
move as fast as its most constrained member.

---

## What this is, and what it refuses to be

**It is not a risk score.** A percentage invites a family to argue about whether
it is high enough yet, and normalcy bias wins that argument every time. That is
how people stayed in 1937.

**It will never tell you that you are safe.** The best it says is "none of the
conditions you wrote down have been met by the documents you ingested and
confirmed." That is a statement about your rules and your data, not about the
world.

**It has no politics of its own.** The detection rules describe *kinds of
government action* — registries, removal of hearings, exit restrictions. They
name no party, no person and no ideology, and they fire identically regardless of
who acted. Everything the tool reports comes from public records you chose to
ingest and findings you personally confirmed.

**It is not legal advice.** Nothing here tells you which immigration stream you
qualify for. Get a lawyer; the tool's own default plan puts "engage a lawyer"
first on the critical path for exactly this reason.

It does three things:

1. **A tripwire register.** Conditions written in advance, each paired with an
   action already decided. When one fires, the decision has been made.
2. **Per-person exposure.** The same government action lands differently on a
   birth citizen, a naturalized citizen and a permanent resident. The tool scores
   each member separately and reports the household by its worst-placed member.
3. **The lead-time gap.** How long your exit actually takes versus how long you
   assume you have. If your paperwork runs eight months and your tripwire fires
   with three left, the tripwire was decorative.

The reasoning behind every indicator is in **[HISTORY.md](HISTORY.md)** — the
1933–1941 sequence, Évian and the *St. Louis*, the FBI detention index, Rwandan
identity cards, and what each translates to today.

---

## Privacy design

Your household profile — who is exposed, where you would go — is the most
sensitive data this tool touches. Three properties, in order of importance:

**1. No user-specific queries, ever.** This is the one that matters most and the
one most tools get wrong. Searching a server for "enforcement activity in my
county" tells that server, its logs, its CDN and everyone on the path exactly who
and where you are. Threshold pulls **bulk national records** — every Federal
Register document in a date range, no search terms — and does all matching
locally. `sources/base.py` refuses to register a connector that would do
otherwise, and a test enforces it.

**2. The profile is encrypted at rest.** AES-256-GCM, key derived by scrypt from
your passphrase. No recovery mechanism, deliberately. A separate SQLite database
holds the government documents and rule matches, which are public and boring —
so an unlocked database reveals nothing about you.

**3. Nothing is transmitted, ever.** No accounts, no sync, no telemetry, no
analytics. The dashboard is a local file with no external fonts, scripts or
images. The only outbound traffic in the entire project is fetching public
records by date.

**What encryption does not protect you from**, and you should assume it never
will: anyone who can compel or observe your passphrase. Encryption is not a
defence against a person with authority over you standing in the room. If that is
your threat model, the honest answer is that a file on a laptop is the wrong
place for this — keep the plan in your head and the paperwork with a lawyer.

---

## Quickstart

```bash
cd threshold
pip install cryptography          # the only dependency

# Read the framework first — the tripwires mean nothing without it
python -m threshold ladder
python -m threshold ladder exit_restriction

# See it work on a fictional country with a scripted 18-month escalation
python -m threshold demo

# Your own vault
python -m threshold init
python -m threshold profile --edit > mine.json
#   ... edit, using pseudonyms and county-level location ...
python -m threshold profile --import mine.json

# Pull public records and match them locally
python -m threshold ingest --source federal_register --since 2026-08-01
python -m threshold review                 # read them yourself
python -m threshold confirm 3 7 12         # only confirmed findings count
python -m threshold status

# The dashboard (writes an unencrypted file — delete it afterwards)
python -m threshold export --i-understand
python -m http.server -d ui 8000

python run_tests.py                        # 144 tests
```

---

## How it works

### 1. The ladder

Nine indicators, ordered by how early they appear, not by how alarming they
sound. Violence is near the bottom because by the time violence is your signal,
the signal is no longer useful.

| Indicator | Question | Lead time |
|---|---|---|
| Categorization | Is a new official category being created that includes someone here? | 2–8 years |
| Due process removal | Is a class of people being moved outside ordinary legal protection? | 1–5 years |
| Status revocation ⚑ | Are existing legal statuses being reopened or revoked? | 1–4 years |
| **Exit restriction** ⚑ | Is leaving getting harder, costlier, or conditional on permission? | **months** |
| Enforcement capacity | Is the machinery to detain or remove people at scale being built? | 1–3 years |
| Local enforcement | Is this happening where we actually live? | days–weeks |
| Official rhetoric | Are officials describing us as a contaminant or an enemy within? | 1–5 years |
| Non-state violence | Are organized groups targeting people like us — and is anyone stopping them? | weeks–months |
| Guardrail erosion | Do the mechanisms that could reverse any of this still work? | 1–5 years |

⚑ degrades your ability to leave. Those rungs are weighted highest, because
every other harm on this list is survivable and that one is not.

### 2. Matching, with a human gate

Rules in `threshold/data/rules.json` — readable, editable JSON, no code. They
require **co-occurrence**: "passport" alone matches nothing, "passport" plus
"revoke" matches. Severity comes from the document's kind, so the same language
scores 1 as a bill, 2 as a final rule, 3 as an enforcement report.

Every match is a **candidate**. You read the document and confirm or dismiss it
before it can arm a tripwire. That gate is not bureaucracy — a keyword engine
that could move a family across a border on its own would be an unsafe design,
and a test enforces that unreviewed findings never fire anything.

### 3. Exposure, with direction

The key asymmetry: **if an action targets a status *more* protected than yours,
you are already inside it.** When citizens are being stripped, permanent
residents are long past exposed. If it targets a status *less* protected than
yours, it is a precedent — scored far lower, but not zero, because precedents are
what extend.

So a denaturalization programme scores 0.90 relevance for a permanent resident
and 0.35 for a birth citizen. Same document, different families.

### 4. The gap

```
days_to_ready  — critical path through your incomplete steps (real, yours)
window_days    — how long you assume departure stays available (YOUR assumption)
gap            — the subtraction nobody wants to do
```

The tool will not tell you your assumption is right. It only makes sure you
wrote it down and did the arithmetic. It reports which member sits on the
critical path, because that is whose speed the household actually moves at.

---

## Sources

| Source | Key? | Sends queries upstream? | Notes |
|---|---|---|---|
| `federal_register` | no | **no** — date range only | Executive orders, rules, proposed rules. The highest-value source: things appear here *before* being applied to anyone. |
| `local` | no | **no** — reads a local file | Your own observations. The `local_enforcement` rung is the one no API can give you, and the one searching for would announce where you live. |
| `demo` | no | **no** — generated locally | Fictional countries ZZA/ZZB. |

**The Federal Register connector is untested against the live API.** It was
written from the documented schema in a sandbox with no network egress. Field
handling is defensive and anything unexpected is reported rather than dropped,
but verify your first real run against a day you can check by eye.

Worth adding next: state legislature feeds (where much of this appears first),
court dockets, and ACLED's US political-violence dataset.

---

## Limitations

1. **Keyword matching misses things**, especially anything phrased carefully.
   The rules are a floor, not a ceiling — read the record yourself.
2. **Absence of findings is not absence of risk.** It may mean your date range
   is short, your rules are narrow, or the action was not published.
3. **The window estimate is an assumption, not a measurement.** Nothing in this
   tool knows how long you have. It is labelled as yours everywhere it appears.
4. **Fast cases will outrun it.** Rwanda took about a hundred days.
5. **The default plan's durations are placeholders.** Replace every one with the
   current published processing time for your actual stream. This is the input
   where being wrong defeats the whole exercise.
6. **Leaving unnecessarily is a real harm too** — careers, schooling, elderly
   relatives, and often the status you already hold. The tool is built around
   staged readiness rather than a stay-or-go verdict for this reason. Almost
   everything on the ladder is answered by preparation, not departure.

---

## Layout

```
threshold/
├── threshold/
│   ├── indicators.py   the ladder, with the history each rung comes from
│   ├── profile.py      household, statuses, documents, exit options
│   ├── vault.py        AES-256-GCM encrypted profile storage
│   ├── classify.py     rule engine (candidates only, never conclusions)
│   ├── exposure.py     per-person relevance, with direction
│   ├── tripwires.py    pre-committed conditions and actions
│   ├── readiness.py    critical path and the lead-time gap
│   ├── session.py      vault + store, kept apart on purpose
│   ├── store.py        SQLite for public records only
│   ├── data/rules.json editable detection rules
│   └── sources/        federal_register, local, demo
├── ui/index.html       local dashboard, no external requests
├── tests/              144 tests
├── HISTORY.md          why each indicator is on the list
└── run_tests.py
```

---

## If you are actually in this situation

The software is the least important part. In rough order of value:

1. **Talk to an immigration lawyer about the destination, now**, before anything
   is urgent. Which stream each family member qualifies for is not guessable, and
   eligibility rules change.
2. **Get every document current and physically in hand.** Passports, birth
   certificates, marriage certificate, custody orders. This is cheap, useful in a
   hundred ordinary scenarios, and it is the step people postpone.
3. **Start the longest-lead-time application now.** It is almost always the
   bottleneck, and filing it costs you an application fee and commits you to
   nothing.
4. **Write your tripwires down and tell your family.** The value is in having
   agreed in advance, not in the software.
5. Then run this tool, and let it do the subtraction you would otherwise avoid.

Being early costs paperwork. Being late is not recoverable. That asymmetry is
the entire design.
