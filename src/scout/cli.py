"""Scout CLI (`scout doctor|discover|triage|vet|propose|run|sync|reflect|metrics|feedback`)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from scout.config import ScoutConfig
from scout.llm.router import LLMRouter
from scout.memory.db import ScoutDB
from scout.memory.metrics import compute_metrics
from scout.memory.reflect import ingest_pr_feedback, run_reflect
from scout.pipeline.propose import run_propose
from scout.pipeline.triage import run_triage
from scout.pipeline.vet_llm import run_vet
from scout.sources.discovery import run_discover
from scout.sync.symlink import sync_skills


def cmd_doctor(repo_dir: str = ".") -> dict[str, Any]:
    cfg = ScoutConfig.load(repo_dir)
    with ScoutDB(cfg.db_path) as db:
        router = LLMRouter(db, cfg.rubric.get("llm", {}))
        try:
            providers = router.provider_status()
            any_ready = any(p["configured"] and not p["in_cooldown"] for p in providers)
            return {
                "repo_root": str(cfg.repo_root),
                "db_path": str(cfg.db_path),
                "ready": any_ready,
                "providers": providers,
            }
        finally:
            router.close()


def cmd_discover(repo_dir: str = ".", no_enrich: bool = False) -> dict[str, Any]:
    cfg = ScoutConfig.load(repo_dir)
    with ScoutDB(cfg.db_path) as db:
        return run_discover(cfg, db, enrich=not no_enrich)


def cmd_triage(repo_dir: str = ".", limit: int = 18) -> dict[str, Any]:
    cfg = ScoutConfig.load(repo_dir)
    with ScoutDB(cfg.db_path) as db:
        router = LLMRouter(db, cfg.rubric.get("llm", {}))
        try:
            return run_triage(cfg, db, router, limit=limit)
        finally:
            router.close()


def cmd_vet(repo_dir: str = ".", limit: int = 12) -> dict[str, Any]:
    cfg = ScoutConfig.load(repo_dir)
    with ScoutDB(cfg.db_path) as db:
        router = LLMRouter(db, cfg.rubric.get("llm", {}))
        try:
            return run_vet(cfg, db, router, limit=limit)
        finally:
            router.close()


def cmd_propose(repo_dir: str = ".", dry_run: bool = False) -> dict[str, Any]:
    cfg = ScoutConfig.load(repo_dir)
    with ScoutDB(cfg.db_path) as db:
        router = LLMRouter(db, cfg.rubric.get("llm", {}))
        try:
            return run_propose(cfg, db, router, dry_run=dry_run)
        finally:
            router.close()


def cmd_run(repo_dir: str = ".", dry_run: bool = False) -> dict[str, Any]:
    cfg = ScoutConfig.load(repo_dir)
    with ScoutDB(cfg.db_path) as db:
        router = LLMRouter(db, cfg.rubric.get("llm", {}))
        try:
            d = run_discover(cfg, db)
            t = run_triage(cfg, db, router)
            v = run_vet(cfg, db, router)
            p = run_propose(cfg, db, router, dry_run=dry_run)
            return {"discover": d, "triage": t, "vet": v, "propose": p}
        finally:
            router.close()


def cmd_sync(repo_dir: str = ".", apply: bool = False) -> dict[str, Any]:
    cfg = ScoutConfig.load(repo_dir)
    return sync_skills(cfg, apply=apply)


def cmd_feedback(repo_dir: str = ".") -> dict[str, Any]:
    cfg = ScoutConfig.load(repo_dir)
    with ScoutDB(cfg.db_path) as db:
        return ingest_pr_feedback(cfg, db)


def cmd_reflect(repo_dir: str = ".", local: bool = False, apply: bool = False) -> dict[str, Any]:
    cfg = ScoutConfig.load(repo_dir)
    with ScoutDB(cfg.db_path) as db:
        router = LLMRouter(db, cfg.rubric.get("llm", {}))
        try:
            fb = ingest_pr_feedback(cfg, db)
            ref = run_reflect(cfg, db, router, local=local, apply_local=apply)
            return {"feedback": fb, "reflect": ref}
        finally:
            router.close()


def cmd_metrics(repo_dir: str = ".", days: int = 7) -> dict[str, Any]:
    cfg = ScoutConfig.load(repo_dir)
    with ScoutDB(cfg.db_path) as db:
        return compute_metrics(db, days=days)


def _run_argparse(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scout", description="Agent Scout CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in (
        "doctor",
        "discover",
        "triage",
        "vet",
        "propose",
        "run",
        "sync",
        "reflect",
        "metrics",
        "feedback",
    ):
        p = sub.add_parser(name)
        p.add_argument("--repo-dir", default=".")
        if name in ("propose", "run"):
            p.add_argument("--dry-run", action="store_true")
        if name == "sync":
            p.add_argument("--apply", action="store_true")
        if name == "reflect":
            p.add_argument("--local", action="store_true")
            p.add_argument("--apply", action="store_true")
        if name == "metrics":
            p.add_argument("--days", type=int, default=7)

    args = parser.parse_args(argv)
    dispatch = {
        "doctor": lambda: cmd_doctor(args.repo_dir),
        "discover": lambda: cmd_discover(args.repo_dir),
        "triage": lambda: cmd_triage(args.repo_dir),
        "vet": lambda: cmd_vet(args.repo_dir),
        "propose": lambda: cmd_propose(args.repo_dir, dry_run=args.dry_run),
        "run": lambda: cmd_run(args.repo_dir, dry_run=args.dry_run),
        "sync": lambda: cmd_sync(args.repo_dir, apply=args.apply),
        "reflect": lambda: cmd_reflect(args.repo_dir, local=args.local, apply=args.apply),
        "metrics": lambda: cmd_metrics(args.repo_dir, days=args.days),
        "feedback": lambda: cmd_feedback(args.repo_dir),
    }
    print(json.dumps(dispatch[args.command](), indent=2))
    return 0


def main() -> None:
    try:
        import typer  # type: ignore[import-not-found]
    except ImportError:
        sys.exit(_run_argparse())

    app = typer.Typer(name="scout", help="Agent Scout CLI", no_args_is_help=True)

    @app.command("doctor")
    def _doctor(repo_dir: str = ".") -> None:
        typer.echo(json.dumps(cmd_doctor(repo_dir), indent=2))

    @app.command("discover")
    def _discover(repo_dir: str = ".", no_enrich: bool = False) -> None:
        typer.echo(json.dumps(cmd_discover(repo_dir, no_enrich=no_enrich), indent=2))

    @app.command("triage")
    def _triage(repo_dir: str = ".", limit: int = 18) -> None:
        typer.echo(json.dumps(cmd_triage(repo_dir, limit=limit), indent=2))

    @app.command("vet")
    def _vet(repo_dir: str = ".", limit: int = 12) -> None:
        typer.echo(json.dumps(cmd_vet(repo_dir, limit=limit), indent=2))

    @app.command("propose")
    def _propose(repo_dir: str = ".", dry_run: bool = False) -> None:
        typer.echo(json.dumps(cmd_propose(repo_dir, dry_run=dry_run), indent=2))

    @app.command("run")
    def _run(repo_dir: str = ".", dry_run: bool = False) -> None:
        typer.echo(json.dumps(cmd_run(repo_dir, dry_run=dry_run), indent=2))

    @app.command("sync")
    def _sync(repo_dir: str = ".", apply: bool = False) -> None:
        typer.echo(json.dumps(cmd_sync(repo_dir, apply=apply), indent=2))

    @app.command("feedback")
    def _feedback(repo_dir: str = ".") -> None:
        typer.echo(json.dumps(cmd_feedback(repo_dir), indent=2))

    @app.command("reflect")
    def _reflect(repo_dir: str = ".", local: bool = False, apply: bool = False) -> None:
        typer.echo(json.dumps(cmd_reflect(repo_dir, local=local, apply=apply), indent=2))

    @app.command("metrics")
    def _metrics(repo_dir: str = ".", days: int = 7) -> None:
        typer.echo(json.dumps(cmd_metrics(repo_dir, days=days), indent=2))

    app()


if __name__ == "__main__":
    main()
