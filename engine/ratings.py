"""Piyasa temelli takım gücü.

Fikir: geçmiş maçların keskin kapanış oranları (Pinnacle), o maç için piyasanın beklediği
gol sayılarını (λ_ev, λ_dep) ima eder. Bu λ'lar gerçek skorlardan çok daha az gürültülüdür;
bir maçın skoru şansa bağlıdır, piyasanın beklentisi ise tüm bilgiyi (sakatlık, kadro,
form) toplar. Takım güçleri bu ima edilen λ'lara uydurulur:

  log λ_ev  = μ + ev + hücum[ev]  − savunma[dep]
  log λ_dep = μ +      hücum[dep] − savunma[ev]

Doğrusal, ağırlıklı ridge en küçük kareler; kapalı formda ve çok hızlı çözülür.
Bahis anında yalnızca GEÇMİŞ maçların kapanış oranları kullanılır; geleceği görmek yoktur.
"""
from __future__ import annotations

import numpy as np
from scipy.spatial import cKDTree
from scipy.stats import poisson

from .model import DCParams

_G = np.arange(0.15, 4.6, 0.025)
_N = 11


def _grid():
    pm = poisson.pmf(np.arange(_N)[None, :], _G[:, None])  # (G, N)
    H, A = np.meshgrid(np.arange(_N), np.arange(_N), indexing="ij")
    win, lose, over = (H > A).astype(float), (H < A).astype(float), ((H + A) > 2.5).astype(float)
    # p(i,j) = pm_h[i] pm_a[j]; olasılıklar her (λh, λa) çifti için
    p1 = np.einsum("gi,ij,kj->gk", pm, win, pm)
    p2 = np.einsum("gi,ij,kj->gk", pm, lose, pm)
    po = np.einsum("gi,ij,kj->gk", pm, over, pm)
    lh, la = np.meshgrid(_G, _G, indexing="ij")
    feats = np.stack([p1.ravel(), p2.ravel(), po.ravel()], axis=1)
    return cKDTree(feats), lh.ravel(), la.ravel()


_TREE = None


def implied_rates(p1: np.ndarray, p2: np.ndarray, pover: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Marjı ayıklanmış P(ev), P(dep), P(2,5 üst) → piyasanın ima ettiği λ_ev, λ_dep."""
    global _TREE
    if _TREE is None:
        _TREE = _grid()
    tree, lh, la = _TREE
    _, idx = tree.query(np.stack([p1, p2, pover], axis=1))
    return lh[idx], la[idx]


def fit_ratings(home: list[str], away: list[str], lam_h: np.ndarray, lam_a: np.ndarray,
                days_ago: np.ndarray, xi: float = 0.004, ridge: float = 2.0,
                base: DCParams | None = None) -> DCParams:
    """İma edilen λ'lara takım gücü uydurur. ρ ve ilk yarı payı gol modelinden (base) alınır."""
    teams = sorted(set(home) | set(away))
    idx = {t: k for k, t in enumerate(teams)}
    n, m = len(teams), len(home)
    P = 2 * n + 2  # hücum, savunma, μ, ev
    X = np.zeros((2 * m, P))
    y = np.concatenate([np.log(lam_h), np.log(lam_a)])
    w = np.exp(-xi * np.asarray(days_ago, float))
    w = np.concatenate([w, w])
    for k, (h, a) in enumerate(zip(home, away)):
        i, j = idx[h], idx[a]
        X[k, i] = 1; X[k, n + j] = -1; X[k, 2 * n] = 1; X[k, 2 * n + 1] = 1
        X[m + k, j] = 1; X[m + k, n + i] = -1; X[m + k, 2 * n] = 1
    R = np.full(P, ridge); R[2 * n:] = 1e-6  # μ ve ev avantajı cezasız
    XtW = X.T * w
    beta = np.linalg.solve(XtW @ X + np.diag(R), XtW @ y)
    att, de, mu, hm = beta[:n], beta[n:2 * n], beta[2 * n], beta[2 * n + 1]
    sa, sd = att.mean(), de.mean()
    att, de, mu = att - sa, de - sd, mu + sa - sd
    nm = {t: 0.0 for t in teams}
    for k in range(m):
        nm[home[k]] += w[k]; nm[away[k]] += w[k]
    return DCParams(teams, att, de, float(mu), float(hm),
                    base.rho if base else -0.05, base.ht_share if base else 0.44, nm)


def combine(goals: DCParams | None, market: DCParams | None, home: str, away: str, kappa: float) -> tuple[float, float] | None:
    """İki modelin λ'larını log uzayında harmanlar; κ piyasa temelli modelin ağırlığı."""
    have_m = market is not None and market.index(home) is not None and market.index(away) is not None
    have_g = goals is not None and goals.index(home) is not None and goals.index(away) is not None
    if have_m and have_g:
        mh, ma = market.rates(home, away)
        gh, ga = goals.rates(home, away)
        return float(np.exp(kappa * np.log(mh) + (1 - kappa) * np.log(gh))), float(np.exp(kappa * np.log(ma) + (1 - kappa) * np.log(ga)))
    if have_m:
        return market.rates(home, away)
    if have_g:
        return goals.rates(home, away)
    return None


def _first(df, cols_sets):
    """Sütun gruplarından ilk tam doluyu satır satır seçer."""
    import pandas as pd
    out = None
    for cols in cols_sets:
        if not all(c in df.columns for c in cols):
            continue
        part = df[cols].astype(float)
        part.columns = range(len(cols))
        out = part if out is None else out.where(out.notna().all(axis=1), part, axis=0)
    return out


def closing_implied(df):
    """Geçmiş maç tablosundan kapanış oranlarının ima ettiği λ'lar. Döner: (λ_ev, λ_dep, maske)."""
    from .odds import devig
    x12 = _first(df, [["PSCH", "PSCD", "PSCA"], ["AvgCH", "AvgCD", "AvgCA"]])
    xou = _first(df, [["PC>2.5", "PC<2.5"], ["AvgC>2.5", "AvgC<2.5"]])
    n = len(df)
    p1 = np.full(n, np.nan); p2 = np.full(n, np.nan); po = np.full(n, np.nan)
    if x12 is not None and xou is not None:
        a12, aou = x12.to_numpy(), xou.to_numpy()
        for k in range(n):
            if np.isnan(a12[k]).any() or np.isnan(aou[k]).any() or (a12[k] <= 1).any() or (aou[k] <= 1).any():
                continue
            d = devig(list(a12[k])); o = devig(list(aou[k]))
            p1[k], p2[k], po[k] = d[0], d[2], o[0]
    mask = ~np.isnan(p1)
    lh = np.full(n, np.nan); la = np.full(n, np.nan)
    if mask.any():
        lh[mask], la[mask] = implied_rates(p1[mask], p2[mask], po[mask])
    return lh, la, mask
