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


def get_json(url: str) -> dict:
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (attempt + 1))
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


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--file":
        data = json.loads(Path(sys.argv[2]).read_text())
        now_ms = 0
    else:
        data = get_json(LIST_URL)
        now_ms = time.time() * 1000
    events = convert(data, now_ms)
    if not events:
        sys.exit("bilyoner bülteninde maç bulunamadı; veri biçimi değişmiş olabilir.")
    Path("data").mkdir(exist_ok=True)
    Path("data/odds.json").write_text(json.dumps({
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "bilyoner", "events": events,
    }, ensure_ascii=False))
    print(f"{len(events)} maç, {sum(len(x['odds']) for x in events)} oran")


if __name__ == "__main__":
    main()
