"""Command line interface. `python -m threshold --help`."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from . import __version__
from . import indicators as ind
from . import readiness as rd
from .exposure import summarise
from .profile import example_household
from .session import Brief, Session, ingest
from .sources import available_sources, registry
from .store import CANDIDATE, CONFIRMED, DISMISSED, Store
from .tripwires import default_tripwires
from .vault import Vault, VaultError

DEFAULT_VAULT = "household.vault"
DEFAULT_DB = "threshold.db"


def _passphrase(confirm: bool = False) -> str:
    """Read the passphrase. THRESHOLD_PASSPHRASE exists for scripting and tests.

    Putting a passphrase in an environment variable is a real weakening — it is
    visible to other processes and often lands in shell history. It is here
    because a tool nobody can automate is a tool nobody keeps running.
    """
    env = os.environ.get("THRESHOLD_PASSPHRASE")
    if env:
        return env
    first = getpass.getpass("Vault passphrase: ")
    if confirm:
        if first != getpass.getpass("Repeat passphrase: "):
            raise SystemExit("Passphrases did not match.")
        if len(first) < 12:
            print("Warning: short passphrases are the weakest part of this design. "
                  "Use a long phrase you will not forget — there is no recovery.",
                  file=sys.stderr)
    return first


def _date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {value!r}") from None


def _open_session(args: argparse.Namespace) -> Session:
    vault = Vault(args.vault)
    if not vault.exists():
        raise SystemExit(f"No vault at {args.vault}. Run `threshold init` first.")
    try:
        return Session.load(vault, _passphrase())
    except VaultError as exc:
        raise SystemExit(str(exc)) from None


def _save_session(args: argparse.Namespace, session: Session, passphrase: str) -> None:
    session.save(Vault(args.vault), passphrase)


# --- commands -------------------------------------------------------------

def cmd_ladder(args: argparse.Namespace) -> int:
    """Public knowledge — no vault, no passphrase."""
    if args.indicator:
        print(ind.describe(args.indicator))
        return 0
    print("The escalation ladder — what Threshold watches, earliest signal first.\n")
    for rung in ind.LADDER:
        flag = "  [EXIT-CRITICAL]" if rung.exit_critical else ""
        print(f"  {rung.key:<22}{rung.name}{flag}")
        print(f"  {'':<22}{rung.question}")
        print(f"  {'':<22}lead time: {rung.typical_lead_time}\n")
    print("`threshold ladder <key>` for the history each rung is drawn from.")
    return 0


def cmd_sources(args: argparse.Namespace) -> int:
    print(f"{'source':<20}{'needs key':<12}{'sends queries upstream':<24}")
    for name in available_sources():
        s = registry[name]
        print(f"{name:<20}{'yes' if s.requires_key else 'no':<12}"
              f"{'yes' if s.leaks_query else 'no — date range only':<24}")
    print("\nNo connector here sends anything about you. Matching happens on this machine.")
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    vault = Vault(args.vault)
    if vault.exists() and not args.force:
        raise SystemExit(f"{args.vault} already exists. Use --force to overwrite "
                         "(this destroys the existing household and tripwires).")
    print("Creating an encrypted vault. Notes before you fill it in:\n"
          "  - Use pseudonyms. 'adult-1' works exactly as well as a real name.\n"
          "  - County or metro is enough for location. Never a street address.\n"
          "  - There is no passphrase recovery. That is deliberate.\n")
    passphrase = _passphrase(confirm=True)
    household = example_household()
    session = Session(
        household=household,
        tripwires=default_tripwires(),
        exit_plan=rd.default_plan(household.destination,
                                  most_exposed=(household.most_exposed().label
                                                if household.people else "")),
    )
    path = session.save(vault, passphrase)
    print(f"\nWrote {path} (mode 0600).")
    print("It contains a template household — edit it before relying on anything:")
    print(f"  threshold --vault {args.vault} profile --edit")
    print("Then read the ladder, so you know what the tripwires mean:")
    print("  threshold ladder")
    return 0


def cmd_profile(args: argparse.Namespace) -> int:
    session = _open_session(args)
    h = session.household
    if args.edit or args.json:
        print(json.dumps(session.to_payload(), indent=2))
        if args.edit:
            print("\nEdit the JSON above, then load it back with:\n"
                  f"  threshold --vault {args.vault} profile --import edited.json",
                  file=sys.stderr)
        return 0
    if args.import_path:
        payload = json.loads(Path(args.import_path).read_text(encoding="utf-8"))
        new = Session.from_payload(payload)
        new.save(Vault(args.vault), _passphrase())
        print(f"Imported {args.import_path} into {args.vault}.")
        return 0

    today = args.as_of or date.today()
    print(f"Household  {h.country}"
          f"{'/' + h.region if h.region else ''}"
          f"{' — ' + h.locality if h.locality else ''}"
          f"{'  ->  ' + h.destination if h.destination else ''}")
    print(f"  mixed status: {'yes' if h.is_mixed_status else 'no'}\n")
    print(f"  {'member':<12}{'status':<24}{'protection':<12}{'can enter today'}")
    for p in sorted(h.people, key=lambda p: p.protection):
        options = ", ".join(p.exit_options(today)) or "nowhere"
        print(f"  {p.label:<12}{p.status:<24}{p.protection:<12.2f}{options}")
    shared = h.shared_destinations(today)
    print(f"\n  Countries every member could enter today: {', '.join(shared) or 'NONE'}")
    if not shared:
        print("  There is no single country this household can currently move to "
              "together. That is the constraint to solve first.")
    expiring = h.expiring_documents(today, within_months=12)
    if expiring:
        print("\n  Documents expiring within 12 months:")
        for label, doc in expiring:
            print(f"    {label:<12}{doc.kind} ({doc.country}) — "
                  f"{doc.months_of_validity(today)} months")
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    session = _open_session(args)
    end = args.until or date.today()
    start = args.since or end - timedelta(days=args.days)
    if start > end:
        print(f"--since ({start}) is after --until ({end})", file=sys.stderr)
        return 2
    extra = {"path": args.path} if args.path else {}
    with Store(args.db) as store:
        stats = ingest(store, args.source, start, end, session.household, **extra)
    print(json.dumps(stats, indent=2))
    if stats["findings_new"]:
        print(f"\n{stats['findings_new']} new candidate findings. Review them before "
              f"they can arm a tripwire:\n  threshold --db {args.db} review")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    with Store(args.db) as store:
        rows = store.findings(state=args.state)
    if not rows:
        print(f"Nothing in state '{args.state}'.")
        return 0
    print(f"{len(rows)} finding(s) in state '{args.state}'. "
          "Read the document before confirming — these are keyword matches.\n")
    for f in rows[:args.limit]:
        rung = ind.get(f["indicator"])
        print(f"[{f['id']}] {rung.name}  severity {f['severity']} "
              f"({ind.SEVERITY_NAMES[f['severity']]})")
        print(f"     {f['published']}  {f['title'][:88]}")
        print(f"     {f['rationale']}")
        print(f"     affects: {', '.join(f['categories'])}")
        if f["url"]:
            print(f"     {f['url']}")
        print()
    if len(rows) > args.limit:
        print(f"... {len(rows) - args.limit} more. Use --limit to see them.")
    print(f"Confirm with:  threshold --db {args.db} confirm <id> [<id> ...]")
    print(f"Dismiss with:  threshold --db {args.db} dismiss <id> [<id> ...]")
    return 0


def _set_state(args: argparse.Namespace, state: str) -> int:
    with Store(args.db) as store:
        changed = sum(1 for fid in args.ids if store.set_finding_state(fid, state))
    missing = len(args.ids) - changed
    print(f"{changed} finding(s) marked {state}." +
          (f" {missing} id(s) not found." if missing else ""))
    return 0


def cmd_confirm(args: argparse.Namespace) -> int:
    return _set_state(args, CONFIRMED)


def cmd_dismiss(args: argparse.Namespace) -> int:
    return _set_state(args, DISMISSED)


def cmd_status(args: argparse.Namespace) -> int:
    session = _open_session(args)
    as_of = args.as_of or date.today()
    with Store(args.db) as store:
        brief = session.assess(store, as_of)
    print(format_brief(brief))
    return 0


def cmd_readiness(args: argparse.Namespace) -> int:
    session = _open_session(args)
    as_of = args.as_of or date.today()
    with Store(args.db) as store:
        brief = session.assess(store, as_of)
    print(rd.format_readiness(brief.readiness, session.exit_plan))
    if session.exit_plan.note:
        print(f"\n  {session.exit_plan.note}")
    return 0


def cmd_step(args: argparse.Namespace) -> int:
    passphrase = _passphrase()
    vault = Vault(args.vault)
    session = Session.load(vault, passphrase)
    try:
        step = session.exit_plan.by_id(args.step_id)
    except rd.PlanError as exc:
        raise SystemExit(str(exc)) from None
    step.done = not args.undo
    session.save(vault, passphrase)
    print(f"{step.id}: {'done' if step.done else 'not done'} — {step.description}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    from .sources.demo import DESTINATION, demo_household

    as_of = args.as_of or date.today()
    passphrase = os.environ.get("THRESHOLD_PASSPHRASE") or "demo-passphrase-not-secret"
    household = demo_household()
    session = Session(
        household=household, tripwires=default_tripwires(),
        exit_plan=rd.default_plan(DESTINATION, most_exposed="adult-3"),
    )
    session.save(Vault(args.vault), passphrase)
    with Store(args.db) as store:
        stats = ingest(store, "demo", as_of - timedelta(days=700), as_of, household)
        # The demo auto-confirms so the brief is populated. Real use never does
        # this — a human reads each document first.
        for f in store.findings(state=CANDIDATE):
            store.set_finding_state(f["id"], CONFIRMED)
        brief = session.assess(store, as_of)

    print("SYNTHETIC DEMO — fictional countries ZZA/ZZB, a fictional family, and a\n"
          "passphrase that is not a secret. Nothing here refers to a real place.\n")
    print(f"vault: {args.vault}   db: {args.db}   documents: {stats['documents_new']}"
          f"   findings: {stats['findings_new']}\n")
    print(format_brief(brief))
    print("\nNote the ordering: the exit and registration tripwires fired months "
          "before\nthe violence appeared in the record. That is the whole design.")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    if not args.i_understand:
        raise SystemExit(
            "export writes your household, tripwires and exit plan to a PLAINTEXT\n"
            "JSON file so the local dashboard can read it. That file is not\n"
            "encrypted and will sit on disk until you delete it.\n\n"
            "Re-run with --i-understand if you want that.")
    session = _open_session(args)
    as_of = args.as_of or date.today()
    with Store(args.db) as store:
        brief = session.assess(store, as_of)
    payload = brief_to_dict(brief)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    try:
        os.chmod(out, 0o600)
    except OSError:
        pass
    print(f"wrote {out} (mode 0600, PLAINTEXT).")
    print(f"Serve it locally:  python -m http.server -d {out.parent} 8000")
    print("Delete it when you are done:  rm " + str(out))
    return 0


# --- formatting -----------------------------------------------------------

def format_brief(b: Brief) -> str:
    h = b.household
    lines = [f"Threshold — {b.as_of}", ""]

    fired = b.fired
    if fired:
        lines.append(f"  {len(fired)} TRIPWIRE(S) FIRED")
        for s in fired:
            lines.append(f"    [{s.tripwire.id}] {s.tripwire.description}")
            lines.append(f"      -> {s.tripwire.action}")
            lines.append(f"      this action needs {s.tripwire.lead_time_days} days")
            for m in s.evidence[:2]:
                when = m.published.isoformat() if m.published else "?"
                lines.append(f"      · {when} {m.title[:70]}")
    else:
        lines.append("  No tripwire has fired on what you have confirmed so far.")
        lines.append("  That is not an all-clear. It means the conditions you wrote "
                     "down have not been met")
        lines.append("  by the documents you have ingested and confirmed.")

    if b.pending_review:
        lines.append(f"\n  {b.pending_review} finding(s) awaiting your review — "
                     f"unreviewed findings cannot fire a tripwire.")

    lines += ["", "  Exposure by indicator (severity x relevance, 0-4, and who carries it):",
              summarise(b.exposure)]

    most = b.exposure.most_exposed
    if most:
        lines.append(f"\n  Most exposed member: {most.label} ({most.status}) "
                     f"at {most.peak:.1f}")
    shared = h.shared_destinations(b.as_of)
    if not shared and h.people:
        lines.append("  No country this household can enter together today.")

    r = b.readiness
    shortest = b.shortest_fired_lead_time
    squeezed = shortest is not None and r.days_to_ready > shortest

    lines += ["", f"  Exit readiness: {r.days_to_ready} days to ready"]
    if squeezed:
        # A fired tripwire outranks the window assumption. Leading with a
        # notional margin here would be the exact reassurance this tool exists
        # to avoid printing.
        lines.append(f"  SHORT BY {r.days_to_ready - shortest} DAYS: a tripwire you "
                     f"already decided on calls for action")
        lines.append(f"  within {shortest} days, and getting ready takes "
                     f"{r.days_to_ready}.")
        if not r.behind:
            lines.append(f"  (Against the {r.window_days}-day window you assumed there "
                         f"would be {-r.gap} days of slack. Against the tripwire that "
                         f"actually fired, there is none.)")
    elif r.behind:
        lines.append(f"  GAP: +{r.gap} days behind the {r.window_days}-day window "
                     f"you assumed.")
    else:
        lines.append(f"  Margin: {-r.gap} days against the {r.window_days}-day window "
                     f"you assumed.")
    if (squeezed or r.behind) and r.owners_on_path:
        lines.append(f"  The critical path runs through {', '.join(r.owners_on_path)}. "
                     f"Shortening anything else changes nothing.")

    lines += ["", "  Threshold reports what your rules matched in what you ingested.",
              "  It does not know what is happening, and it cannot tell you to stay."]
    return "\n".join(lines)


def brief_to_dict(b: Brief) -> dict:
    return {
        "as_of": b.as_of.isoformat(),
        "household": {
            "country": b.household.country, "region": b.household.region,
            "destination": b.household.destination,
            "mixed_status": b.household.is_mixed_status,
            "shared_destinations": b.household.shared_destinations(b.as_of),
        },
        "pending_review": b.pending_review,
        "indicators": [
            {
                "key": rung.key, "name": rung.name, "question": rung.question,
                "exit_critical": rung.exit_critical,
                "weight": round(b.exposure.indicator_peaks().get(rung.key, (0.0, ""))[0], 2),
                "who": b.exposure.indicator_peaks().get(rung.key, (0.0, ""))[1],
            }
            for rung in ind.LADDER
        ],
        "people": [
            {
                "label": p.label, "status": p.status, "peak": round(p.peak, 2),
                "exit_pressure": round(p.exit_pressure, 2),
                "matches": [
                    {"indicator": m.indicator, "severity": m.severity,
                     "relevance": m.relevance, "reason": m.reason, "title": m.title,
                     "published": m.published.isoformat() if m.published else None,
                     "url": m.url}
                    for m in sorted(p.matches, key=lambda m: m.weight, reverse=True)[:8]
                ],
            }
            for p in b.exposure.people
        ],
        "tripwires": [
            {
                "id": s.tripwire.id, "description": s.tripwire.description,
                "action": s.tripwire.action, "state": s.state,
                "condition": s.tripwire.condition.describe(),
                "lead_time_days": s.tripwire.lead_time_days,
                "note": s.tripwire.note,
                "evidence": [
                    {"title": m.title,
                     "published": m.published.isoformat() if m.published else None,
                     "url": m.url}
                    for m in s.evidence
                ],
            }
            for s in b.tripwires
        ],
        "shortest_fired_lead_time": b.shortest_fired_lead_time,
        "fired_count": len(b.fired),
        "readiness": {
            "days_to_ready": b.readiness.days_to_ready,
            "window_days": b.readiness.window_days,
            "gap": b.readiness.gap, "behind": b.readiness.behind,
            "stage_reached": b.readiness.stage_reached,
            "stage_name": rd.STAGE_NAMES.get(b.readiness.stage_reached, "none"),
            "done": b.readiness.total - b.readiness.incomplete,
            "total": b.readiness.total,
            "owners_on_path": b.readiness.owners_on_path,
            "critical_path": [
                {"id": s.id, "description": s.description,
                 "days_required": s.days_required, "owner": s.owner}
                for s in b.readiness.critical_path
            ],
        },
    }


# --- parser ---------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="threshold",
        description="Private, local-first early warning for households whose "
                    "safety depends on political conditions.",
        epilog="Nothing in this tool leaves your machine. It cannot tell you to "
               "stay, and it is not legal advice.",
    )
    p.add_argument("--version", action="version", version=f"threshold {__version__}")
    p.add_argument("--vault", default=DEFAULT_VAULT, help="encrypted profile (default: %(default)s)")
    p.add_argument("--db", default=DEFAULT_DB, help="public-records database (default: %(default)s)")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("ladder", help="the escalation ladder and its history")
    sp.add_argument("indicator", nargs="?", choices=list(ind.KEYS))
    sp.set_defaults(func=cmd_ladder)

    sp = sub.add_parser("sources", help="list connectors and what they disclose")
    sp.set_defaults(func=cmd_sources)

    sp = sub.add_parser("init", help="create the encrypted vault")
    sp.add_argument("--force", action="store_true")
    sp.set_defaults(func=cmd_init)

    sp = sub.add_parser("profile", help="show or edit the household")
    sp.add_argument("--json", action="store_true")
    sp.add_argument("--edit", action="store_true", help="dump the vault as JSON to edit")
    sp.add_argument("--import", dest="import_path", help="load an edited JSON back in")
    sp.add_argument("--as-of", type=_date)
    sp.set_defaults(func=cmd_profile)

    sp = sub.add_parser("ingest", help="pull public records and match them locally")
    sp.add_argument("--source", default="federal_register", choices=available_sources())
    sp.add_argument("--since", type=_date)
    sp.add_argument("--until", type=_date)
    sp.add_argument("--days", type=int, default=30)
    sp.add_argument("--path", help="for --source local: your observations file")
    sp.set_defaults(func=cmd_ingest)

    sp = sub.add_parser("review", help="read candidate findings before they count")
    sp.add_argument("--state", default=CANDIDATE,
                    choices=[CANDIDATE, CONFIRMED, DISMISSED])
    sp.add_argument("--limit", type=int, default=20)
    sp.set_defaults(func=cmd_review)

    sp = sub.add_parser("confirm", help="mark findings as real")
    sp.add_argument("ids", nargs="+", type=int)
    sp.set_defaults(func=cmd_confirm)

    sp = sub.add_parser("dismiss", help="mark findings as noise")
    sp.add_argument("ids", nargs="+", type=int)
    sp.set_defaults(func=cmd_dismiss)

    sp = sub.add_parser("status", help="the brief: tripwires, exposure, lead-time gap")
    sp.add_argument("--as-of", type=_date)
    sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("readiness", help="the exit plan and its critical path")
    sp.add_argument("--as-of", type=_date)
    sp.set_defaults(func=cmd_readiness)

    sp = sub.add_parser("step", help="mark an exit-plan step done or not done")
    sp.add_argument("step_id")
    sp.add_argument("--undo", action="store_true")
    sp.set_defaults(func=cmd_step)

    sp = sub.add_parser("demo", help="set up a synthetic household and scenario")
    sp.add_argument("--as-of", type=_date)
    sp.set_defaults(func=cmd_demo)

    sp = sub.add_parser("export", help="write the local dashboard's data file")
    sp.add_argument("--out", default="ui/data.json")
    sp.add_argument("--as-of", type=_date)
    sp.add_argument("--i-understand", action="store_true",
                    help="acknowledge that the output is unencrypted")
    sp.set_defaults(func=cmd_export)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
