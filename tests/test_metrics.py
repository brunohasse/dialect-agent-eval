import math

import pytest

from eval import metrics as M


def ep(task="t1", ok=True, step=None, variante="qc", tours=4):
    return {"task_id": task, "succes": ok, "variante": variante, "n_tours": tours,
            "premiere_erreur": {"etape": step} if step else None}


def test_success_and_pass_k():
    eps = [ep("a", True), ep("a", True), ep("a", False), ep("b", True), ep("b", True), ep("b", True)]
    assert M.success_rate(eps) == pytest.approx(5 / 6)
    # task a: C(2,2)/C(3,2)=1/3 ; task b: 1
    assert M.pass_hat_k(eps, 2) == pytest.approx((1 / 3 + 1) / 2)
    assert M.pass_hat_k(eps, 1) == pytest.approx((2 / 3 + 1) / 2)


def test_first_error_propagation_recovery():
    eps = [ep(ok=True), ep(ok=False, step="argument"), ep(ok=True, step="argument"), ep(ok=False, step="comprehension")]
    d = M.first_error_distribution(eps)
    assert d == {"comprehension": 0.25, "selection": 0.0, "argument": 0.5, "aucune": 0.25}
    assert M.propagation_rate(eps) == pytest.approx(2 / 3)
    assert M.propagation_rate(eps, "argument") == pytest.approx(0.5)
    assert math.isnan(M.propagation_rate(eps, "selection"))
    assert M.recovery_rate(eps) == pytest.approx(1 / 3)


def test_dialect_gap():
    eps = [ep(variante="ref", ok=True), ep(variante="ref", ok=True), ep(variante="qc", ok=True), ep(variante="qc", ok=False)]
    assert M.dialect_gap(eps) == pytest.approx(0.5)


def test_js_divergence():
    p = {"a": 0.5, "b": 0.5}
    assert M.js_divergence(p, p) == pytest.approx(0.0)
    assert M.js_divergence({"a": 1.0}, {"b": 1.0}) == pytest.approx(1.0)
    assert 0 < M.js_divergence(p, {"a": 0.9, "b": 0.1}) < 1


def test_bootstrap_ci_contains_point():
    eps = [ep(ok=i % 3 != 0) for i in range(30)]
    point, lo, hi = M.bootstrap_ci(eps, M.success_rate, n_boot=300)
    assert lo <= point <= hi


def test_fidelity_identical_groups():
    eps = [ep(ok=True), ep(ok=False, step="argument")]
    f = M.fidelity(eps, eps, n_boot=50)
    assert f["ecart_succes_abs"] == 0 and f["js_premiere_erreur"] == pytest.approx(0)


def test_summarize_keys():
    s = M.summarize([ep(), ep(ok=False, step="selection")], n_boot=50)
    for k in ("taux_succes", "taux_succes_ic95", "pass^2", "premiere_erreur", "propagation", "recuperation", "tours_moyens"):
        assert k in s
