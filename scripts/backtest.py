"""Geriye dönük (walk-forward) test.

Her lig için test döneminde her hafta, yalnızca o haftadan ÖNCEKİ maçlarla model yeniden
kurulur ve o haftanın maçları tahmin edilir; geleceği görmek yoktur.

Ölçülenler:
- Log loss / Brier: model, piyasa (Pinnacle kapanış, marjı ayıklanmış) ve harmanlar.
- Değer bahsi simülasyonu: önerilen seçeneklere 1 birim yatırılsaydı getiri (ROI).
  İddaa oranları uluslararası oranlardan düşük olduğu için oranlar iddaa benzeri
  marja çekilerek de hesaplanır; asıl bakılması gereken o satırdır.

Çıktı: data/backtest.json (arayüzdeki "Başarı" ekranı ve canlı ayarlar buradan okunur).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.markets import derive  # noqa: E402
from engine.model import fit  # noqa: E402
from engine.odds import blend, devig  # noqa: E402

HIST = Path("data/history")
WEIGHTS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0]
EV_THRESHOLDS = [0.02, 0.04, 0.06, 0.08, 0.10]
IDDAA_MARGIN = 0.10  # 1X2 için yaklaşık iddaa kâr payı varsayımı
WINDOW_DAYS = 3 * 365


def to_margin(odds: list[float], target: float) -> list[float]:
    p = devig(odds)
    if any(math.isnan(x) for x in p):
        return [float("nan")] * len(odds)
    # aynı olasılıklar, power yöntemiyle hedef marja şişirilmiş oranlar
    from scipy.optimize import brentq
    try:
        k = brentq(lambda k: sum(x ** (1 / k) for x in p) - (1 + target), 1.0001, 5.0)
    except ValueError:
        return [float("nan")] * len(odds)
    return [1 / (x ** (1 / k)) for x in p]


def ll(p: float) -> float:
    return -math.log(max(p, 1e-9))


def run_league(code: str, df: pd.DataFrame, test_from: pd.Timestamp) -> list[dict]:
    rows = []
    df = df.sort_values("Date")
    test = df[df["Date"] >= test_from]
    for week, chunk in test.groupby(test["Date"].dt.to_period("W")):
        start = chunk["Date"].min()
        train = df[(df["Date"] < start) & (df["Date"] >= start - pd.Timedelta(days=WINDOW_DAYS))]
        if len(train) < 150:
            continue
        days = (start - train["Date"]).dt.days.to_numpy()
        ht_ok = train[["HTHG", "HTAG"]].notna().all(axis=1)
        params = fit(list(train["HomeTeam"]), list(train["AwayTeam"]),
                     train["FTHG"].to_numpy(), train["FTAG"].to_numpy(), days,
                     train.loc[ht_ok, "HTHG"].reindex(train.index).fillna(0).to_numpy(),
                     train.loc[ht_ok, "HTAG"].reindex(train.index).fillna(0).to_numpy())
        for _, m in chunk.iterrows():
            lh, la = params.rates(m["HomeTeam"], m["AwayTeam"])
            pr = derive(lh, la, params.rho, params.ht_share)
            res = 0 if m["FTHG"] > m["FTAG"] else 1 if m["FTHG"] == m["FTAG"] else 2
            ou = 1 if m["FTHG"] + m["FTAG"] > 2.5 else 0
            mk = [m.get("PSCH"), m.get("PSCD"), m.get("PSCA")]
            if any(pd.isna(x) for x in mk):
                mk = [m.get("AvgCH"), m.get("AvgCD"), m.get("AvgCA")]
            bet = [m.get("B365H"), m.get("B365D"), m.get("B365A")]
            mou = [m.get("PC>2.5"), m.get("PC<2.5")]
            bou = [m.get("B365>2.5"), m.get("B365<2.5")]
            rows.append({
                "lg": code, "date": m["Date"].strftime("%Y-%m-%d"), "home": m["HomeTeam"], "away": m["AwayTeam"],
                "res": res, "ou": ou, "rel": params.reliability(m["HomeTeam"], m["AwayTeam"]),
                "p1x2": [pr["MS|1"], pr["MS|X"], pr["MS|2"]], "pou": [pr["AU2.5|U"], pr["AU2.5|A"]],
                "mk1x2": None if any(pd.isna(x) for x in mk) else [float(x) for x in mk],
                "bet1x2": None if any(pd.isna(x) for x in bet) else [float(x) for x in bet],
                "mkou": None if any(pd.isna(x) for x in mou) else [float(x) for x in mou],
                "betou": None if any(pd.isna(x) for x in bou) else [float(x) for x in bou],
            })
    return rows


def evaluate(rows: list[dict]) -> dict:
    out = {"n": len(rows)}
    for mkt, pkey, mkey, bkey, ykey in (("MS", "p1x2", "mk1x2", "bet1x2", "res"), ("AU2.5", "pou", "mkou", "betou", "ou")):
        rs = [r for r in rows if r[mkey] and r[bkey]]
        if len(rs) < 100:
            continue
        sec = {"n": len(rs), "logloss": {}}
        for r in rs:
            r["_mp"] = devig(r[mkey])
        rs = [r for r in rs if not any(math.isnan(x) for x in r["_mp"]) and min(r[bkey]) > 1.0]
        for w in WEIGHTS:
            sec["logloss"][str(w)] = float(np.mean([ll(blend(r[pkey], r["_mp"], w)[r[ykey] if mkt == "MS" else (0 if r[ykey] else 1)]) for r in rs]))
        best_w = min(WEIGHTS[:-1], key=lambda w: sec["logloss"][str(w)])  # 1.0 = saf model, harman dışı
        sec["best_w"] = best_w
        sec["model_vs_market"] = sec["logloss"]["1.0"] - sec["logloss"]["0.0"]
        sims = {}
        for odds_kind in ("b365", "iddaa"):
            for th in EV_THRESHOLDS:
                n = won = 0
                profit = 0.0
                for r in rs:
                    p = blend(r[pkey], r["_mp"], best_w)
                    odds = r[bkey] if odds_kind == "b365" else to_margin(r[bkey], IDDAA_MARGIN if mkt == "MS" else 0.08)
                    y = r[ykey] if mkt == "MS" else (0 if r[ykey] else 1)
                    for k, (pk, o) in enumerate(zip(p, odds)):
                        if math.isnan(o) or pk < 0.25:
                            continue
                        if pk * o - 1 >= th:
                            n += 1
                            if k == y:
                                won += 1
                                profit += o - 1
                            else:
                                profit -= 1
                sims[f"{odds_kind}@{th}"] = {"bets": n, "hit": won / n if n else None, "roi": profit / n if n else None}
        sec["value_sim"] = sims
        out[mkt] = sec
    return out


def main() -> None:
    all_rows = []
    per = {}
    for f in sorted(HIST.glob("*.csv")):
        df = pd.read_csv(f, parse_dates=["Date"])
        if len(df) < 600:
            continue
        test_from = df["Date"].max() - pd.Timedelta(days=420)  # yaklaşık son bir buçuk sezon
        rows = run_league(f.stem, df, test_from)
        per[f.stem] = evaluate(rows)
        all_rows += rows
        ms = per[f.stem].get("MS", {})
        print(f"{f.stem:4s} {len(rows):5d} maç  w*={ms.get('best_w')}  model-piyasa Δlogloss={ms.get('model_vs_market', float('nan')):+.4f}", flush=True)
    overall = evaluate(all_rows)
    recent = sorted(all_rows, key=lambda r: r["date"])[-400:]
    for r in recent:
        r.pop("_mp", None)
    report = {"overall": overall, "leagues": per, "iddaa_margin_assumption": IDDAA_MARGIN, "recent": recent}
    Path("data").mkdir(exist_ok=True)
    Path("data/backtest.json").write_text(json.dumps(report, ensure_ascii=False))
    print(json.dumps({k: v for k, v in overall.items()}, ensure_ascii=False, indent=1)[:4000])


if __name__ == "__main__":
    main()
