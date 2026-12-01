"""Precompute the tables shown in the "Résultats" tab (offline, not live).

    uv run python -m runner.summarize                      # all runs + human episodes
    uv run python -m runner.summarize --runs results/runs/2026...-calibrated

Writes results/summary/summary.json and results/summary/traces.zip.
"""

from __future__ import annotations

import argparse
import json
import math
import time
import zipfile
from pathlib import Path
from typing import Any

import configs
from eval import metrics as M

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def load_episodes(paths: list[Path]) -> list[dict[str, Any]]:
    eps = []
    for p in paths:
        f = p / "episodes.jsonl" if p.is_dir() else p
        if f.exists():
            with open(f, encoding="utf-8") as fh:
                eps.extend(json.loads(line) for line in fh if line.strip())
    return eps


def _clean(o: Any) -> Any:
    """NaN → None so the JSON stays valid."""
    if isinstance(o, float) and math.isnan(o):
        return None
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    return o


def build_summary(eps: list[dict[str, Any]], reference_agent: str, demo: bool = False, k: int = 2) -> dict[str, Any]:
    sim_eps = [e for e in eps if e["simulateur"] != "human"]
    human = [e for e in eps if e["simulateur"] == "human" and e["agent_model"] == reference_agent]

    par_modele = []
    for (agent, sim, var), group in sorted(M.group_by(sim_eps, "agent_model", "simulateur", "variante").items()):
        par_modele.append({"agent_model": agent, "simulateur": sim, "variante": var, **M.summarize(group, k=k)})

    gaps = []
    for (agent, sim), group in sorted(M.group_by(sim_eps, "agent_model", "simulateur").items()):
        variants = {e["variante"] for e in group}
        if {"qc", "ref"} <= variants:
            gaps.append({
                "agent_model": agent, "simulateur": sim, "ecart_dialectal": M.dialect_gap(group),
                "succes_ref": M.success_rate([e for e in group if e["variante"] == "ref"]),
                "succes_qc": M.success_rate([e for e in group if e["variante"] == "qc"]),
            })

    # fidelity: human vs simulators, on the reference agent, QC variant, same tasks
    fid: dict[str, Any] = {"reference_agent": reference_agent, "groupes": {}, "comparaisons": {}}
    human_tasks = {e["task_id"] for e in human}
    if human:
        fid["groupes"]["human"] = M.summarize(human, k=k)
    for sim in ("generic", "calibrated"):
        group = [e for e in sim_eps if e["simulateur"] == sim and e["agent_model"] == reference_agent
                 and e["variante"] == "qc" and (not human_tasks or e["task_id"] in human_tasks)]
        if group:
            fid["groupes"][sim] = M.summarize(group, k=k)
            if human:
                fid["comparaisons"][sim] = M.fidelity(human, group)
    fid["taches"] = sorted(human_tasks)

    # Self-contained provenance: results/runs/ (run.json) is git-ignored and absent from clones.
    simulateurs = {}
    for e in sim_eps:
        if e.get("simulateur_model") and e["simulateur"] not in simulateurs:
            simulateurs[e["simulateur"]] = {"modele": e["simulateur_model"],
                                           "prompt": (e.get("prompt_versions") or {}).get("simulateur")}

    return _clean({
        "genere_le": time.strftime("%Y-%m-%d %H:%M"),
        "demo": demo,
        "n_episodes": len(eps),
        "runs": sorted({e.get("run_id") or "?" for e in eps}),
        "par_modele": par_modele,
        "ecart_dialectal": gaps,
        "fidelite": fid,
        "simulateurs": simulateurs,
    })


def zip_traces(run_dirs: list[Path], out: Path) -> None:
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for d in run_dirs:
            if not d.is_dir():
                continue
            for f in sorted(d.rglob("*.jsonl")):
                z.write(f, f.relative_to(d.parent))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--runs", nargs="*", type=Path, default=None, help="run dirs (default: results/runs/*)")
    p.add_argument("--human", type=Path, default=RESULTS / "human", help="human episodes dir")
    p.add_argument("--out", type=Path, default=RESULTS / "summary")
    p.add_argument("--demo", action="store_true", help="flag the summary as demo data")
    args = p.parse_args(argv)

    run_dirs = args.runs if args.runs is not None else sorted((RESULTS / "runs").glob("*"))
    eps = load_episodes([*run_dirs, args.human])
    if not eps:
        print("no episodes found")
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    summary = build_summary(eps, configs.models()["reference_agent"], demo=args.demo)
    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    zip_traces([*run_dirs, args.human], args.out / "traces.zip")
    print(f"{len(eps)} episodes → {args.out / 'summary.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
