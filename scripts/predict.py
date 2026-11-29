"""Güncel iddaa bülteni + geçmiş veri → site/data/predictions.json

Girdi  data/odds.json (bilyoner adaptörünün ürettiği ortak biçim):
  {"fetched_at": "...", "events": [{"id", "kickoff", "league", "home", "away", "mbs",
                                    "odds": {"MS|1": 1.85, "AU2.5|U": 1.70, ...}}]}
Çıktı site/data/predictions.json: arayüzün okuduğu tek dosya.
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from engine.markets import derive  # noqa: E402
from engine.model import fit  # noqa: E402
from engine.names import league_code, match_team  # noqa: E402
from engine.odds import blend, devig, kelly, margin  # noqa: E402
from engine.ratings import closing_implied, combine, fit_ratings  # noqa: E402

HIST = Path("data/history")
OUT = Path("site/data/predictions.json")
LEAGUE_NAMES = {
    "T1": "Süper Lig", "E0": "Premier Lig", "E1": "Championship", "E2": "League One", "SP1": "La Liga",
    "SP2": "La Liga 2", "D1": "Bundesliga", "D2": "2. Bundesliga", "I1": "Serie A", "I2": "Serie B",
    "F1": "Ligue 1", "F2": "Ligue 2", "N1": "Eredivisie", "B1": "Belçika Pro Lig", "P1": "Portekiz Liga",
    "SC0": "İskoçya Premiership", "G1": "Yunanistan Süper Lig",
}
# Pazar ailesine göre model ağırlığı (backtest yoksa varsayılan)
DEFAULT_W = {"MS": 0.0, "AU": 0.0, "default": 0.0}  # test sonucu gelene kadar yalnızca piyasa
MIN_EV = 0.0
MIN_P = 0.25
MIN_REL = 0.6
EXPECTED_SELS = {"MS": {"1", "X", "2"}, "IY": {"1", "X", "2"}, "2Y": {"1", "X", "2"}, "KG": {"VAR", "YOK"},
                 "IYKG": {"VAR", "YOK"}, "TC": {"TEK", "CIFT"}, "TG": {"0-1", "2-3", "4-5", "6+"}, "AU": {"A", "U"}}
MAX_DISAGREE = 0.12  # model ile piyasa MS olasılıkları arasında izin verilen en büyük ortalama fark


def family(mk: str) -> str:
    if mk in ("MS", "CS", "HND-1", "HND+1", "HND-2", "HND+2", "IY", "IYMS", "2Y", "MSKG", "MSAU2.5"):
        return "MS"
    if mk.startswith(("AU", "TG", "KG", "EVAU", "DEPAU", "IYAU", "TC", "IYKG")):
        return "AU"
    return "default"


def load_weights() -> tuple[dict, float, dict, float]:
    """Geriye dönük testin seçtiği ağırlıklar. Model piyasayı geçemediyse ağırlık 0 kalır."""
    w = dict(DEFAULT_W)
    kappa = 1.0
    summary = {}
    f = Path("data/backtest.json")
    if f.exists():
        bt = json.loads(f.read_text())
        o = bt.get("overall", {})
        if "MS" in o:
            w["MS"] = float(o["MS"].get("w", 0.0))
        if "AU2.5" in o:
            w["AU"] = float(o["AU2.5"].get("w", 0.0))
            kappa = float(o["AU2.5"].get("kappa", 1.0))
        w["default"] = min(w["MS"], w["AU"])
        summary = {"n": o.get("n"), "test_from": o.get("test_from")}
        for k in ("MS", "AU2.5"):
            if k in o:
                v = o[k]
                summary[k] = {"n_test": v.get("n_test"), "w": v.get("w"), "kappa": v.get("kappa"),
                              "logloss": v.get("logloss_test"), "beats": v.get("model_beats_market"),
                              "sharp": {t: x.get("iddaa") for t, x in (v.get("sharp_sim") or {}).items()}}
    return w, MIN_EV, summary, kappa


def fit_leagues(codes: set[str], now: pd.Timestamp) -> dict:
    models = {}
    for code in codes:
        f = HIST / f"{code}.csv"
        if not f.exists():
            continue
        df = pd.read_csv(f, parse_dates=["Date"])
        df = df[df["Date"] >= now - pd.Timedelta(days=3 * 365)]
        if len(df) < 150:
            continue
        days = (now - df["Date"]).dt.days.clip(lower=0).to_numpy()
        p = fit(list(df["HomeTeam"]), list(df["AwayTeam"]), df["FTHG"].to_numpy(), df["FTAG"].to_numpy(), days,
                df["HTHG"].fillna(0).to_numpy(), df["HTAG"].fillna(0).to_numpy())
        df = df.reset_index(drop=True)
        lh, la, mask = closing_implied(df)
        mk = None
        if mask.sum() >= 150:
            sub = df[mask]
            mk = fit_ratings(list(sub["HomeTeam"]), list(sub["AwayTeam"]), lh[mask], la[mask],
                             (now - sub["Date"]).dt.days.clip(lower=0).to_numpy(), base=p)
        recent = df[df["Date"] >= now - pd.Timedelta(days=400)]
        models[code] = {"params": p, "market": mk, "teams": sorted(set(recent["HomeTeam"]) | set(recent["AwayTeam"]))}
    return models


def form(df_cache: dict, code: str, team: str, n: int = 5) -> list[str]:
    df = df_cache.get(code)
    if df is None:
        return []
    m = df[(df["HomeTeam"] == team) | (df["AwayTeam"] == team)].tail(n)
    out = []
    for _, r in m.iterrows():
        gf, ga = (r["FTHG"], r["FTAG"]) if r["HomeTeam"] == team else (r["FTAG"], r["FTHG"])
        out.append("G" if gf > ga else "B" if gf == ga else "M")
    return out


def main() -> None:
    src = json.loads(Path("data/odds.json").read_text())
    now = pd.Timestamp(datetime.now(timezone.utc)).tz_localize(None)
    weights, min_ev, bt_summary, kappa = load_weights()
    events = src["events"]
    for e in events:
        e["_code"] = league_code(e.get("league", ""))
    models = fit_leagues({e["_code"] for e in events if e["_code"]}, now)
    hist_cache = {c: pd.read_csv(HIST / f"{c}.csv", parse_dates=["Date"]) for c in models}

    out_events, picks = [], []
    for e in events:
        code = e["_code"]
        mdl = models.get(code)
        probs_model = None
        mapping = None
        rel = 0.0
        if mdl:
            h, hs = match_team(e["home"], mdl["teams"])
            a, as_ = match_team(e["away"], mdl["teams"])
            if h and a and h != a and min(hs, as_) >= 0.8:
                p = mdl["params"]
                lh, la = combine(p, mdl["market"], h, a, kappa)
                probs_model = derive(lh, la, p.rho, p.ht_share)
                rel = p.reliability(h, a)
                mapping = {"home": h, "away": a, "score": round(min(hs, as_), 2), "xg": [round(lh, 2), round(la, 2)]}

        # pazarları grupla
        groups: dict[str, dict[str, float]] = {}
        for k, o in e["odds"].items():
            mk, sel = k.split("|", 1)
            if o and o > 1.0:
                groups.setdefault(mk, {})[sel] = float(o)

        # eşleştirme sağlaması: MS'te model ile piyasa çok farklıysa model devre dışı
        status = "model" if probs_model else "piyasa"
        if probs_model and "MS" in groups and len(groups["MS"]) == 3:
            sels = ["1", "X", "2"]
            mp = devig([groups["MS"][s] for s in sels])
            diff = np.mean([abs(mp[i] - probs_model[f"MS|{s}"]) for i, s in enumerate(sels)])
            if diff > MAX_DISAGREE:
                status, probs_model = "uyumsuz", None
        if rel < MIN_REL and probs_model:
            status = "az-veri"

        markets = []
        # MS'in marjı ayıklanmış olasılıkları: ÇŞ gibi türev pazarlar buradan hesaplanır
        ms_fair = None
        if "MS" in groups and all(k in groups["MS"] for k in ("1", "X", "2")):
            d = devig([groups["MS"][k] for k in ("1", "X", "2")])
            ms_fair = dict(zip(("1", "X", "2"), d))
        for mk, sel_odds in groups.items():
            need = EXPECTED_SELS.get(mk) or (EXPECTED_SELS["AU"] if mk.startswith(("AU", "IYAU", "EVAU", "DEPAU")) else None)
            if mk != "CS" and need and set(sel_odds) != need:
                continue  # bültende eksik listelenen pazar: olasılık hesaplanamaz
            sels = list(sel_odds)
            odds = [sel_odds[s] for s in sels]
            p_mod = [probs_model.get(f"{mk}|{s}") for s in sels] if probs_model else [None] * len(sels)
            # pazarın olasılık toplamı: ÇŞ'de 2; bültende eksik listelenen pazarlarda (ör. skor)
            # listelenen seçeneklerin modeldeki toplamı kadar
            total = 2.0 if mk == "CS" else 1.0
            if mk == "SKOR" and "DIGER" not in sel_odds:
                total = sum(x for x in p_mod if x is not None) if all(x is not None for x in p_mod) else min(1.0, sum(1 / o for o in odds) / 1.25)
            if mk == "CS":
                if not ms_fair:
                    continue
                p_mkt = [sum(ms_fair[c] for c in s_) for s_ in sels]  # 1X = 1 + X
            else:
                p_mkt = devig(odds, total) if len(odds) >= 2 else [1 / odds[0]]
            if any(math.isnan(x) for x in p_mkt):
                continue
            have_model = all(x is not None for x in p_mod) and len(sels) >= 2
            w = weights.get(family(mk), weights["default"]) if have_model and status == "model" else 0.0
            if have_model and total != 1.0:
                # toplamı 1 olmayan pazarlarda log-havuz normalizasyonu bozulur: doğrusal harman
                p_fin = [w * pm + (1 - w) * pk for pm, pk in zip(p_mod, p_mkt)]
            else:
                p_fin = blend(p_mod, p_mkt, w) if have_model else p_mkt
            rows = []
            for s, o, pk, pm, pf in zip(sels, odds, p_mkt, p_mod, p_fin):
                ev = pf * o - 1
                rows.append({"s": s, "o": o, "pm": round(pk, 4), "pd": None if pm is None else round(pm, 4),
                             "p": round(pf, 4), "ev": round(ev, 4)})
                if have_model and status == "model" and w > 0 and ev > min_ev and pf >= MIN_P:
                    picks.append({"id": e["id"], "m": mk, "s": s, "o": o, "p": round(pf, 4), "ev": round(ev, 4),
                                  "k": round(kelly(pf, o), 4)})
            markets.append({"m": mk, "margin": round(margin(odds, 2.0 if mk == "CS" else 1.0), 4) if mk != "SKOR" or "DIGER" in sel_odds else None,
                            "w": w, "sel": rows})

        out_events.append({
            "id": e["id"], "kickoff": e["kickoff"], "league": e.get("league"), "lg": code,
            "lgName": LEAGUE_NAMES.get(code, e.get("league")), "home": e["home"], "away": e["away"],
            "mbs": e.get("mbs"), "status": status, "rel": round(rel, 2), "map": mapping,
            "form": {"home": form(hist_cache, code, mapping["home"]) if mapping else [],
                     "away": form(hist_cache, code, mapping["away"]) if mapping else []},
            "markets": markets,
        })

    picks.sort(key=lambda x: -x["ev"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "odds_fetched_at": src.get("fetched_at"), "source": src.get("source", "bilyoner"),
        "demo": bool(src.get("demo")),
        "settings": {"weights": weights, "kappa": kappa, "min_ev": min_ev, "min_p": MIN_P},
        "backtest": bt_summary, "events": out_events, "picks": picks,
    }, ensure_ascii=False, separators=(",", ":")))
    print(f"{len(out_events)} maç, {sum(1 for e in out_events if e['status'] == 'model')} modelli, {len(picks)} öneri")


if __name__ == "__main__":
    main()
