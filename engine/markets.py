"""Skor matrisinden iddaa'nın gol sayısına dayalı tüm seçeneklerini türetir.

Seçenek anahtarları dilden bağımsızdır: "<pazar>|<seçenek>".
Örn. "MS|1", "AU2.5|U", "IYMS|2/1", "HND-1|X", "SKOR|2-1".
"""
from __future__ import annotations

import numpy as np

from .model import half_matrices, score_matrix

OU_LINES = (0.5, 1.5, 2.5, 3.5, 4.5, 5.5)
HT_OU_LINES = (0.5, 1.5, 2.5)
TEAM_OU_LINES = (0.5, 1.5, 2.5, 3.5)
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


# ---------------------------------------------------------------------------
# Genişletilmiş pazarlar: iki yarının ortak dağılımı (İY skoru × 2Y skoru) üzerinden.
# Yarılar bağımsız Poisson kabul edilir; MS'e bağlı olanlarda maç sonu matrisi (DC) esas alınır.
# ---------------------------------------------------------------------------
HALF_MAX = 7


def derive_full(lh: float, la: float, rho: float, ht_share: float) -> dict[str, float]:
    out = derive(lh, la, rho, ht_share)
    m = score_matrix(lh, la, rho)
    n = m.shape[0]
    H, A = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    tot = H + A
    r = _res(H, A)
    kg = (H > 0) & (A > 0)

    # MS + x,5 A/Ü (tüm çizgiler) ve KG + x,5 A/Ü
    for ln in (1.5, 2.5, 3.5, 4.5):
        for k, s in enumerate(RES):
            out[f"MSAU{ln}|{s}/U"] = float(m[(r == k) & (tot > ln)].sum())
            out[f"MSAU{ln}|{s}/A"] = float(m[(r == k) & (tot < ln)].sum())
        for kgv, mask in (("VAR", kg), ("YOK", ~kg)):
            out[f"KGAU{ln}|U/{kgv}"] = float(m[mask & (tot > ln)].sum())
            out[f"KGAU{ln}|A/{kgv}"] = float(m[mask & (tot < ln)].sum())

    # Kaç farkla kazanır
    d = H - A
    out.update({"FARK|EV3+": float(m[d >= 3].sum()), "FARK|EV2": float(m[d == 2].sum()), "FARK|EV1": float(m[d == 1].sum()),
                "FARK|X": float(m[d == 0].sum()), "FARK|DEP1": float(m[d == -1].sum()), "FARK|DEP2": float(m[d == -2].sum()),
                "FARK|DEP3+": float(m[d <= -3].sum())})

    # İlk golü kim atar: gol olursa ilk golün sahibi, gol oranlarıyla orantılı
    p00 = float(m[0, 0])
    out["ILKGOL|1"] = (1 - p00) * lh / (lh + la)
    out["ILKGOL|2"] = (1 - p00) * la / (lh + la)
    out["ILKGOL|YOK"] = p00

    # Yarıların ortak dağılımı
    m1, m2 = half_matrices(lh, la, ht_share, HALF_MAX)
    g = np.arange(HALF_MAX + 1)
    h1, a1, h2, a2 = np.meshgrid(g, g, g, g, indexing="ij")
    J = m1[:, :, None, None] * m2[None, None, :, :]
    J = J / J.sum()

    def P(mask) -> float:
        return float(J[mask].sum())

    kg1, kg2 = (h1 > 0) & (a1 > 0), (h2 > 0) & (a2 > 0)
    out["2YKG|VAR"], out["2YKG|YOK"] = P(kg2), P(~kg2)
    out["YARIKG|E/E"], out["YARIKG|E/H"] = P(kg1 & kg2), P(kg1 & ~kg2)
    out["YARIKG|H/E"], out["YARIKG|H/H"] = P(~kg1 & kg2), P(~kg1 & ~kg2)
    t1, t2 = h1 + a1, h2 + a2
    out["COKYARI|1"], out["COKYARI|E"], out["COKYARI|2"] = P(t1 > t2), P(t1 == t2), P(t1 < t2)
    out["EVCOKYARI|1"], out["EVCOKYARI|E"], out["EVCOKYARI|2"] = P(h1 > h2), P(h1 == h2), P(h1 < h2)
    out["DEPCOKYARI|1"], out["DEPCOKYARI|E"], out["DEPCOKYARI|2"] = P(a1 > a2), P(a1 == a2), P(a1 < a2)
    for key, mask in (("IKIYARI15A", (t1 < 1.5) & (t2 < 1.5)), ("IKIYARI15U", (t1 > 1.5) & (t2 > 1.5)),
                      ("EVIKIYARIGOL", (h1 > 0) & (h2 > 0)), ("DEPIKIYARIGOL", (a1 > 0) & (a2 > 0)),
                      ("EVYARIKAZ", (h1 > a1) | (h2 > a2)), ("DEPYARIKAZ", (a1 > h1) | (a2 > h2)),
                      ("EVIKIYARIKAZ", (h1 > a1) & (h2 > a2)), ("DEPIKIYARIKAZ", (a1 > h1) & (a2 > h2))):
        p = P(mask)
        out[f"{key}|E"], out[f"{key}|H"] = p, 1 - p
    # İlk yarı ek pazarlar
    o1 = float(m1[np.subtract.outer(g, g) > 0].sum()); x1 = float(np.trace(m1)); w1 = 1 - o1 - x1
    out.update({"IYCS|1X": o1 + x1, "IYCS|12": o1 + w1, "IYCS|X2": x1 + w1})
    H1, A1 = np.meshgrid(g, g, indexing="ij")
    tek1 = float(m1[(H1 + A1) % 2 == 1].sum())
    out["IYTC|TEK"], out["IYTC|CIFT"] = tek1, 1 - tek1
    acc = 0.0
    for i in range(3):
        for j in range(3):
            out[f"IYSKOR|{i}-{j}"] = float(m1[i, j]); acc += float(m1[i, j])
    out["IYSKOR|DIGER"] = 1 - acc
    r1 = _res(H1, A1)
    kgh = (H1 > 0) & (A1 > 0)
    for k, s in enumerate(RES):
        out[f"IYMSAU1.5|{s}/A"] = float(m1[(r1 == k) & (H1 + A1 < 1.5)].sum())
        out[f"IYMSAU1.5|{s}/U"] = float(m1[(r1 == k) & (H1 + A1 > 1.5)].sum())
        out[f"IYMSKG|{s}/VAR"] = float(m1[(r1 == k) & kgh].sum())
        out[f"IYMSKG|{s}/YOK"] = float(m1[(r1 == k) & ~kgh].sum())
    # Takımların ilk yarı golleri
    for ln in (0.5, 1.5):
        u = float(m1[H1 > ln].sum()); out[f"EVIYAU{ln}|U"], out[f"EVIYAU{ln}|A"] = u, 1 - u
        u = float(m1[A1 > ln].sum()); out[f"DEPIYAU{ln}|U"], out[f"DEPIYAU{ln}|A"] = u, 1 - u
    # Skor 'diğer' bilyoner listesine göre ayrıca hesaplanır (bkz. bilyoner_map)
    out["_matrix"] = m  # type: ignore[assignment]
    out["_m1"] = m1  # type: ignore[assignment]
    return out
