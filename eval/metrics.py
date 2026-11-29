"""Aggregate metrics over episode summaries (one dict per episode).

All functions take a list of episode summaries as written to ``episodes.jsonl``.
"""

from __future__ import annotations

import math
import random
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from typing import Any

STEPS = ("comprehension", "selection", "argument")
STEPS_WITH_NONE = (*STEPS, "aucune")

Episode = dict[str, Any]


def success_rate(eps: Sequence[Episode]) -> float:
    return sum(bool(e["succes"]) for e in eps) / len(eps) if eps else float("nan")


def pass_hat_k(eps: Sequence[Episode], k: int) -> float:
    """τ-bench pass^k: mean over tasks of C(c, k) / C(n, k) (n trials, c successes)."""
    by_task: dict[str, list[bool]] = defaultdict(list)
    for e in eps:
        by_task[e["task_id"]].append(bool(e["succes"]))
    vals = []
    for results in by_task.values():
        n, c = len(results), sum(results)
        if n >= k:
            vals.append(math.comb(c, k) / math.comb(n, k))
    return sum(vals) / len(vals) if vals else float("nan")


def first_error_step(e: Episode) -> str:
    fe = e.get("premiere_erreur")
    return fe["etape"] if fe else "aucune"


def first_error_distribution(eps: Sequence[Episode], include_none: bool = True) -> dict[str, float]:
    keys = STEPS_WITH_NONE if include_none else STEPS
    c = Counter(first_error_step(e) for e in eps)
    total = sum(c[k] for k in keys)
    return {k: (c[k] / total if total else 0.0) for k in keys}


def propagation_rate(eps: Sequence[Episode], step: str | None = None) -> float:
    """P(wrong final state | first error at ``step``); any step if ``step`` is None."""
    sel = [e for e in eps if e.get("premiere_erreur") and (step is None or first_error_step(e) == step)]
    return sum(not e["succes"] for e in sel) / len(sel) if sel else float("nan")


def recovery_rate(eps: Sequence[Episode]) -> float:
    """Share of episodes with an error that still end in the correct final state."""
    sel = [e for e in eps if e.get("premiere_erreur")]
    return sum(bool(e["succes"]) for e in sel) / len(sel) if sel else float("nan")


def mean_turns(eps: Sequence[Episode]) -> float:
    return sum(e["n_tours"] for e in eps) / len(eps) if eps else float("nan")


def dialect_gap(eps: Sequence[Episode]) -> float:
    """success(ref) − success(qc)."""
    ref = [e for e in eps if e["variante"] == "ref"]
    qc = [e for e in eps if e["variante"] == "qc"]
    return success_rate(ref) - success_rate(qc)


def js_divergence(p: dict[str, float], q: dict[str, float], base: float = 2.0) -> float:
    """Jensen–Shannon divergence (0 = identical, 1 = disjoint with base 2)."""
    keys = sorted(set(p) | set(q))
    m = {k: 0.5 * (p.get(k, 0.0) + q.get(k, 0.0)) for k in keys}

    def kl(a: dict[str, float]) -> float:
        return sum(a.get(k, 0.0) * math.log(a.get(k, 0.0) / m[k], base) for k in keys if a.get(k, 0.0) > 0)

    return 0.5 * kl(p) + 0.5 * kl(q)


def bootstrap_ci(
    eps: Sequence[Episode],
    stat: Callable[[Sequence[Episode]], float],
    n_boot: int = 1000,
    alpha: float = 0.05,
    seed: int = 0,
) -> tuple[float, float, float]:
    """Point estimate and percentile bootstrap CI (episodes resampled with replacement)."""
    point = stat(eps)
    if not eps:
        return point, float("nan"), float("nan")
    rng = random.Random(seed)
    vals = []
    for _ in range(n_boot):
        sample = [eps[rng.randrange(len(eps))] for _ in eps]
        v = stat(sample)
        if not math.isnan(v):
            vals.append(v)
    if not vals:
        return point, float("nan"), float("nan")
    vals.sort()
    lo = vals[int((alpha / 2) * (len(vals) - 1))]
    hi = vals[int((1 - alpha / 2) * (len(vals) - 1))]
    return point, lo, hi


def summarize(eps: Sequence[Episode], k: int = 2, n_boot: int = 1000, seed: int = 0) -> dict[str, Any]:
    """All metrics of the plan (§6.2) for one group of episodes."""
    sr = bootstrap_ci(eps, success_rate, n_boot=n_boot, seed=seed)
    return {
        "n_episodes": len(eps),
        "taux_succes": sr[0],
        "taux_succes_ic95": [sr[1], sr[2]],
        f"pass^{k}": pass_hat_k(eps, k),
        "premiere_erreur": first_error_distribution(eps),
        "propagation": propagation_rate(eps),
        "propagation_par_etape": {s: propagation_rate(eps, s) for s in STEPS},
        "recuperation": recovery_rate(eps),
        "tours_moyens": mean_turns(eps),
    }


def group_by(eps: Sequence[Episode], *keys: str) -> dict[tuple[Any, ...], list[Episode]]:
    out: dict[tuple[Any, ...], list[Episode]] = defaultdict(list)
    for e in eps:
        out[tuple(e.get(k) for k in keys)].append(e)
    return dict(out)


def fidelity(reference: Sequence[Episode], simulated: Sequence[Episode], n_boot: int = 1000, seed: int = 0) -> dict[str, Any]:
    """Compare simulated episodes with human (reference) episodes on the same agent and tasks."""
    p, q = first_error_distribution(reference), first_error_distribution(simulated)

    rng = random.Random(seed)
    gaps = []
    for _ in range(n_boot):
        r = [reference[rng.randrange(len(reference))] for _ in reference] if reference else []
        s = [simulated[rng.randrange(len(simulated))] for _ in simulated] if simulated else []
        if r and s:
            gaps.append(abs(success_rate(r) - success_rate(s)))
    gaps.sort()
    ci = [gaps[int(0.025 * (len(gaps) - 1))], gaps[int(0.975 * (len(gaps) - 1))]] if gaps else [float("nan")] * 2
    return {
        "ecart_succes_abs": abs(success_rate(reference) - success_rate(simulated)),
        "ecart_succes_abs_ic95": ci,
        "js_premiere_erreur": js_divergence(p, q),
        "ecart_tours": mean_turns(simulated) - mean_turns(reference),
        "distribution_reference": p,
        "distribution_simulee": q,
    }
