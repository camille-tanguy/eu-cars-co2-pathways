"""How much of a CO2 change comes from electrification vs cleaner combustion cars.

Exact Shapley decomposition of the mix identity CO2 = s*f*c_phev + (1-s)*c_comb over its four factors.
Each factor's contribution is its average marginal effect over all 4! orders of switching the factors
from their start to their end value, so the contributions add up exactly to the total change and do not
depend on any order. Contributions are computed per Monte Carlo draw; their means also add up exactly.
"""
from itertools import combinations
from math import factorial

import numpy as np
import pandas as pd

from src import data_processing as dp
from src.model import mix_co2

FACTORS = ["ev_share", "phev_part", "co2_comb", "co2_phev"]
LABELS = {
    "ev_share": "More EVs sold (EV share)",
    "phev_part": "BEVs replacing PHEVs (EV mix)",
    "co2_comb": "Cleaner combustion cars",
    "co2_phev": "Cleaner PHEVs",
}
LEVER = {"ev_share": "electrification", "phev_part": "electrification",
         "co2_comb": "combustion efficiency", "co2_phev": "PHEV efficiency"}


def _mix(x):
    return mix_co2(x["ev_share"], x["phev_part"], x["co2_phev"], x["co2_comb"])


def shapley(start, end, fn=_mix, factors=FACTORS):
    """Contribution of each factor to fn(end) - fn(start). start/end: {factor: array or scalar}.

    fn takes a dict of factor values; by default it is the mix identity over FACTORS.
    """
    k = len(factors)

    def value(switched):
        return fn({f: end[f] if f in switched else start[f] for f in factors})

    out = {}
    for f in factors:
        others = [g for g in factors if g != f]
        phi = 0
        for r in range(k):
            w = factorial(r) * factorial(k - r - 1) / factorial(k)
            for s in combinations(others, r):
                phi = phi + w * (value(set(s) | {f}) - value(set(s)))
        out[f] = np.asarray(phi, dtype=float)
    return out


def _rows(contrib, total, meta):
    """One row per factor: mean, 5/50/95th percentile across draws, share of the total change (of means)."""
    rows = []
    for f, c in contrib.items():
        c = np.atleast_1d(c)
        rows.append({**meta, "factor": f, "label": LABELS[f], "lever": LEVER[f],
                     "mean": c.mean(), "p5": np.percentile(c, 5), "p50": np.percentile(c, 50),
                     "p95": np.percentile(c, 95), "share_of_change": c.mean() / np.mean(total),
                     "total_change": np.mean(total)})
    return rows


def history(drv, start_year, end_year):
    """Observed change between two years, plus each year-on-year step (chained steps add up to the total)."""
    rows = []
    steps = [(start_year, end_year)] + [(y, y + 1) for y in range(start_year, end_year)]
    for a, b in steps:
        s, e = drv.loc[a, FACTORS].to_dict(), drv.loc[b, FACTORS].to_dict()
        total = drv.co2_mix.loc[b] - drv.co2_mix.loc[a]
        rows += _rows(shapley(s, e), total, {"comparison": "observed", "scenario": "observed",
                                             "from_year": a, "to_year": b})
    return rows


def projection(sims, years, to_years):
    """Projected change from the base year to each year in `to_years`, per scenario, per draw."""
    rows = []
    for key, sim in sims.items():
        for y in to_years:
            i = list(years).index(y)
            s = {f: sim[f][:, 0] for f in FACTORS}
            e = {f: sim[f][:, i] for f in FACTORS}
            total = sim["co2"][:, i] - sim["co2"][:, 0]
            rows += _rows(shapley(s, e), total, {"comparison": "projected", "scenario": key,
                                                 "from_year": int(years[0]), "to_year": y})
    return rows


def between_scenarios(sims, years, reference, to_years):
    """Gap between the reference scenario (current trend) and each other scenario, per draw.

    Scenarios share the same combustion-car draws, so this gap is electrification by construction:
    it tells how the gap splits between EV share and EV mix, not EVs vs combustion.
    """
    rows = []
    for key, sim in sims.items():
        if key == reference:
            continue
        for y in to_years:
            i = list(years).index(y)
            s = {f: sims[reference][f][:, i] for f in FACTORS}
            e = {f: sim[f][:, i] for f in FACTORS}
            total = sim["co2"][:, i] - sims[reference]["co2"][:, i]
            rows += _rows(shapley(s, e), total, {"comparison": f"{reference} -> {key}", "scenario": key,
                                                 "from_year": y, "to_year": y})
    return rows


def required_levers(sims, years, targets, base_year, comb_trend_slope, to_years):
    """What it would take to meet each target, given the rest of a scenario.

    required_ev_share: EV share that meets the target with the scenario's combustion CO2 and EV mix.
    required_co2_comb: combustion-car CO2 that meets the target with the scenario's EV share and mix.
    Both are solved from the mix identity per draw; a value outside its possible range (share above 100%,
    CO2 below 0) means that lever alone cannot reach the target.
    """
    rows = []
    for key, sim in sims.items():
        for y in to_years:
            i = list(years).index(y)
            s, f, cp, cc = (sim[v][:, i] for v in ["ev_share", "phev_part", "co2_phev", "co2_comb"])
            for status in ["in force", "proposal"]:
                t = dp.target_value(targets, y, status)
                if np.isnan(t):
                    continue
                req_s = (cc - t) / (cc - f * cp)
                req_cc = (t - s * f * cp) / (1 - s)
                ok_s, ok_cc = (req_s >= 0) & (req_s <= 1), req_cc >= 0
                c0 = sim["co2_comb"][:, 0]
                rows.append({
                    "scenario": key, "year": y, "target": status, "target_gkm": t,
                    "co2_median": np.median(sim["co2"][:, i]),
                    "ev_share_median": np.median(s),
                    "required_ev_share_median": np.median(req_s) if ok_s.mean() >= 0.5 else np.nan,
                    "p_ev_share_reachable": ok_s.mean(),
                    "co2_comb_median": np.median(cc),
                    "required_co2_comb_median": np.median(req_cc) if ok_cc.mean() >= 0.5 else np.nan,
                    "p_co2_comb_reachable": ok_cc.mean(),
                    # pace of combustion-car improvement this would need, vs the observed trend
                    "required_comb_cut_per_year": np.median((c0 - req_cc) / (y - base_year))
                    if ok_cc.mean() >= 0.5 else np.nan,
                    "trend_comb_cut_per_year": comb_trend_slope,
                })
    return pd.DataFrame(rows)


def combustion_drivers(profile, start_year, end_year):
    """Why combustion-car CO2 changed between two years, split two ways (each split is an exact Shapley split).

    weight:  CO2 = mass x CO2 per kg -> heavier cars vs more efficient per kg.
    hybrids: CO2 = h * c_hev + (1 - h) * c_ice -> more regular hybrids vs cleaner ICE vs cleaner hybrids.
    """
    a, b = profile.loc[start_year], profile.loc[end_year]
    rows = []
    splits = {
        "weight": ({"mass_kg": "Heavier or lighter cars (mass)", "co2_per_kg": "CO2 per kg (efficiency)"},
                   lambda x: x["mass_kg"] * x["co2_per_kg"],
                   lambda r: {"mass_kg": r.mass_kg, "co2_per_kg": r.co2_per_100kg / 100}),
        "hybrids": ({"hev_share": "More regular hybrids (share)", "co2_ice": "Cleaner petrol/diesel cars",
                     "co2_hev": "Cleaner regular hybrids"},
                    lambda x: x["hev_share"] * x["co2_hev"] + (1 - x["hev_share"]) * x["co2_ice"],
                    lambda r: {"hev_share": r.hev_share, "co2_ice": r.co2_ice, "co2_hev": r.co2_hev}),
    }
    for split, (labels, fn, values) in splits.items():
        s, e = values(a), values(b)
        c = shapley(s, e, fn=fn, factors=list(labels))
        total = fn(e) - fn(s)
        for f, label in labels.items():
            rows.append({"split": split, "from_year": start_year, "to_year": end_year, "factor": f, "label": label,
                         "start": s[f], "end": e[f], "contribution": float(c[f]),
                         "share_of_change": float(c[f]) / total, "total_change": total,
                         "observed_change": b.co2 - a.co2})
    return pd.DataFrame(rows)
