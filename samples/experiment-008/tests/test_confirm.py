"""The preregistered analysis: verdicts, Holm, and the cluster bootstrap with unequal cluster sizes."""
import random

from r8 import confirm


def test_verdict_sign():
    assert confirm.verdict(True, 0.03) == "supported"
    assert confirm.verdict(True, -0.03) == "contrary"
    assert confirm.verdict(False, 0.03) == "not distinguished"
    assert confirm.verdict(False, -0.03) == "not distinguished"


def test_holm_stepdown():
    rej, adj = confirm.holm([0.01, 0.04, 0.03])
    assert rej == [True, False, False]          # 0.01 <= .05/3; 0.03 > .05/2 stops
    assert [round(a, 3) for a in adj] == [0.03, 0.06, 0.06]
    rej, _ = confirm.holm([0.001, 0.02, 0.04])
    assert rej == [True, True, True]


def test_bootstrap_ratio_estimator():
    # clusters of size 2 carry larger differences; dividing by a fixed n would bias the CI
    cl = [(2.0, 2)] * 50 + [(0.0, 1)] * 100     # every size-2 cluster: +1 per question; size-1: 0
    lo, hi = confirm.bootstrap_ci(cl, boots=2000)
    obs = sum(d for d, _ in cl) / sum(n for _, n in cl)
    assert abs(obs - 0.5) < 1e-12
    assert lo < obs < hi and hi - lo < 0.2


def test_bootstrap_matches_iid_when_sizes_equal():
    rnd = random.Random(1)
    cl = [(float(rnd.random() < 0.6) - float(rnd.random() < 0.5), 1) for _ in range(300)]
    lo, hi = confirm.bootstrap_ci(cl, boots=2000)
    m = sum(d for d, _ in cl) / len(cl)
    assert lo < m < hi


def test_permutation_null_and_signal():
    _, p = confirm.permutation_p([(1.0, 1), (-1.0, 1)] * 50, perms=2000)
    assert p > 0.5
    _, p = confirm.permutation_p([(1.0, 1)] * 40 + [(-1.0, 1)] * 5, perms=2000)
    assert p < 0.01
