"""The project's metric tables (proposition M1-M3): CO2 paths, powertrain shares, gaps to targets and scenarios."""
import numpy as np
import pandas as pd

from src import data_processing as dp

Q = [5, 25, 50, 75, 95]


def co2_paths(drv, sims, years, start_year):
    """M1. Average CO2 of new cars per year: observed from start_year, then percentiles per scenario."""
    obs = drv.loc[start_year:, ["co2_avg"]].rename(columns={"co2_avg": "observed"}).reset_index()
    rows = [obs.assign(scenario="observed")]
    for key, sim in sims.items():
        q = np.percentile(sim["co2"], Q, axis=0)
        rows.append(pd.DataFrame({"year": years, "scenario": key, **{f"p{v}": q[i] for i, v in enumerate(Q)}}))
    return pd.concat(rows, ignore_index=True)[["year", "scenario", "observed"] + [f"p{v}" for v in Q]]


def powertrain_shares(pt, sims, years, start_year):
    """M2. Sales share per powertrain: observed (BEV, PHEV, HEV, ICE, and COMB = HEV + ICE), then projected.

    Projections have three groups: BEV = s(1-f), PHEV = s*f, COMB = 1-s. `p50` is computed at the median EV
    share so the three add up to 1; p5/p95 come from the draws.
    """
    obs = pt[pt.year >= start_year].pivot(index="year", columns="powertrain", values="share").fillna(0)
    obs["COMB"] = obs.HEV + obs.ICE
    rows = [obs.reset_index().melt(id_vars="year", var_name="powertrain", value_name="p50").assign(scenario="observed")]
    for key, sim in sims.items():
        s, f = sim["ev_share"], sim["phev_part"]
        draws = {"BEV": s * (1 - f), "PHEV": s * f, "COMB": 1 - s}
        s_med = np.median(s, axis=0)
        at_median = {"BEV": s_med * (1 - f[0]), "PHEV": s_med * f[0], "COMB": 1 - s_med}
        for p, d in draws.items():
            rows.append(pd.DataFrame({"year": years, "scenario": key, "powertrain": p, "p50": at_median[p],
                                      "p5": np.percentile(d, 5, axis=0), "p95": np.percentile(d, 95, axis=0)}))
    out = pd.concat(rows, ignore_index=True)
    return out[["year", "scenario", "powertrain", "p50", "p5", "p95"]]


def gaps(sims, years, targets, reference, to_years):
    """M3. Gaps in each horizon year (positive = above the benchmark, i.e. more CO2).

    Every scenario vs the EU target in force and the proposal; the reference scenario (current trend) vs
    every other scenario, paired draw by draw. p_meet = share of draws at or below a target.
    """
    rows = []
    for y in to_years:
        i = list(years).index(y)
        for key, sim in sims.items():
            c = sim["co2"][:, i]
            for status, kind in [("in force", "EU target in force"), ("proposal", "EU target proposal")]:
                t = dp.target_value(targets, y, status)
                if np.isnan(t):
                    continue
                rows.append(_gap_row(y, key, kind, f"{t:g} g/km", c - t, c, p_meet=np.mean(c <= t)))
            if key != reference and reference in sims:
                ref = sims[reference]["co2"][:, i]
                rows.append(_gap_row(y, reference, "scenario", key, ref - c, ref))
    order = {"EU target in force": 0, "EU target proposal": 1, "scenario": 2}
    out = pd.DataFrame(rows)
    out["_order"] = out.benchmark_type.map(order)
    return out.sort_values(["year", "_order"], kind="stable").drop(columns="_order").reset_index(drop=True)


def _gap_row(year, scenario, kind, benchmark, gap, co2, p_meet=np.nan):
    p5, p50, p95 = np.percentile(gap, [5, 50, 95])
    return {"year": year, "scenario": scenario, "benchmark_type": kind, "benchmark": benchmark,
            "co2_median": np.median(co2), "gap_median": p50, "gap_p5": p5, "gap_p95": p95, "p_meet": p_meet}
