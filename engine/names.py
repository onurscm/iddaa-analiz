"""bilyoner'deki Türkçe takım/lig adlarını football-data.co.uk adlarıyla eşleştirir."""
from __future__ import annotations

import difflib
import re
import unicodedata

# bilyoner lig adındaki anahtar kelimeler → football-data lig kodu
# bilyoner lig adı (normalize edilmiş, TAM eşleşme) → football-data lig kodu.
# Tam eşleşme şart: "İngiltere Premier Lig 2" (U21) asla Premier Lig sayılmamalı.
LEAGUE_PATTERNS = [
    (r"turkiye super lig", "T1"),
    (r"ingiltere premier lig", "E0"), (r"ingiltere championship", "E1"), (r"ingiltere (lig 1|league one)", "E2"),
    (r"ispanya la liga", "SP1"), (r"ispanya la liga 2", "SP2"),
    (r"almanya bundesliga", "D1"), (r"almanya 2\. bundesliga", "D2"),
    (r"italya serie a", "I1"), (r"italya serie b", "I2"),
    (r"fransa ligue 1", "F1"), (r"fransa ligue 2", "F2"),
    (r"hollanda eredivisie", "N1"), (r"belcika pro lig", "B1"),
    (r"portekiz (premier lig|liga portugal|1\. lig)", "P1"), (r"iskocya premiership", "SC0"),
    (r"yunanistan super ligi?", "G1"),
]

# Türkçe dışadlar ve kısaltmalar → İngilizce kaynak adı (gerektikçe genişletilir)
ALIASES = {
    "bayern munih": "bayern munich", "koln": "fc koln", "monchengladbach": "m'gladbach",
    "m.gladbach": "m'gladbach", "borussia dortmund": "dortmund", "b.dortmund": "dortmund",
    "e.frankfurt": "ein frankfurt", "eintracht frankfurt": "ein frankfurt",
    "leverkusen": "leverkusen", "bayer leverkusen": "leverkusen",
    "inter": "inter", "inter milan": "inter", "milan": "milan", "ac milan": "milan",
    "roma": "roma", "as roma": "roma", "napoli": "napoli", "juventus": "juventus",
    "manchester united": "man united", "man. united": "man united", "manchester utd": "man united",
    "manchester city": "man city", "man. city": "man city", "tottenham": "tottenham",
    "wolverhampton": "wolves", "nottingham forest": "nott'm forest", "newcastle utd": "newcastle",
    "atletico madrid": "ath madrid", "athletic bilbao": "ath bilbao", "real sociedad": "sociedad",
    "real betis": "betis", "celta vigo": "celta", "psg": "paris sg", "paris saint germain": "paris sg",
    "marsilya": "marseille", "olympique marsilya": "marseille", "lyon": "lyon", "olympique lyon": "lyon",
    "sporting lizbon": "sp lisbon", "sporting": "sp lisbon", "benfica": "benfica", "porto": "porto",
    "fenerbahce": "fenerbahce", "galatasaray": "galatasaray", "besiktas": "besiktas", "trabzonspor": "trabzonspor",
    "basaksehir": "buyuksehyr", "istanbul basaksehir": "buyuksehyr", "rams basaksehir": "buyuksehyr",
    "gaziantep fk": "gaziantep", "kasimpasa": "kasimpasa", "caykur rizespor": "rizespor",
    "sivasspor": "sivasspor", "kayserispor": "kayserispor", "antalyaspor": "antalyaspor",
    "psv eindhoven": "psv eindhoven", "psv": "psv eindhoven", "az alkmaar": "az alkmaar", "ajax": "ajax",
    "feyenoord": "feyenoord", "club brugge": "club brugge", "anderlecht": "anderlecht",
    "celtic": "celtic", "rangers": "rangers", "olympiakos": "olympiakos", "panathinaikos": "panathinaikos",
}

_TR = str.maketrans("çğıöşüÇĞİÖŞÜâîû", "cgiosuCGIOSUaiu")
_STOP = {"fk", "fc", "sk", "jk", "as", "ac", "cf", "sc", "afc", "spor", "kulubu", "a.s.", "a.ş."}


def norm(s: str) -> str:
    s = s.translate(_TR)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9' .]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def league_code(name: str) -> str | None:
    n = norm(name)
    for pat, code in LEAGUE_PATTERNS:
        if re.fullmatch(pat, n):
            return code
    return None


def _core(s: str) -> str:
    return " ".join(w for w in norm(s).split() if w not in _STOP)


def match_team(name: str, candidates: list[str]) -> tuple[str | None, float]:
    """En iyi eşleşen kaynak adı ve 0–1 benzerlik skoru."""
    n = norm(name)
    target = ALIASES.get(n) or ALIASES.get(_core(name)) or n
    by_norm = {norm(c): c for c in candidates}
    if target in by_norm:
        return by_norm[target], 1.0
    core_map = {_core(c): c for c in candidates}
    t = _core(target)
    if t in core_map:
        return core_map[t], 0.97
    best, score = None, 0.0
    for c in candidates:
        cn = _core(c)
        r = difflib.SequenceMatcher(None, t, cn).ratio()
        if t and cn and (t.startswith(cn) or cn.startswith(t)):
            r = max(r, 0.9)
        if r > score:
            best, score = c, r
    return best, score
