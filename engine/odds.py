"""Oranlardan olasılık, model–piyasa harmanı ve değer hesabı."""
from __future__ import annotations

import math

from scipy.optimize import brentq


def devig(odds: list[float], total: float = 1.0) -> list[float]:
    """Kâr payını 'power' yöntemiyle ayıklar: Σ (1/o_i)^k = 1 olacak k bulunur.

    Basit orantılamaya göre favori–sürpriz yanlılığını daha iyi düzeltir; bahis şirketleri
    marjı çoğunlukla düşük olasılıklı seçeneklere yükler.
    total: seçeneklerin olasılık toplamı. Birbirini dışlamayan pazarlarda 1'den büyüktür
    (Çifte Şans'ta her sonuç iki seçenekte yer aldığı için toplam 2'dir).
    """
    q = [1.0 / o for o in odds if o and o > 1.0]
    if len(q) != len(odds) or len(q) < 2:
        return [float("nan")] * len(odds)
    s = sum(q)
    if total != 1.0:  # birbirini dışlamayan pazar: power yöntemi tanımsız, orantılı ayıkla
        return [x * total / s for x in q]
    if s <= total:  # marj yok ya da negatif (nadir): orantılı normalize
        return [x * total / s for x in q]
    try:
        k = brentq(lambda k: sum(x ** k for x in q) - total, 1.0, 500.0)
    except ValueError:  # çok düşük oranlı (≈1.01) uç durumlarda orantılı yönteme düş
        return [x * total / s for x in q]
    return [x ** k for x in q]


def margin(odds: list[float], total: float = 1.0) -> float:
    return sum(1.0 / o for o in odds) / total - 1.0


def blend(p_model: list[float], p_market: list[float], w: float) -> list[float]:
    """Logaritmik havuzlama: p ∝ p_model^w · p_market^(1-w). w=0 piyasa, w=1 model."""
    raw = []
    for pm, pk in zip(p_model, p_market):
        pm = min(max(pm, 1e-6), 1 - 1e-6)
        pk = min(max(pk, 1e-6), 1 - 1e-6)
        raw.append(math.exp(w * math.log(pm) + (1 - w) * math.log(pk)))
    s = sum(raw)
    return [r / s for r in raw]


def expected_value(p: float, odd: float) -> float:
    return p * odd - 1.0


def kelly(p: float, odd: float, fraction: float = 0.25, cap: float = 0.02) -> float:
    """Kasanın yüzde kaçı: çeyrek Kelly, en fazla %2 (tahmin hatasına karşı temkinli)."""
    b = odd - 1.0
    if b <= 0:
        return 0.0
    f = (p * odd - 1.0) / b
    return max(0.0, min(cap, f * fraction))
