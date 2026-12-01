"""bilyoner futbol bültenini çekip data/odds.json (ortak biçim) olarak yazar.

Kaynak: bilyoner'in kendi web sayfasının kullandığı bülten uç noktası. Her maç için özet
pazarlar burada gelir.

bilyoner kodları (mrt / mrst) → ortak anahtar:
  1/1   Maç Sonucu            MS|1 X 2
  2/92  Çifte Şans            CS|1X 12 X2
  2/101 Toplam x,5 Alt/Üst     AU{x}|A U
  2/89  Karşılıklı Gol        KG|VAR YOK
  2/88  İlk Yarı Sonucu       IY|1 X 2
  2/60  İlk Yarı x,5 Alt/Üst   IYAU{x}|A U
  2/4   Toplam Gol Aralığı    TG|0-1 2-3 4-5 6+

Yerel deneme: python scripts/fetch_odds.py --file kayitli_bulten.json
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

LIST_URL = "https://www.bilyoner.com/api/v3/mobile/aggregator/gamelist/all/v1?tabType=1&bulletinType=2"
DETAIL_URL = "https://www.bilyoner.com/api/v3/mobile/aggregator/match-card/{id}/odds?isLiveEvent=false&isPopular=false"
DETAIL_DIR = Path("data/detail")
DETAIL_HORIZON_H = 48
import re as _re
# Yalnızca UEFA kupaları: "Afrika/CAF/AFC Şampiyonlar Ligi" gibi diğer kıta turnuvaları hariç
UEFA_RE = _re.compile(r"(^uefa\b|^(şampiyonlar ligi|avrupa ligi|avrupa konferans ligi|konferans ligi)\b)", _re.I)
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "tr-TR,tr;q=0.9",
    "Referer": "https://www.bilyoner.com/iddaa/futbol",
}

SEL = {
    (1, 1): ("MS", {1: "1", 2: "X", 3: "2"}),
    (2, 92): ("CS", {1: "1X", 2: "12", 3: "X2"}),
    (2, 101): ("AU{sov}", {1: "A", 2: "U"}),
    (2, 89): ("KG", {1: "VAR", 2: "YOK"}),
    (2, 88): ("IY", {1: "1", 2: "X", 3: "2"}),
    (2, 60): ("IYAU{sov}", {1: "A", 2: "U"}),
    (2, 4): ("TG", {1: "0-1", 2: "2-3", 3: "4-5", 4: "6+"}),
}


def get_json(url: str, attempts: int = 3) -> dict:
    last = None
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(min(60, 4 * 2 ** attempt))  # 4, 8, 16, 32, 60 sn
    raise RuntimeError(f"{url}: {last}")


def convert_odd(o: dict) -> tuple[str, float] | None:
    key = (o.get("mrt"), o.get("mrst"))
    if key not in SEL:
        return None
    mk, sels = SEL[key]
    s = sels.get(o.get("ocn"))
    if s is None:
        return None
    if "{sov}" in mk:
        if o.get("sov") is None:
            return None
        mk = mk.format(sov=f"{float(o['sov']):.1f}")
    try:
        val = float(o["val"])
    except (KeyError, TypeError, ValueError):
        return None
    if val <= 1.0:
        return None
    return f"{mk}|{s}", val


def convert(data: dict, now_ms: float) -> list[dict]:
    events = []
    for e in data.get("events", {}).values():
        if e.get("esdl", 0) < now_ms - 5 * 60 * 1000:  # başlamış maçlar
            continue
        odds = {}
        for g in e.get("marketGroups", []) or []:
            for o in g.get("odds", []) or []:
                c = convert_odd(o)
                if c:
                    odds[c[0]] = c[1]
        if "MS|1" not in odds:
            continue
        events.append({
            "_esdl": e["esdl"],
            "uefa": bool(UEFA_RE.search(e.get("lgn") or "")),
            "id": str(e["id"]),
            "kickoff": datetime.fromtimestamp(e["esdl"] / 1000, tz=timezone.utc).isoformat(),
            "league": (e.get("lgn") or "").strip(),
            "competitionId": e.get("competitionId"),
            "home": (e.get("htn") or "").strip(),
            "away": (e.get("atn") or "").strip(),
            "mbs": e.get("mbs"),
            "channel": (e.get("chnl") or "").strip() or None,
            "odds": odds,
        })
    events.sort(key=lambda x: x["kickoff"])
    return events


def normalize_detail(raw: dict) -> list[dict]:
    """match-card yanıtı → pazar listesi. Aynı pazar 'Tümü' ve kendi sekmesinde tekrar eder; tekilleştirilir."""
    markets: dict[int, dict] = {}
    for tab in raw.get("oddGroupTabs", []) or []:
        title = tab.get("title") or ""
        for grp in tab.get("matchCardOdds", []) or []:
            for o in grp.get("oddList", []) or []:
                if "id" not in o or o.get("mrt") not in (1, 2):
                    continue
                try:
                    val = float(o["val"])
                except (KeyError, TypeError, ValueError):
                    continue
                mid = o.get("mrId")
                mk = markets.get(mid)
                if mk is None:
                    mk = markets[mid] = {"id": mid, "name": o.get("mrn") or grp.get("name"), "mrst": o.get("mrst"),
                                         "sov": o.get("sov"), "mbs": o.get("mbs") or grp.get("mbs"), "tab": None,
                                         "order": grp.get("matchCardOrder", 9999), "sels": {}}
                if title and title != "Tümü" and not mk["tab"]:
                    mk["tab"] = title
                if val > 1.0:
                    mk["sels"][o["id"]] = {"l": (o.get("n") or "").strip(), "o": val, "ocn": o.get("ocn")}
    out = []
    for mk in sorted(markets.values(), key=lambda x: x["order"]):
        sels = sorted(mk.pop("sels").values(), key=lambda x: x["ocn"] or 0)
        if sels:
            mk["sels"] = sels
            out.append(mk)
    return out


def fetch_details(events: list[dict], now_ms: float) -> int:
    """Önbellekli detay çekimi. Yakın maçlar sık, uzak maçlar seyrek yenilenir."""
    from concurrent.futures import ThreadPoolExecutor
    DETAIL_DIR.mkdir(parents=True, exist_ok=True)
    todo = []
    for e in events:
        hours = (e["_esdl"] - now_ms) / 3.6e6
        if hours > DETAIL_HORIZON_H:
            continue
        ttl_min = 25 if hours < 6 else 120 if hours < 24 else 360
        f = DETAIL_DIR / f"{e['id']}.json"
        if f.exists() and (time.time() - f.stat().st_mtime) / 60 < ttl_min:
            continue
        todo.append(e["id"])

    def one(eid):
        try:
            raw = get_json(DETAIL_URL.format(id=eid))
            mk = normalize_detail(raw)
            if mk:
                (DETAIL_DIR / f"{eid}.json").write_text(json.dumps(mk, ensure_ascii=False, separators=(",", ":")))
                return 1
        except Exception as ex:  # noqa: BLE001
            print(f"  ! detay {eid}: {ex}", file=sys.stderr)
        return 0

    with ThreadPoolExecutor(max_workers=6) as pool:
        n = sum(pool.map(one, todo))
    # artık bültende olmayan maçların detaylarını sil
    keep = {e["id"] for e in events}
    for f in DETAIL_DIR.glob("*.json"):
        if f.stem not in keep:
            f.unlink()
    return n


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--file":
        data = json.loads(Path(sys.argv[2]).read_text())
        now_ms = 0
    else:
        data = get_json(LIST_URL, attempts=5)  # bülten olmadan devam edilemez: daha ısrarlı dene
        now_ms = time.time() * 1000
    events = convert(data, now_ms)
    if not events:
        sys.exit("bilyoner bülteninde maç bulunamadı; veri biçimi değişmiş olabilir.")
    if now_ms:
        n = fetch_details(events, now_ms)
        print(f"{n} maçın detayı yenilendi")
    for e in events:
        e.pop("_esdl", None)
    Path("data").mkdir(exist_ok=True)
    Path("data/odds.json").write_text(json.dumps({
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "bilyoner", "events": events,
    }, ensure_ascii=False))
    print(f"{len(events)} maç, {sum(len(x['odds']) for x in events)} oran")


if __name__ == "__main__":
    main()
