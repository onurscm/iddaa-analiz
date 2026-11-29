"""Oranlardan olasılık, model–piyasa harmanı ve değer hesabı."""
from __future__ import annotations

import math

from scipy.optimize import brentq


def devig(odds: list[float], total: float = 1.0) -> list[float]:
    """Kâr payını Shin yöntemiyle ayıklar.

    Shin (1993), bahis şirketinin içeriden bilgili oyunculara karşı korunmak için marjı
    düşük olasılıklı seçeneklere daha çok yüklediğini varsayar. Basit orantılamadan daha
    isabetlidir ve iddaa'daki gibi yüksek (%15–25) marjlarda 'power' yöntemi kadar uç
    sonuçlar vermez.
    total: seçeneklerin olasılık toplamı. Birbirini dışlamayan pazarlarda 1'den büyüktür
    (Çifte Şans'ta 2); bu durumda orantılı ayıklanır.
    """
    q = [1.0 / o for o in odds if o and o > 1.0]
    if len(q) != len(odds) or len(q) < 2:
        return [float("nan")] * len(odds)
    s = sum(q)
    if total != 1.0 or s <= 1.0:
        return [x * total / s for x in q]

    def ps(z: float) -> list[float]:
        return [(math.sqrt(z * z + 4 * (1 - z) * x * x / s) - z) / (2 * (1 - z)) for x in q]

    try:
        z = brentq(lambda z: sum(ps(z)) - 1.0, 0.0, 0.99)
    except ValueError:
        return [x / s for x in q]
    return ps(z)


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
