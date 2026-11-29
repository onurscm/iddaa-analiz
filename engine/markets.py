"""Skor matrisinden iddaa'nın gol sayısına dayalı tüm seçeneklerini türetir.

Seçenek anahtarları dilden bağımsızdır: "<pazar>|<seçenek>".
Örn. "MS|1", "AU2.5|U", "IYMS|2/1", "HND-1|X", "SKOR|2-1".
"""
from __future__ import annotations

import numpy as np

from .model import half_matrices, score_matrix

OU_LINES = (0.5, 1.5, 2.5, 3.5, 4.5, 5.5)
HT_OU_LINES = (0.5, 1.5, 2.5)
TEAM_OU_LINES = (0.5, 1.5, 2.5)
HANDICAPS = (-3, -2, -1, 1, 2, 3)  # ev sahibine eklenen gol (Avrupa tipi 3 yollu)


def _res(i: np.ndarray, j: np.ndarray) -> np.ndarray:
    return np.where(i > j, 0, np.where(i == j, 1, 2))


RES = ("1", "X", "2")


def derive(lh: float, la: float, rho: float, ht_share: float) -> dict[str, float]:
    m = score_matrix(lh, la, rho)
    n = m.shape[0]
    H, A = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    tot = H + A
    out: dict[str, float] = {}

    # Maç sonucu ve çifte şans
    p1, px, p2 = m[H > A].sum(), m[H == A].sum(), m[H < A].sum()
    out.update({"MS|1": p1, "MS|X": px, "MS|2": p2})
    out.update({"CS|1X": p1 + px, "CS|12": p1 + p2, "CS|X2": px + p2})

    # Alt / Üst
    for ln in OU_LINES:
        u = m[tot > ln].sum()
        out[f"AU{ln}|U"] = u
        out[f"AU{ln}|A"] = 1 - u

    # Karşılıklı gol
    kg = m[(H > 0) & (A > 0)].sum()
    out["KG|VAR"], out["KG|YOK"] = kg, 1 - kg

    # Tek / Çift
    tek = m[tot % 2 == 1].sum()
    out["TC|TEK"], out["TC|CIFT"] = tek, 1 - tek

    # Toplam gol aralığı
    for lab, lo, hi in (("0-1", 0, 1), ("2-3", 2, 3), ("4-5", 4, 5), ("6+", 6, 99)):
        out[f"TG|{lab}"] = m[(tot >= lo) & (tot <= hi)].sum()

    # Takım alt/üst
    for ln in TEAM_OU_LINES:
        u = m[H > ln].sum()
        out[f"EVAU{ln}|U"], out[f"EVAU{ln}|A"] = u, 1 - u
        u = m[A > ln].sum()
        out[f"DEPAU{ln}|U"], out[f"DEPAU{ln}|A"] = u, 1 - u

    # Handikaplı maç sonucu (ev sahibine h gol eklenir)
    for h in HANDICAPS:
        d = H + h - A
        out[f"HND{h:+d}|1"] = m[d > 0].sum()
        out[f"HND{h:+d}|X"] = m[d == 0].sum()
        out[f"HND{h:+d}|2"] = m[d < 0].sum()

    # MS + 2.5 Alt/Üst ve MS + KG birleşikleri
    r = _res(H, A)
    for k, s in enumerate(RES):
        out[f"MSAU2.5|{s}/U"] = m[(r == k) & (tot > 2.5)].sum()
        out[f"MSAU2.5|{s}/A"] = m[(r == k) & (tot < 2.5)].sum()
        out[f"MSKG|{s}/VAR"] = m[(r == k) & (H > 0) & (A > 0)].sum()
        out[f"MSKG|{s}/YOK"] = m[(r == k) & ~((H > 0) & (A > 0))].sum()

    # Skor (0-0 … 5-5, kalanlar "Diğer")
    acc = 0.0
    for i in range(6):
        for j in range(6):
            out[f"SKOR|{i}-{j}"] = m[i, j]
            acc += m[i, j]
    out["SKOR|DIGER"] = 1 - acc

    # İlk yarı ve İY/MS: yarılar bağımsız Poisson, sonra MS marjinalleri DC'ye eşitlenir
    m1, m2 = half_matrices(lh, la, ht_share)
    hp = (m1[H > A].sum(), m1[H == A].sum(), m1[H < A].sum())
    out.update({"IY|1": hp[0], "IY|X": hp[1], "IY|2": hp[2]})
    ht_tot = H + A
    for ln in HT_OU_LINES:
        u = m1[ht_tot > ln].sum()
        out[f"IYAU{ln}|U"], out[f"IYAU{ln}|A"] = u, 1 - u
    kg1 = m1[(H > 0) & (A > 0)].sum()
    out["IYKG|VAR"], out["IYKG|YOK"] = kg1, 1 - kg1

    # İY/MS ortak dağılım: ilk yarı skoru (a,b) + ikinci yarı (c,d)
    htft = np.zeros((3, 3))
    rh = _res(H, A)
    for a in range(n):
        for b in range(n):
            p = m1[a, b]
            if p < 1e-9:
                continue
            fh, fa = H + a, A + b  # ikinci yarı skoru ekle
            fr = _res(fh, fa)
            k = rh[a, b]
            for t in range(3):
                htft[k, t] += p * m2[fr == t].sum()
    ft_dc = np.array([p1, px, p2])
    ft_ind = htft.sum(axis=0)
    htft = htft * (ft_dc / np.where(ft_ind > 0, ft_ind, 1))
    htft /= htft.sum()
    for k in range(3):
        for t in range(3):
            out[f"IYMS|{RES[k]}/{RES[t]}"] = float(htft[k, t])

    # 2. yarı sonucu
    sp = (m2[H > A].sum(), m2[H == A].sum(), m2[H < A].sum())
    out.update({"2Y|1": sp[0], "2Y|X": sp[1], "2Y|2": sp[2]})

    return {k: float(v) for k, v in out.items()}


def market_of(key: str) -> str:
    return key.split("|", 1)[0]


def group(probs: dict[str, float]) -> dict[str, dict[str, float]]:
    g: dict[str, dict[str, float]] = {}
    for k, v in probs.items():
        mk, sel = k.split("|", 1)
        g.setdefault(mk, {})[sel] = v
    return g
