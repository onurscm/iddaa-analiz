"""Dürüst geriye dönük (walk-forward) test.

Kurallar
- Her hafta model yalnızca o haftadan ÖNCEKİ bilgiyle kurulur: geçmiş skorlar ve geçmiş
  maçların kapanış oranları. Tahmin edilen maçın kapanış oranı karara asla girmez.
- Bahis anındaki piyasa, bahsin oynandığı sitenin kendi oranıdır (Bet365; canlı sistemde
  karşılığı iddaa). Model bu oranların marjı ayıklanmış haliyle harmanlanır.
- Ayarlar (piyasa temelli güç ağırlığı κ, harman ağırlığı w, değer eşiği) dönemin ilk
  %60'ında seçilir; sonuçlar hiç görülmemiş son %40'ta raporlanır.
- Kapanış oranları yalnızca değerlendirmede kullanılır: CLV = bahis oranı × kapanıştaki
  gerçek olasılık − 1. Pozitif CLV, getiriden çok daha az şansa bağlı bir avantaj göstergesidir.

Çıktı: data/backtest.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.model import fit, score_matrix  # noqa: E402
from engine.odds import blend, devig  # noqa: E402
from engine.ratings import closing_implied, combine, fit_ratings  # noqa: E402

HIST = Path("data/history")
KAPPAS = [0.0, 0.5, 0.8, 1.0]          # piyasa temelli gücün ağırlığı (0 = yalnızca gol modeli)
WEIGHTS = [0.0, 0.1, 0.2, 0.3, 0.5, 1.0]  # modelin bahis sitesi piyasasına karşı ağırlığı
EV_THRESHOLDS = [0.02, 0.04, 0.06, 0.08, 0.10]
IDDAA_MARGIN = {"MS": 0.10, "AU2.5": 0.08}
WINDOW_DAYS = 3 * 365
TUNE_FRAC = 0.6
H, A = np.meshgrid(np.arange(11), np.arange(11), indexing="ij")


def odds_of(m, cols):
    v = [m.get(c) for c in cols]
    if any(x is None or pd.isna(x) or float(x) <= 1.0 for x in v):
        return None
    return [float(x) for x in v]


def to_margin(odds, target):
    from scipy.optimize import brentq
    p = devig(odds)
    try:
        k = brentq(lambda k: sum(x ** (1 / k) for x in p) - (1 + target), 1.0001, 5.0)
    except ValueError:
        return None
    return [1 / (x ** (1 / k)) for x in p]


def run_league(code, df, test_from):
    rows = []
    df = df.sort_values("Date").reset_index(drop=True)
    lam_h, lam_a, mask = closing_implied(df)
    test = df[df["Date"] >= test_from]
    for _, chunk in test.groupby(test["Date"].dt.to_period("W")):
        start = chunk["Date"].min()
        tr = (df["Date"] < start) & (df["Date"] >= start - pd.Timedelta(days=WINDOW_DAYS))
        train = df[tr]
        if len(train) < 150:
            continue
        days = (start - train["Date"]).dt.days.to_numpy()
        g = fit(list(train["HomeTeam"]), list(train["AwayTeam"]), train["FTHG"].to_numpy(), train["FTAG"].to_numpy(), days,
                train["HTHG"].fillna(0).to_numpy(), train["HTAG"].fillna(0).to_numpy())
        mm = tr.to_numpy() & mask
        mk = None
        if mm.sum() >= 150:
            sub = df[mm]
            mk = fit_ratings(list(sub["HomeTeam"]), list(sub["AwayTeam"]), lam_h[mm], lam_a[mm],
                             (start - sub["Date"]).dt.days.to_numpy(), base=g)
        for _, m in chunk.iterrows():
            b12 = odds_of(m, ["B365H", "B365D", "B365A"])
            bou = odds_of(m, ["B365>2.5", "B365<2.5"])
            c12 = odds_of(m, ["PSCH", "PSCD", "PSCA"]) or odds_of(m, ["AvgCH", "AvgCD", "AvgCA"])
            cou = odds_of(m, ["PC>2.5", "PC<2.5"]) or odds_of(m, ["AvgC>2.5", "AvgC<2.5"])
            if not b12:
                continue
            preds = {}
            for kp in KAPPAS:
                lam = combine(g, mk, m["HomeTeam"], m["AwayTeam"], kp)
                if lam is None:
                    break
                sm = score_matrix(lam[0], lam[1], g.rho)
                preds[str(kp)] = {"MS": [sm[H > A].sum(), sm[H == A].sum(), sm[H < A].sum()],
                                  "AU2.5": [sm[(H + A) > 2.5].sum(), sm[(H + A) < 2.5].sum()]}
            if len(preds) != len(KAPPAS):
                continue
            # keskin görüş: Pinnacle; yoksa aynı anda toplanmış tüm sitelerin ortalaması
            s12 = odds_of(m, ["PSH", "PSD", "PSA"]) or odds_of(m, ["AvgH", "AvgD", "AvgA"])
            sou = odds_of(m, ["P>2.5", "P<2.5"]) or odds_of(m, ["Avg>2.5", "Avg<2.5"])
            rows.append({
                "sharp": {"MS": s12, "AU2.5": sou},
                "lg": code, "date": m["Date"].strftime("%Y-%m-%d"), "home": m["HomeTeam"], "away": m["AwayTeam"],
                "y": {"MS": 0 if m["FTHG"] > m["FTAG"] else 1 if m["FTHG"] == m["FTAG"] else 2,
                      "AU2.5": 0 if m["FTHG"] + m["FTAG"] > 2.5 else 1},
                "pred": preds, "bet": {"MS": b12, "AU2.5": bou}, "close": {"MS": c12, "AU2.5": cou},
            })
    return rows


def ll(p):
    return -math.log(max(p, 1e-9))


def score_set(rows, mkt, kp, w):
    return float(np.mean([ll(blend(r["pred"][kp][mkt], devig(r["bet"][mkt]), w)[r["y"][mkt]]) for r in rows]))


def simulate(rows, mkt, kp, w, th, iddaa):
    n = won = 0
    profit = clv = 0.0
    picks = []
    for r in rows:
        bet = r["bet"][mkt]
        odds = to_margin(bet, IDDAA_MARGIN[mkt]) if iddaa else bet
        if odds is None:
            continue
        p = blend(r["pred"][kp][mkt], devig(bet), w)
        close = devig(r["close"][mkt]) if r["close"][mkt] else None
        for k, (pk, o) in enumerate(zip(p, odds)):
            if pk < 0.25 or pk * o - 1 < th:
                continue
            n += 1
            hit = k == r["y"][mkt]
            won += hit
            profit += (o - 1) if hit else -1
            if close:
                clv += o * close[k] - 1
            picks.append({"d": r["date"], "lg": r["lg"], "h": r["home"], "a": r["away"], "m": mkt, "k": k,
                          "o": round(o, 2), "p": round(pk, 3), "win": bool(hit)})
    return {"bets": n, "hit": won / n if n else None, "roi": profit / n if n else None,
            "clv": clv / n if n else None}, picks


def simulate_sharp(rows, mkt, th, iddaa):
    """Keskin piyasa stratejisi: aynı anda toplanmış Pinnacle oranının marjı ayıklanmış hali
    gerçek olasılık sayılır; bahis sitesinin oranı bunun üstündeyse oynanır."""
    n = won = 0
    profit = clv = 0.0
    for r in rows:
        sh, bet = r["sharp"][mkt], r["bet"][mkt]
        if not sh or not bet:
            continue
        odds = to_margin(bet, IDDAA_MARGIN[mkt]) if iddaa else bet
        if odds is None:
            continue
        p = devig(sh)
        close = devig(r["close"][mkt]) if r["close"][mkt] else None
        for k, (pk, o) in enumerate(zip(p, odds)):
            if pk < 0.2 or pk * o - 1 < th:
                continue
            n += 1
            hit = k == r["y"][mkt]
            won += hit
            profit += (o - 1) if hit else -1
            if close:
                clv += o * close[k] - 1
    return {"bets": n, "hit": won / n if n else None, "roi": profit / n if n else None, "clv": clv / n if n else None}


def evaluate(rows):
    rows = sorted(rows, key=lambda r: r["date"])
    cut = int(len(rows) * TUNE_FRAC)
    tune, test = rows[:cut], rows[cut:]
    out = {"n": len(rows), "tune_until": tune[-1]["date"] if tune else None, "test_from": test[0]["date"] if test else None}
    all_picks = []
    for mkt in ("MS", "AU2.5"):
        tr = [r for r in tune if r["bet"][mkt]]
        te = [r for r in test if r["bet"][mkt]]
        if len(tr) < 200 or len(te) < 100:
            continue
        grid = {(kp, w): score_set(tr, mkt, str(kp), w) for kp in KAPPAS for w in WEIGHTS}
        kp, w = min(grid, key=grid.get)
        kp_s = str(kp)
        # değer eşiği: ayar döneminde iddaa-benzeri oranlarla en iyi getiri (en az 30 bahis)
        th_res = {th: simulate(tr, mkt, kp_s, w, th, True)[0] for th in EV_THRESHOLDS}
        ok = {th: v for th, v in th_res.items() if v["bets"] >= 30 and v["roi"] is not None}
        th = max(ok, key=lambda t: ok[t]["roi"]) if ok and w > 0 else None
        sec = {
            "n_tune": len(tr), "n_test": len(te), "kappa": kp, "w": w, "threshold": th,
            "logloss_test": {
                "piyasa": score_set(te, mkt, kp_s, 0.0),
                "model": score_set(te, mkt, kp_s, 1.0),
                "gol_modeli": score_set(te, mkt, "0.0", 1.0),
                "harman": score_set(te, mkt, kp_s, w),
            },
            "test_sim": {},
        }
        for t in EV_THRESHOLDS:
            r_i, picks = simulate(te, mkt, kp_s, max(w, 0.0), t, True)
            r_b, _ = simulate(te, mkt, kp_s, max(w, 0.0), t, False)
            sec["test_sim"][str(t)] = {"iddaa": r_i, "b365": r_b}
            if th is not None and t == th:
                all_picks += picks
        sec["model_beats_market"] = sec["logloss_test"]["model"] < sec["logloss_test"]["piyasa"]
        sec["logloss_by_kappa"] = {str(k): score_set(te, mkt, str(k), 1.0) for k in KAPPAS}
        tes = [r for r in te if r["sharp"][mkt]]
        if tes:
            sec["logloss_test"]["keskin_piyasa"] = float(np.mean([ll(devig(r["sharp"][mkt])[r["y"][mkt]]) for r in tes]))
        sec["sharp_sim"] = {str(t): {"iddaa": simulate_sharp(te, mkt, t, True), "b365": simulate_sharp(te, mkt, t, False)}
                            for t in [0.0, 0.01, 0.02, 0.04, 0.06]}
        out[mkt] = sec
    return out, all_picks


def main():
    rows, per = [], {}
    for f in sorted(HIST.glob("*.csv")):
        df = pd.read_csv(f, parse_dates=["Date"])
        if len(df) < 600:
            continue
        test_from = df["Date"].max() - pd.Timedelta(days=540)
        r = run_league(f.stem, df, test_from)
        rows += r
        print(f"{f.stem:4s} {len(r):5d} maç", flush=True)
    overall, picks = evaluate(rows)
    for code in sorted({r["lg"] for r in rows}):
        per[code], _ = evaluate([r for r in rows if r["lg"] == code])
    Path("data").mkdir(exist_ok=True)
    Path("data/backtest.json").write_text(json.dumps({
        "overall": overall, "leagues": per, "iddaa_margin": IDDAA_MARGIN,
        "recent_picks": sorted(picks, key=lambda p: p["d"])[-300:],
    }, ensure_ascii=False))
    for mkt in ("MS", "AU2.5"):
        s = overall.get(mkt)
        if not s:
            continue
        print(f"\n== {mkt}: κ={s['kappa']} w={s['w']} eşik={s['threshold']} | test {s['n_test']} maç")
        print("  log loss:", {k: round(v, 4) for k, v in s["logloss_test"].items()})
        print("  κ'ya göre model log loss:", {k: round(v, 4) for k, v in s["logloss_by_kappa"].items()})
        for t, v in s["sharp_sim"].items():
            for kind in ("b365", "iddaa"):
                i = v[kind]
                print(f"  KESKİN {kind} değer≥{t}: {i['bets']} bahis, isabet {i['hit'] and round(i['hit'], 3)}, ROI {i['roi'] and round(i['roi'], 4)}, CLV {i['clv'] and round(i['clv'], 4)}")
        for t, v in s["test_sim"].items():
            i = v["iddaa"]
            print(f"  değer≥{t}: {i['bets']} bahis, isabet {i['hit'] and round(i['hit'], 3)}, ROI(iddaa) {i['roi'] and round(i['roi'], 4)}, CLV {i['clv'] and round(i['clv'], 4)}")


if __name__ == "__main__":
    main()
