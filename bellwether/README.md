# Bellwether

Open-source early-warning indicators for armed conflict and security crises.

Bellwether ingests public event data, normalises it into one taxonomy, and scores
each country against **its own recent baseline** — then tells you, from a
backtest, how much that score is actually worth.

```
country   band                 P(escalation)   vs base   top driver
--------------------------------------------------------------------------
ZZB       HIGH                        49.4%     12.6x   institutional_stress
ZZC       LOW                          3.3%      0.8x   state_repression
ZZA       LOW                          3.3%      0.8x   state_repression
```

---

## Read this before anything else

**This is not a war predictor.** Nobody has one. Political-violence forecasting is
a real research field (Uppsala's ViEWS programme, ACLED's CAST, the former
Political Instability Task Force), and the honest summary of its results is:

- Predicting that **ongoing** conflict continues is easy, and mostly worthless —
  a one-line rule gets you most of the way there.
- Predicting **onset** in a currently-peaceful country is genuinely hard. Good
  academic models add modest skill over that naive baseline, not clairvoyance.
- Any dashboard that shows a confident percentage without showing what it was
  scored against is selling you something.

So Bellwether is built to measure a narrower, more defensible thing: **how far a
country's recorded behaviour has departed from its own normal**, which drivers
account for the departure, and which reports underlie each driver. That is a
useful triage and monitoring instrument. It is not a forecast, and the tool says
so on every screen it prints.

The `backtest` command exists to stop you fooling yourself, and it will tell you
in plain language when the model is not earning its keep.

**Scope:** country and sub-national aggregates built from public reporting. This
tool does not track individuals, and it should not be extended to.

---

## Quickstart

No dependencies beyond Python 3.10+. Nothing to install.

```bash
cd bellwether

# 1. Seed a synthetic database (three fictional countries, one scripted crisis)
python -m bellwether demo

# 2. Rank countries by risk
python -m bellwether watch

# 3. Explain one country in detail, with the headlines behind each driver
python -m bellwether score ZZB

# 4. Score the model against what actually happened
python -m bellwether backtest

# 5. Build the dashboard and serve it
python -m bellwether export --with-backtest
python -m http.server -d dashboard 8000   # then open http://localhost:8000

# Run the test suite (112 tests, standard library only)
python run_tests.py
```

Then point it at real data — GDELT needs no account:

```bash
python -m bellwether ingest --source gdelt --since 2026-08-01 --until 2026-09-19
python -m bellwether ingest --source reliefweb --since 2026-08-01 --until 2026-09-19
python -m bellwether watch --min-events 200
```

> One year of GDELT daily files is ~365 downloads of 10–40 MB each. Start with a
> month, confirm the shape of the data, then backfill.

---

## How the model works

### 1. Normalise

Every source speaks its own dialect — GDELT uses CAMEO codes, ACLED its own
event types, ReliefWeb free text. `taxonomy.py` maps all of them into 16 canonical
categories and 10 actor roles, so "the security forces used force against
protesters" means the same thing regardless of who reported it.

### 2. Correct for coverage

Raw event counts mostly measure **press attention**, which moves for reasons that
have nothing to do with risk. Every signal is therefore a *share* of that
country's total event volume in the same window, not a count. The test suite pins
this down: a fivefold uniform surge in coverage moves the mobilisation z-score by
less than 1.0, while a genuine shift in composition moves it past 3.0.

### 3. Compare each country to itself

A protest in Norway and a protest in Mali are not the same news. Each signal is
scored as a robust (median/MAD) z-score against **that country's own** trailing
history. The baseline window stops before the scoring window begins, so a spike
can never inflate the baseline it is measured against.

### 4. Combine transparently

```
logit(p) = intercept
         + persistence_weight × conflict_persistence
         + Σ  wᵢ · tanh(zᵢ / scale) · reliabilityᵢ
```

`tanh` bounds each signal's influence so one freak z-score cannot stampede the
index. Weights live in `bellwether/data/weights.json` and are an **expert prior,
not a fit** — the file says so in its own first field.

`conflict_persistence` (the share of the last 365 days with violence) is held out
of the z-scored block deliberately: it *is* the naive predictor, so keeping it
separate lets the backtest measure what the behavioural signals add beyond it.

### The signals

| signal | what it watches |
|---|---|
| `armed_violence` | clashes, attacks on civilians, remote violence |
| `state_repression` | coercion of civilians/opposition by state forces |
| `mass_mobilization` | protest and riot activity |
| `mobilization_spread` | how many distinct areas are involved |
| `security_posture` | deployments, mobilisation, force-posture signalling |
| `institutional_stress` | emergency powers, coup activity, contested elections |
| `external_hostility` | hostile acts and pressure involving foreign states |
| `conflictual_tone` | mean conflictuality of all recorded government behaviour |
| `lethality` | reported fatalities per day (sources that report deaths) |

Geographic **spread** is weighted above raw protest volume on purpose: one large
capital-city demonstration is a normal Tuesday in many countries, while the same
crowd appearing in six provinces at once is a different phenomenon.

### 5. Check it

`backtest` walks forward through time, scoring each country with past data only,
and compares three predictors:

| predictor | what it is |
|---|---|
| `base_rate` | always predict the historical average |
| `persistence` | predict from "has this country been violent lately?" alone |
| `model` | the full behavioural index |

It reports Brier score, log loss, AUC, Brier skill and a calibration table, then
states a verdict — including *"the model does not beat persistence; do not
present it as an early-warning system"* when that is the truth.

On the synthetic demo data the model scores AUC 1.0. **That number means the
scripted scenario is detectable, and nothing more.** Only a backtest on real
ingested history tells you anything about real performance.

---

## Sources

| source | key? | fatalities | notes |
|---|---|---|---|
| `gdelt` | no | no | Global, free, CAMEO-coded, updated every 15 minutes. The workhorse. |
| `reliefweb` | no | no | UN OCHA humanitarian reporting. Low volume, high signal — use as corroboration. |
| `acled` | yes | **yes** | Hand-coded by analysts, reports deaths. The quality layer. |
| `demo` | no | yes | Synthetic. Fictional countries only. |

### What each source will get wrong

**GDELT** codes *news reports*, not verified incidents — one event covered by 200
outlets is 200 rows. Coverage skews heavily English-language, and a censored
country goes quiet exactly when it matters most. It carries no fatality counts,
and its event export has no headline field, so `headline_from_url()` derives a
readable stand-in from the article slug (clearly derived, never a verified title).
The coverage normalisation in step 2 exists specifically to blunt these effects;
it cannot eliminate them.

**ReliefWeb** is curated and slow by design. Treat it as confirmation that
humanitarian agencies are filing, not as a volume signal.

**ACLED** is the closest thing this field has to ground truth, and the only source
here behind an account. **Verify the connector before relying on it**: ACLED has
changed both its auth scheme (query-string key → OAuth2 bearer) and its base URL.
The client supports both and reports clearly when credentials are missing, but a
401 here almost always means the API moved, not that nothing happened. Check
their licence too — free for academic and humanitarian use with attribution,
separate agreement for commercial use.

GDELT geocodes with FIPS 10-4 codes; `geo.py` maps 197 of them to ISO-3. Anything
unmapped is stored as `FIPS:XX` rather than dropped, and `ingest` prints the
unmapped codes so the table can be extended.

---

## Known limitations

1. **Uncalibrated probabilities.** The shipped weights are a prior. Until you run
   `backtest` on real history, "47%" means "unusually elevated", not 47%.
2. **Media bias is reduced, not removed.** A state that shuts down reporting can
   make its own signals fall.
3. **Reporting lag.** GDELT is near-real-time for *coverage*; incidents in remote
   areas surface days later. Recent windows are systematically incomplete.
4. **The label is a choice.** "Escalation" is defined in `backtest.LabelSpec` as a
   violence jump over trailing rate with an absolute floor. Change the definition
   and every metric changes. It is a parameter, not a fact.
5. **Country-level resolution.** Sub-national spread is counted, but the score is
   national. A localised insurgency and nationwide unrest can score alike.
6. **No causal claim.** These are correlations in reporting. The model cannot tell
   you *why*, and it cannot see the private decisions that actually start wars.
7. **The demo flatters the model.** Synthetic data is generated by the same kind
   of process the model looks for. Do not quote demo metrics as performance.

---

## Layout

```
bellwether/
├── bellwether/
│   ├── taxonomy.py    canonical categories + CAMEO/ACLED mappings
│   ├── geo.py         FIPS 10-4 → ISO-3 normalisation
│   ├── models.py      Event, SignalValue, Driver, RiskAssessment
│   ├── store.py       SQLite persistence
│   ├── features.py    coverage-normalised robust z-scores
│   ├── risk.py        the additive log-odds index
│   ├── backtest.py    walk-forward evaluation vs. naive baselines
│   ├── pipeline.py    ingest → score → export
│   ├── cli.py         command line interface
│   ├── data/          weights.json (expert prior, editable)
│   └── sources/       gdelt, acled, reliefweb, demo
├── dashboard/         static HTML dashboard (reads data.json)
├── tests/             112 tests, standard library only
└── run_tests.py
```

---

## Where this is heading

Roughly in order of value added:

1. **Fit the weights.** Add `bellwether fit` — logistic regression on ingested
   history with proper temporal cross-validation. This is what turns the index
   into calibrated probabilities, and it is the single biggest win available.
2. **Sub-national scoring.** The data is already geocoded; ADM1-level scores would
   separate a localised insurgency from a national crisis.
3. **Structural covariates.** Slow-moving fragility (regime type, GDP per capita,
   youth bulge, prior conflict) from World Bank / V-Dem. `risk.py` has the seam
   for it; the table is deliberately empty rather than filled with invented numbers.
4. **Alerting.** Threshold crossings to email or webhook, with hysteresis so a
   single noisy day does not page anyone.
5. **Uncertainty intervals.** Bootstrap the z-scores to put honest error bars on
   each probability.

---

## Licence and use

Code: pick a licence before publishing (MIT is the obvious default). The **data**
is a different question — GDELT, ReliefWeb and ACLED each have their own terms,
and ACLED's restrict commercial use. Check them before redistributing anything
derived from them.

Do not present output from this tool as an authoritative assessment of risk to
any real place or population without independent corroboration.
