"""CLI entry point: python -m autotube <command>"""

import argparse
import sys

from .config import Settings
from .db import init_db, session_scope
from .models import Base, Video, Topic, Script, Asset, JobEvent
from .pipeline.runner import run_daily, tick


def cmd_doctor(args):
    from .pipeline.runner import doctor
    ok = doctor()
    sys.exit(0 if ok else 1)


def cmd_tick(args):
    settings = Settings()
    with session_scope() as db:
        tick(db, settings, dry_run=args.dry_run)


def cmd_run_daily(args):
    settings = Settings()
    with session_scope() as db:
        run_daily(db, settings, dry_run=args.dry_run, until=args.until)


def cmd_auth(args):
    from .youtube.auth import run_auth
    run_auth()


def cmd_serve(args):
    import uvicorn
    from .web.app import app
    uvicorn.run(app, host="0.0.0.0", port=8000)


def build_parser():
    parser = argparse.ArgumentParser(prog="autotube", description="AutoTube AI CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", help="Run environment health check")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("tick", help="Run one scheduler tick")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_tick)

    p = sub.add_parser("run-daily", help="Run the daily pipeline up to a stage")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--until", choices=["topic", "script", "voice", "captions", "visuals", "render", "validate", "publish"], default="publish")
    p.set_defaults(func=cmd_run_daily)

    p = sub.add_parser("auth", help="Run YouTube OAuth flow")
    p.set_defaults(func=cmd_auth)

    p = sub.add_parser("serve", help="Start the FastAPI dashboard")
    p.set_defaults(func=cmd_serve)

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()