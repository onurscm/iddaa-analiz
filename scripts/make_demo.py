"""Arayüz geliştirmek için ÖRNEK veri üretir (gerçek değildir, "demo": true işaretlidir).

Gerçek takım adlarıyla sentetik bir geçmiş ve iddaa benzeri marjlı oranlar oluşturur,
ardından predict.py'nin okuyacağı data/odds.json dosyasını yazar.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.markets import derive  # noqa: E402

LEAGUES = {
    "T1": ("Türkiye Süper Lig", ["Galatasaray", "Fenerbahce", "Besiktas", "Trabzonspor", "Buyuksehyr", "Samsunspor",
                                  "Goztep", "Kasimpasa", "Rizespor", "Antalyaspor", "Kayserispor", "Alanyaspor",
                                  "Konyaspor", "Gaziantep", "Eyupspor", "Kocaelispor", "Genclerbirligi", "Karagumruk"],
           {"Buyuksehyr": "Başakşehir", "Fenerbahce": "Fenerbahçe", "Besiktas": "Beşiktaş", "Goztep": "Göztepe",
            "Kasimpasa": "Kasımpaşa", "Rizespor": "Çaykur Rizespor", "Eyupspor": "Eyüpspor", "Genclerbirligi": "Gençlerbirliği",
            "Karagumruk": "Fatih Karagümrük", "Gaziantep": "Gaziantep FK"}),
    "E0": ("İngiltere Premier Lig", ["Arsenal", "Liverpool", "Man City", "Chelsea", "Man United", "Tottenham",
                                      "Newcastle", "Aston Villa", "Brighton", "Nott'm Forest", "Wolves", "Everton",
                                      "Fulham", "Brentford", "Crystal Palace", "Bournemouth", "West Ham", "Leeds", "Sunderland", "Burnley"],
           {"Man City": "Manchester City", "Man United": "Manchester United", "Nott'm Forest": "Nottingham Forest",
            "Wolves": "Wolverhampton"}),
}


def main(seed: int = 7) -> None:
    rng = np.random.default_rng(seed)
    hist = Path("data/history")
    hist.mkdir(parents=True, exist_ok=True)
    events = []
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    eid = 100000
    for code, (lname, teams, tr) in LEAGUES.items():
        n = len(teams)
        strength = np.linspace(0.45, -0.4, n) + rng.normal(0, 0.08, n)
        att, de = strength * 0.9, strength * 0.7
        rows = []
        start = pd.Timestamp(now.date()) - pd.Timedelta(days=3 * 365)
        for s in range(3):
            for i in range(n):
                for j in range(n):
                    if i == j:
                        continue
                    lh = np.exp(0.1 + 0.25 + att[i] - de[j]); la = np.exp(0.1 + att[j] - de[i])
                    h1, a1 = rng.poisson(lh * .44), rng.poisson(la * .44)
                    h2, a2 = rng.poisson(lh * .56), rng.poisson(la * .56)
                    d = start + pd.Timedelta(days=int(s * 365 + rng.integers(0, 330)))
                    rows.append(dict(Date=d, HomeTeam=teams[i], AwayTeam=teams[j], FTHG=h1 + h2, FTAG=a1 + a2, HTHG=h1, HTAG=a1))
        pd.DataFrame(rows).sort_values("Date").to_csv(hist / f"{code}.csv", index=False)

        order = rng.permutation(n)
        for k in range(0, n - 1, 2):
            i, j = order[k], order[k + 1]
            lh = np.exp(0.1 + 0.25 + att[i] - de[j]) * np.exp(rng.normal(0, .12))
            la = np.exp(0.1 + att[j] - de[i]) * np.exp(rng.normal(0, .12))
            pr = derive(lh, la, -0.05, 0.44)
            groups: dict[str, dict[str, float]] = {}
            for key, p in pr.items():
                mk, sel = key.split("|", 1)
                groups.setdefault(mk, {})[sel] = p
            odds = {}
            for mk, sel in groups.items():
                marg = 0.09 if mk in ("MS", "AU2.5", "KG", "CS") else 0.14 if mk not in ("SKOR", "IYMS") else 0.25
                for s_, p in sel.items():
                    p_noisy = min(0.97, p * np.exp(rng.normal(0, 0.06)))
                    o = round(max(1.01, 1 / min(0.99, p_noisy * (1 + marg))), 2)
                    if o <= 60:
                        odds[f"{mk}|{s_}"] = o
            eid += 1
            ko = now + timedelta(hours=int(rng.integers(2, 70)))
            events.append({"id": str(eid), "kickoff": ko.isoformat(), "league": lname,
                           "home": tr.get(teams[i], teams[i]), "away": tr.get(teams[j], teams[j]),
                           "mbs": int(rng.choice([1, 1, 2, 3])), "odds": odds})
    events.sort(key=lambda e: e["kickoff"])
    Path("data/odds.json").write_text(json.dumps({"fetched_at": now.isoformat(), "source": "örnek", "demo": True,
                                                   "events": events}, ensure_ascii=False))
    print(f"{len(events)} örnek maç yazıldı")


if __name__ == "__main__":
    main()
