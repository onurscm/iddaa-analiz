"""bilyoner pazar kodu (mrst) + çizgi (sov) + seçenek etiketi → modelin pazar anahtarı.

Modelin hesaplayamadığı pazarlar (korner, oyuncu, özel bahisler…) None döner; onlar
yalnızca piyasa olasılığıyla gösterilir.
"""
from __future__ import annotations

import re

_R = {"1": "1", "X": "X", "2": "2"}


def _line(sov) -> str | None:
    try:
        return f"{float(sov):.1f}"
    except (TypeError, ValueError):
        return None


def _au(label: str) -> str | None:
    if "Alt" in label:
        return "A"
    if "Üst" in label:
        return "U"
    return None


def _kg(label: str) -> str | None:
    if "Var" in label:
        return "VAR"
    if "Yok" in label:
        return "YOK"
    return None


def _res_tok(label: str) -> str | None:
    m = re.search(r"(?:MS|İY|2\.Y|HMS)\s*([1X2])\b", label)
    return m.group(1) if m else None


def _score(label: str) -> str | None:
    m = re.fullmatch(r"\s*(\d+):(\d+)\s*", label)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    if label.strip().lower().startswith("diğer"):
        return "DIGER"
    return None


YESNO = {"Evet": "E", "Hayır": "H"}


def model_key(mrst: int, sov, label: str, mrn: str = "") -> str | None:
    ln = _line(sov)
    L = label.strip()
    if mrst == 1:
        r = _res_tok(L); return f"MS|{r}" if r else None
    if mrst == 92:
        m = re.search(r"([1X])-([X2])", L); return f"CS|{m.group(1)}{m.group(2)}" if m else None
    if mrst == 101 and ln:
        s = _au(L); return f"AU{ln}|{s}" if s else None
    if mrst == 89:
        s = _kg(L); return f"KG|{s}" if s else None
    if mrst == 88:
        r = _res_tok(L); return f"IY|{r}" if r else None
    if mrst == 60 and ln:
        s = _au(L); return f"IYAU{ln}|{s}" if s else None
    if mrst == 4:
        m = re.match(r"(\d+-\d+|\d+\+)", L); return f"TG|{m.group(1)}" if m else None
    if mrst in (603, 604) and ln:
        s = _au(L); return f"{'EV' if mrst == 603 else 'DEP'}AU{ln}|{s}" if s else None
    if mrst == 7 and ln:
        r, s = _res_tok(L), _au(L); return f"MSAU{ln}|{r}/{s}" if r and s and ln in ("1.5", "2.5", "3.5", "4.5") else None
    if mrst == 720:
        s = _kg(L); return f"IYKG|{s}" if s else None
    if mrst == 821:
        s = _kg(L); return f"2YKG|{s}" if s else None
    if mrst == 90:
        m = re.fullmatch(r"([1X2])/([1X2])", L); return f"IYMS|{m.group(1)}/{m.group(2)}" if m else None
    if mrst == 100:
        m = re.search(r"\((\d+)-(\d+)\)", mrn or "")
        r = _res_tok(L)
        if m and r:
            h = int(m.group(1)) - int(m.group(2))
            if h in (-3, -2, -1, 1, 2, 3):
                return f"HND{h:+d}|{r}"
        return None
    if mrst == 698:
        r, s = _res_tok(L), _kg(L); return f"MSKG|{r}/{s}" if r and s else None
    if mrst == 700 and ln:
        s, k = _au(L), _kg(L); return f"KGAU{ln}|{s}/{k}" if s and k else None
    if mrst == 91:
        return "TC|TEK" if "Tek" in L else "TC|CIFT" if "Çift" in L else None
    if mrst == 719:
        return "IYTC|TEK" if "Tek" in L else "IYTC|CIFT" if "Çift" in L else None
    if mrst == 86:
        s = _score(L); return f"SKOR|{s}" if s else None
    if mrst == 717:
        s = _score(L); return f"IYSKOR|{s}" if s else None
    if mrst == 36:
        r = _res_tok(L); return f"2Y|{r}" if r else None
    if mrst == 77:
        m = re.search(r"([1X])-([X2])", L); return f"IYCS|{m.group(1)}{m.group(2)}" if m else None
    if mrst == 87:
        return "ILKGOL|1" if "Ev" in L else "ILKGOL|2" if "Dep" in L else "ILKGOL|YOK" if "Olmaz" in L else None
    if mrst in (6, 84, 85):
        pre = {6: "COKYARI", 84: "EVCOKYARI", 85: "DEPCOKYARI"}[mrst]
        return f"{pre}|1" if L.startswith("1") else f"{pre}|2" if L.startswith("2") else f"{pre}|E" if "Eşit" in L else None
    if mrst in (729, 730, 861, 862, 727, 728, 69, 72):
        pre = {729: "IKIYARI15A", 730: "IKIYARI15U", 861: "EVIKIYARIGOL", 862: "DEPIKIYARIGOL",
               727: "EVYARIKAZ", 728: "DEPYARIKAZ", 69: "EVIKIYARIKAZ", 72: "DEPIKIYARIKAZ"}[mrst]
        s = YESNO.get(L); return f"{pre}|{s}" if s else None
    if mrst == 866:
        m = re.fullmatch(r"(Evet|Hayır)/(Evet|Hayır)", L)
        return f"YARIKG|{YESNO[m.group(1)]}/{YESNO[m.group(2)]}" if m else None
    if mrst == 11:
        m = re.match(r"(Ev|Dep)\s+(\d\+?)\s+Fark", L)
        if m:
            return f"FARK|{'EV' if m.group(1) == 'Ev' else 'DEP'}{m.group(2)}"
        return "FARK|X" if "Berabere" in L else None
    if mrst == 724 and ln:
        r, s = _res_tok(L), _au(L); return f"IYMSAU1.5|{r}/{s}" if r and s and ln == "1.5" else None
    if mrst in (722, 723) and ln:
        s = _au(L); return f"{'EV' if mrst == 722 else 'DEP'}IYAU{ln}|{s}" if s else None
    if mrst == 699:
        r, s = _res_tok(L), _kg(L); return f"IYMSKG|{r}/{s}" if r and s else None
    return None


def score_other(probs: dict, listed: list[str], prefix: str) -> float | None:
    """'Diğer' skor seçeneği: bültende listelenmeyen tüm skorların olasılığı."""
    import numpy as np
    mat = probs.get("_matrix" if prefix == "SKOR" else "_m1")
    if mat is None:
        return None
    taken = 0.0
    for s in listed:
        if s == "DIGER":
            continue
        i, j = (int(x) for x in s.split("-"))
        if i < mat.shape[0] and j < mat.shape[1]:
            taken += float(mat[i, j])
    return max(0.0, float(np.sum(mat)) - taken)


def score_prob(probs: dict, key: str) -> float | None:
    """SKOR|i-j ve IYSKOR|i-j için matristen doğrudan olasılık (listede olmayan uç skorlar)."""
    mk, sel = key.split("|", 1)
    mat = probs.get("_matrix" if mk == "SKOR" else "_m1" if mk == "IYSKOR" else None)
    if mat is None or sel == "DIGER":
        return None
    i, j = (int(x) for x in sel.split("-"))
    return float(mat[i, j]) if i < mat.shape[0] and j < mat.shape[1] else 0.0
