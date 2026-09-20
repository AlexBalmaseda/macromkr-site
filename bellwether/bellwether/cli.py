"""Command line interface. `python -m bellwether --help` or `bellwether --help`."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from . import __version__
from . import backtest as bt
from .config import Config
from .export import build_payload, write
from .pipeline import ingest, score_all
from .risk import explain, score_country
from .sources import available_sources, registry
from .store import Store

BAND_ORDER = {"SEVERE": 0, "HIGH": 1, "ELEVATED": 2, "LOW": 3, "INSUFFICIENT_DATA": 4}


def _date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {value!r}") from None


def _config(args: argparse.Namespace) -> Config:
    return Config.load(
        weights_path=getattr(args, "weights", None),
        db_path=args.db,
        window_days=args.window,
        baseline_days=args.baseline,
        horizon_days=args.horizon,
    )


def _resolve_as_of(store: Store, requested: date | None) -> date:
    if requested:
        return requested
    _, latest = store.date_range()
    return latest or date.today()


# --- commands -------------------------------------------------------------

def cmd_sources(args: argparse.Namespace) -> int:
    print(f"{'source':<12}{'key needed':<13}{'fatalities':<13}")
    for name in available_sources():
        s = registry[name]
        print(f"{name:<12}{'yes' if s.requires_key else 'no':<13}"
              f"{'yes' if s.reports_fatalities else 'no':<13}")
    print("\nSet credentials in the environment (see .env.example).")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    end = args.as_of or date.today()
    start = end - timedelta(days=args.days)
    with Store(args.db) as store:
        stats = ingest(store, "demo", start, end, seed=args.seed)
    print(json.dumps(stats, indent=2))
    print("\nSynthetic data only — ZZA/ZZB/ZZC are fictional countries.")
    print(f"Next: bellwether watch --db {args.db}")
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    end = args.until or date.today() - timedelta(days=1)
    start = args.since or end - timedelta(days=args.days)
    if start > end:
        print(f"--since ({start}) is after --until ({end})", file=sys.stderr)
        return 2
    extra = {}
    if args.source == "gdelt":
        extra["mode"] = args.mode
        extra["min_articles"] = args.min_articles
    with Store(args.db) as store:
        stats = ingest(store, args.source, start, end, **extra)
    print(json.dumps(stats, indent=2))
    if stats["unmapped_country_codes"]:
        print("\nSome country codes were not in the FIPS->ISO3 table and are stored "
              "as FIPS:XX. Extend bellwether/geo.py to map them:",
              ", ".join(stats["unmapped_country_codes"]), file=sys.stderr)
    return 0


def cmd_score(args: argparse.Namespace) -> int:
    cfg = _config(args)
    with Store(args.db) as store:
        as_of = _resolve_as_of(store, args.as_of)
        assessment = score_country(store, args.country, as_of, cfg)
        store.save_assessment(assessment)
    if args.json:
        print(json.dumps(assessment.to_dict(), indent=2))
    else:
        print(explain(assessment))
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    cfg = _config(args)
    with Store(args.db) as store:
        as_of = _resolve_as_of(store, args.as_of)
        countries = args.countries.split(",") if args.countries else None
        results = score_all(store, cfg, as_of, countries, args.min_events)
    if not results:
        print("No country had enough events to score. Try `bellwether demo` first, "
              "or lower --min-events.", file=sys.stderr)
        return 1

    print(f"as of {as_of}   horizon {cfg.horizon_days}d   model {cfg.model_version}\n")
    print(f"{'country':<10}{'band':<20}{'P(escalation)':>14}{'vs base':>10}   top driver")
    print("-" * 86)
    for a in sorted(results, key=lambda r: (BAND_ORDER.get(r.band, 9), -r.probability)):
        top = a.drivers[0].signal if a.drivers else "-"
        ratio = a.probability / max(a.baseline_rate, 1e-9)
        print(f"{a.country:<10}{a.band:<20}{a.probability:>13.1%}"
              f"{ratio:>9.1f}x   {top}")
    print(f"\n{results[0].caveat}")
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    cfg = _config(args)
    with Store(args.db) as store:
        first, last = store.date_range()
        if first is None:
            print("Store is empty — ingest data first.", file=sys.stderr)
            return 1
        start = args.since or first + timedelta(days=cfg.window_days + cfg.baseline_days)
        end = args.until or last - timedelta(days=cfg.horizon_days + 1)
        countries = (args.countries.split(",") if args.countries
                     else store.countries(min_events=args.min_events))
        spec = bt.LabelSpec(horizon_days=cfg.horizon_days,
                            min_violent_events=args.min_violent_events,
                            escalation_factor=args.escalation_factor)
        report = bt.run(store, countries, start, end, cfg, spec, args.step)
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    else:
        print(bt.format_report(report))
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    cfg = _config(args)
    with Store(args.db) as store:
        as_of = _resolve_as_of(store, args.as_of)
        countries = args.countries.split(",") if args.countries else None
        results = score_all(store, cfg, as_of, countries, args.min_events)
        report = None
        if args.with_backtest:
            first, last = store.date_range()
            report = bt.run(
                store, [a.country for a in results],
                first + timedelta(days=cfg.window_days + cfg.baseline_days),
                last - timedelta(days=cfg.horizon_days + 1),
                cfg, bt.LabelSpec(horizon_days=cfg.horizon_days), args.step,
            )
        payload = build_payload(store, cfg, results, as_of, args.history_weeks, report)
        path = write(payload, args.out)
    print(f"wrote {path} ({len(payload['countries'])} countries, "
          f"{payload['data_range']['total_events']} events)")
    return 0


# --- parser ---------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bellwether",
        description="Open-source early-warning indicators for armed conflict "
                    "and security crises.",
        epilog="Indicators, not predictions. Read the README's limitations "
               "section before acting on anything this prints.",
    )
    p.add_argument("--version", action="version", version=f"bellwether {__version__}")
    p.add_argument("--db", default="bellwether.db", help="SQLite file (default: %(default)s)")
    sub = p.add_subparsers(dest="command", required=True)

    def add_model_args(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--window", type=int, default=14, help="scoring window in days")
        sp.add_argument("--baseline", type=int, default=180, help="baseline length in days")
        sp.add_argument("--horizon", type=int, default=30, help="forecast horizon in days")
        sp.add_argument("--weights", help="path to an alternative weights JSON")

    sp = sub.add_parser("sources", help="list connectors and what they need")
    sp.set_defaults(func=cmd_sources)

    sp = sub.add_parser("demo", help="seed the database with synthetic data")
    sp.add_argument("--days", type=int, default=900)
    sp.add_argument("--seed", type=int, default=7)
    sp.add_argument("--as-of", type=_date)
    sp.set_defaults(func=cmd_demo)

    sp = sub.add_parser("ingest", help="pull events from a live source")
    sp.add_argument("--source", default="gdelt", choices=available_sources())
    sp.add_argument("--since", type=_date)
    sp.add_argument("--until", type=_date)
    sp.add_argument("--days", type=int, default=7, help="used when --since is omitted")
    sp.add_argument("--mode", default="daily", choices=["daily", "latest"],
                    help="gdelt only: historical daily files or the rolling 15-min file")
    sp.add_argument("--min-articles", type=int, default=2,
                    help="gdelt only: drop events reported by fewer sources than this")
    sp.set_defaults(func=cmd_ingest)

    sp = sub.add_parser("score", help="score one country in detail")
    sp.add_argument("country")
    sp.add_argument("--as-of", type=_date)
    sp.add_argument("--json", action="store_true")
    add_model_args(sp)
    sp.set_defaults(func=cmd_score)

    sp = sub.add_parser("watch", help="rank every country by risk")
    sp.add_argument("--countries", help="comma-separated ISO3 codes")
    sp.add_argument("--as-of", type=_date)
    sp.add_argument("--min-events", type=int, default=50)
    add_model_args(sp)
    sp.set_defaults(func=cmd_watch)

    sp = sub.add_parser("backtest", help="score the model against what actually happened")
    sp.add_argument("--countries")
    sp.add_argument("--since", type=_date)
    sp.add_argument("--until", type=_date)
    sp.add_argument("--step", type=int, default=7, help="days between evaluation points")
    sp.add_argument("--min-events", type=int, default=50)
    sp.add_argument("--min-violent-events", type=int, default=5)
    sp.add_argument("--escalation-factor", type=float, default=2.0)
    sp.add_argument("--json", action="store_true")
    add_model_args(sp)
    sp.set_defaults(func=cmd_backtest)

    sp = sub.add_parser("export", help="write dashboard/data.json")
    sp.add_argument("--out", default="dashboard/data.json")
    sp.add_argument("--countries")
    sp.add_argument("--as-of", type=_date)
    sp.add_argument("--min-events", type=int, default=50)
    sp.add_argument("--history-weeks", type=int, default=12)
    sp.add_argument("--with-backtest", action="store_true")
    sp.add_argument("--step", type=int, default=7)
    add_model_args(sp)
    sp.set_defaults(func=cmd_export)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
