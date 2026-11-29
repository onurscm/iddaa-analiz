"""Zaman ağırlıklı Dixon-Coles futbol skor modeli.

Kurulum:
  log λ_ev  = μ + ev_avantajı + hücum[ev]  - savunma[dep]
  log λ_dep = μ +               hücum[dep] - savunma[ev]
Gol sayıları Poisson; düşük skorlar (0-0, 1-0, 0-1, 1-1) Dixon-Coles ρ düzeltmesiyle ayarlanır.
Eski maçlar exp(-ξ·gün) ağırlığıyla etkisini yitirir. Az maçı olan takımlar ridge cezasıyla
lig ortalamasına çekilir, böylece yeni yükselen takımlar uç tahminler üretmez.

Uyum iki aşamada yapılır: önce analitik gradyanlı ağırlıklı Poisson (hızlı ve kararlı),
sonra bu λ'lar sabitken ρ tek boyutlu en çok olabilirlikle bulunur.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import minimize, minimize_scalar
from scipy.stats import poisson

MAX_GOALS = 10


@dataclass
class DCParams:
    teams: list[str]
    attack: np.ndarray
    defence: np.ndarray
    mu: float
    home: float
    rho: float
    ht_share: float  # ilk yarıda atılan gollerin toplam gollere oranı
    n_matches: dict[str, float] = field(default_factory=dict)  # takım başına ağırlıklı maç sayısı

    def index(self, team: str) -> int | None:
        try:
            return self.teams.index(team)
        except ValueError:
            return None

    def rates(self, home: str, away: str) -> tuple[float, float]:
        """Beklenen gol (λ_ev, λ_dep). Bilinmeyen takım lig ortalaması sayılır."""
        i, j = self.index(home), self.index(away)
        ah = self.attack[i] if i is not None else 0.0
        dh = self.defence[i] if i is not None else 0.0
        aa = self.attack[j] if j is not None else 0.0
        da = self.defence[j] if j is not None else 0.0
        lh = np.exp(self.mu + self.home + ah - da)
        la = np.exp(self.mu + aa - dh)
        return float(lh), float(la)

    def reliability(self, home: str, away: str) -> float:
        """0–1: iki takımın verisi ne kadar yeterli (ağırlıklı maç sayısına göre)."""
        n = min(self.n_matches.get(home, 0.0), self.n_matches.get(away, 0.0))
        return float(min(1.0, n / 15.0))


def _tau(h: np.ndarray, a: np.ndarray, lh: np.ndarray, la: np.ndarray, rho: float) -> np.ndarray:
    t = np.ones_like(lh)
    m00 = (h == 0) & (a == 0)
    m01 = (h == 0) & (a == 1)
    m10 = (h == 1) & (a == 0)
    m11 = (h == 1) & (a == 1)
    t[m00] = 1 - lh[m00] * la[m00] * rho
    t[m01] = 1 + lh[m01] * rho
    t[m10] = 1 + la[m10] * rho
    t[m11] = 1 - rho
    return t


def fit(
    home: list[str],
    away: list[str],
    hg: np.ndarray,
    ag: np.ndarray,
    days_ago: np.ndarray,
    ht_hg: np.ndarray | None = None,
    ht_ag: np.ndarray | None = None,
    xi: float = 0.0019,
    ridge: float = 0.6,
) -> DCParams:
    hg = np.asarray(hg, dtype=float)
    ag = np.asarray(ag, dtype=float)
    w = np.exp(-xi * np.asarray(days_ago, dtype=float))
    teams = sorted(set(home) | set(away))
    idx = {t: k for k, t in enumerate(teams)}
    hi = np.array([idx[t] for t in home])
    ai = np.array([idx[t] for t in away])
    n = len(teams)

    def unpack(x):
        return x[:n], x[n:2 * n], x[2 * n], x[2 * n + 1]

    def nll(x):
        att, de, mu, h = unpack(x)
        eh = mu + h + att[hi] - de[ai]
        ea = mu + att[ai] - de[hi]
        lh, la = np.exp(eh), np.exp(ea)
        # ağırlıklı Poisson negatif log-olabilirlik (sabit terimler atıldı)
        f = np.sum(w * (lh - hg * eh + la - ag * ea))
        f += ridge * (np.sum(att ** 2) + np.sum(de ** 2))
        rh = w * (lh - hg)
        ra = w * (la - ag)
        g_att = np.bincount(hi, rh, n) + np.bincount(ai, ra, n) + 2 * ridge * att
        g_de = -np.bincount(ai, rh, n) - np.bincount(hi, ra, n) + 2 * ridge * de
        g = np.concatenate([g_att, g_de, [rh.sum() + ra.sum(), rh.sum()]])
        return f, g

    x0 = np.zeros(2 * n + 2)
    x0[2 * n] = np.log(max(1e-3, np.average((hg + ag) / 2, weights=w)))
    x0[2 * n + 1] = 0.25
    res = minimize(nll, x0, jac=True, method="L-BFGS-B")
    att, de, mu, h = unpack(res.x)
    # tanımlanabilirlik: hücum ortalaması 0, fark μ'ye aktarılır
    shift = att.mean()
    att = att - shift
    mu = mu + shift
    shift_d = de.mean()
    de = de - shift_d
    mu = mu - shift_d

    lh = np.exp(mu + h + att[hi] - de[ai])
    la = np.exp(mu + att[ai] - de[hi])

    def rho_nll(r):
        t = _tau(hg, ag, lh, la, r)
        if np.any(t <= 0):
            return 1e12
        return -np.sum(w * np.log(t))

    rho = minimize_scalar(rho_nll, bounds=(-0.25, 0.25), method="bounded").x

    if ht_hg is not None and ht_ag is not None:
        tot = np.sum(w * (hg + ag))
        ht = np.sum(w * (np.asarray(ht_hg, float) + np.asarray(ht_ag, float)))
        ht_share = float(ht / tot) if tot > 0 else 0.44
    else:
        ht_share = 0.44

    nm = {t: 0.0 for t in teams}
    for k in range(len(hi)):
        nm[teams[hi[k]]] += w[k]
        nm[teams[ai[k]]] += w[k]

    return DCParams(teams, att, de, float(mu), float(h), float(rho), ht_share, nm)


def score_matrix(lh: float, la: float, rho: float = 0.0, max_goals: int = MAX_GOALS) -> np.ndarray:
    """P(ev=i, dep=j) matrisi, Dixon-Coles düzeltmeli ve toplamı 1'e normalize."""
    g = np.arange(max_goals + 1)
    m = np.outer(poisson.pmf(g, lh), poisson.pmf(g, la))
    if rho:
        m[0, 0] *= 1 - lh * la * rho
        m[0, 1] *= 1 + lh * rho
        m[1, 0] *= 1 + la * rho
        m[1, 1] *= 1 - rho
    m = np.clip(m, 0, None)
    return m / m.sum()


def half_matrices(lh: float, la: float, ht_share: float, max_goals: int = MAX_GOALS):
    """İlk yarı ve ikinci yarı için bağımsız Poisson skor matrisleri."""
    g = np.arange(max_goals + 1)
    s = ht_share
    m1 = np.outer(poisson.pmf(g, lh * s), poisson.pmf(g, la * s))
    m2 = np.outer(poisson.pmf(g, lh * (1 - s)), poisson.pmf(g, la * (1 - s)))
    return m1 / m1.sum(), m2 / m2.sum()
