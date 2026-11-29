import numpy as np
from engine.model import fit, score_matrix
from engine.markets import derive, group
from engine.odds import devig, blend, kelly

def synth(seed=1, n_teams=20, seasons=3):
    rng = np.random.default_rng(seed)
    teams = [f"T{i}" for i in range(n_teams)]
    att = rng.normal(0, 0.3, n_teams); att -= att.mean()
    de = rng.normal(0, 0.25, n_teams); de -= de.mean()
    mu, home = 0.12, 0.28
    H, A, hg, ag, d, hh, ha = [], [], [], [], [], [], []
    day = seasons * 365
    for s in range(seasons):
        for i in range(n_teams):
            for j in range(n_teams):
                if i == j: continue
                lh = np.exp(mu + home + att[i] - de[j]); la = np.exp(mu + att[j] - de[i])
                h1, a1 = rng.poisson(lh * .44), rng.poisson(la * .44)
                h2, a2 = rng.poisson(lh * .56), rng.poisson(la * .56)
                H.append(teams[i]); A.append(teams[j]); hg.append(h1 + h2); ag.append(a1 + a2); hh.append(h1); ha.append(a1)
                d.append(day - s * 365 - rng.integers(0, 300))
    return teams, att, de, mu, home, H, A, np.array(hg), np.array(ag), np.array(d), np.array(hh), np.array(ha)

def test_recovers_parameters():
    teams, att, de, mu, home, H, A, hg, ag, d, hh, ha = synth()
    p = fit(H, A, hg, ag, d, hh, ha, xi=0.0, ridge=0.05)
    est_att = np.array([p.attack[p.index(t)] for t in teams])
    est_de = np.array([p.defence[p.index(t)] for t in teams])
    assert np.corrcoef(att, est_att)[0, 1] > 0.9, np.corrcoef(att, est_att)
    assert np.corrcoef(de, est_de)[0, 1] > 0.85
    assert abs(p.home - home) < 0.08, p.home
    assert abs(p.ht_share - 0.44) < 0.02
    print(f"\n  hücum r={np.corrcoef(att, est_att)[0,1]:.3f} savunma r={np.corrcoef(de, est_de)[0,1]:.3f} ev={p.home:.3f} (gerçek {home}) rho={p.rho:+.3f} iy_payı={p.ht_share:.3f}")

def test_market_consistency():
    pr = derive(1.6, 1.1, -0.08, 0.44)
    g = group(pr)
    for mk, sel in g.items():
        if mk == "SKOR": assert abs(sum(sel.values()) - 1) < 1e-9; continue
        if mk.startswith(("MSAU", "MSKG", "IYMS", "TG", "MS", "CS", "IY", "2Y", "HND")) and mk not in ("CS",):
            assert abs(sum(sel.values()) - 1) < 1e-6, (mk, sum(sel.values()))
    ms = [pr["MS|1"], pr["MS|X"], pr["MS|2"]]
    iyms_ft = [sum(pr[f"IYMS|{a}/{b}"] for a in "1X2") for b in "1X2"]
    assert np.allclose(ms, iyms_ft, atol=1e-9)
    assert abs(pr["CS|1X"] - (pr["MS|1"] + pr["MS|X"])) < 1e-12
    assert abs(pr["AU2.5|U"] - (pr["TG|4-5"] + pr["TG|6+"] + pr["SKOR|2-1"] + pr["SKOR|1-2"] + pr["SKOR|3-0"] + pr["SKOR|0-3"])) < 1e-3
    print(f"\n  {len(pr)} seçenek | MS {ms[0]:.3f}/{ms[1]:.3f}/{ms[2]:.3f} | Ü2.5 {pr['AU2.5|U']:.3f} | KG {pr['KG|VAR']:.3f} | 1/1 {pr['IYMS|1/1']:.3f}")

def test_devig_and_kelly():
    p = devig([1.80, 3.60, 4.20]); assert abs(sum(p) - 1) < 1e-9 and p[0] > p[1] > p[2]
    # favori, orantılı yönteme göre daha az indirim almalı (Shin)
    q = [1/1.8, 1/3.6, 1/4.2]; prop = [x/sum(q) for x in q]
    assert p[0] > prop[0]
    b = blend([0.5, 0.3, 0.2], [0.4, 0.3, 0.3], 0.3); assert abs(sum(b) - 1) < 1e-9
    assert kelly(0.5, 1.9) == 0.0 and 0 < kelly(0.6, 1.9) <= 0.02

def test_double_chance_devig():
    from engine.odds import margin
    # ÇŞ oranları MS 0.5/0.3/0.2 ve %8 marjdan
    p = [0.8, 0.7, 0.5]; o = [1 / (x * 1.08) for x in p]
    d = devig(o, 2.0)
    assert abs(sum(d) - 2) < 1e-9 and all(abs(a - b) < 0.02 for a, b in zip(d, p))
    assert abs(margin(o, 2.0) - 0.08) < 1e-9
