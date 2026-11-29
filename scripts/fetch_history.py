"""football-data.co.uk'tan geçmiş maç sonuçlarını ve kapanış oranlarını indirir.

Her lig için son N sezonun CSV'si data/history/<lig>.csv dosyasında birleştirilir.
Sütunlar: Date, HomeTeam, AwayTeam, FTHG, FTAG, HTHG, HTAG ve oranlar
(Pinnacle kapanış PSCH/PSCD/PSCA, B365 1X2, ve 2.5 alt/üst oranları).
"""
from __future__ import annotations

import io
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd

LEAGUES = {
    "T1": "Türkiye Süper Lig",
    "E0": "İngiltere Premier Lig", "E1": "İngiltere Championship", "E2": "İngiltere League One",
    "SP1": "İspanya La Liga", "SP2": "İspanya La Liga 2",
    "D1": "Almanya Bundesliga", "D2": "Almanya 2. Bundesliga",
    "I1": "İtalya Serie A", "I2": "İtalya Serie B",
    "F1": "Fransa Ligue 1", "F2": "Fransa Ligue 2",
    "N1": "Hollanda Eredivisie", "B1": "Belçika Pro Lig", "P1": "Portekiz Liga",
    "SC0": "İskoçya Premiership", "G1": "Yunanistan Süper Lig",
}
KEEP = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HTHG", "HTAG",
        # bahis anı (maçtan ~2 gün önce toplanan) oranlar
        "B365H", "B365D", "B365A", "B365>2.5", "B365<2.5", "PSH", "PSD", "PSA", "P>2.5", "P<2.5",
        "AvgH", "AvgD", "AvgA", "Avg>2.5", "Avg<2.5",
        # kapanış oranları (yalnızca geçmiş maçların gücünü ölçmek ve değerlendirme için)
        "PSCH", "PSCD", "PSCA", "PC>2.5", "PC<2.5", "AvgCH", "AvgCD", "AvgCA", "AvgC>2.5", "AvgC<2.5"]


def seasons(n: int) -> list[str]:
    today = date.today()
    start = today.year if today.month >= 7 else today.year - 1
    return [f"{(y) % 100:02d}{(y + 1) % 100:02d}" for y in range(start - n + 1, start + 1)]


def get(url: str) -> bytes | None:
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (iddaa-analiz kisisel)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if attempt == 2:
                print(f"  ! {url}: {e}", file=sys.stderr)
            time.sleep(2 * (attempt + 1))
    return None


def main(out_dir: str = "data/history", n_seasons: int = 4) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for code, name in LEAGUES.items():
        frames = []
        for s in seasons(n_seasons):
            raw = get(f"https://www.football-data.co.uk/mmz4281/{s}/{code}.csv")
            if not raw:
                continue
            try:
                df = pd.read_csv(io.BytesIO(raw), encoding="latin-1", on_bad_lines="skip")
            except Exception as e:  # noqa: BLE001
                print(f"  ! {code} {s}: {e}", file=sys.stderr)
                continue
            df = df[[c for c in KEEP if c in df.columns]].dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"])
            df["Season"] = s
            frames.append(df)
            time.sleep(0.5)
        if not frames:
            continue
        df = pd.concat(frames, ignore_index=True)
        df["Date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
        df = df.dropna(subset=["Date"]).sort_values("Date")
        df.to_csv(out / f"{code}.csv", index=False)
        print(f"{code:4s} {name:28s} {len(df):5d} maç  {df['Date'].min():%Y-%m-%d} → {df['Date'].max():%Y-%m-%d}")


if __name__ == "__main__":
    main()
