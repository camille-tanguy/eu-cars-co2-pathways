"""Indicative transition-risk exposure: excess-emission premiums at market level.

Regulation (EU) 2019/631 (Art. 8) charges a manufacturer EUR 95 per g/km above its target, per new car
registered. Here the whole EU-27 market is treated as one pool: exposure = max(average - target, 0) x premium
x registrations. This is what the market would pay if all carmakers pooled perfectly. It is an indicator,
not a forecast of fines: without pooling, carmakers below target cannot offset those above (higher), while
mass-based targets, ZLEV credits (to 2029), eco-innovations and derogations lower it.
"""
import numpy as np
import pandas as pd

from src import data_processing as dp


def compliance_periods(years, averaging):
    """Compliance periods: the averaging window as one period, then one per year."""
    first, last = averaging
    periods = [list(range(first, last + 1))]
    periods += [[y] for y in years if y > last]
    return periods


def exposure(sims, years, targets, regs_per_year, premium, averaging):
    """EUR exposure per scenario x compliance period (targets in force), plus the end year under the proposal.

    regs_per_year: registrations assumed each year (the base-year market). Each period's average CO2 is the
    registration-weighted mean over its years; with a constant market that is the simple mean.
    """
    years = list(years)
    rows = []
    for key, sim in sims.items():
        total = np.zeros(sim["co2"].shape[0])
        for period in compliance_periods(years, averaging):
            idx = [years.index(y) for y in period]
            avg = sim["co2"][:, idx].mean(axis=1)
            t = dp.target_value(targets, period[0])
            eur = np.maximum(avg - t, 0) * premium * regs_per_year * len(period)
            total += eur
            rows.append(_row(key, period, "in force", t, avg, eur))
        rows.append(_row(key, [years[0], years[-1]], "in force", np.nan, np.full_like(total, np.nan), total,
                         label=f"{years[0]}-{years[-1]} total"))
        # the end year again under the proposed relaxation
        end = years[-1]
        t = dp.target_value(targets, end, "proposal")
        if not np.isnan(t):
            c = sim["co2"][:, years.index(end)]
            rows.append(_row(key, [end], "proposal", t, c, np.maximum(c - t, 0) * premium * regs_per_year))
    return pd.DataFrame(rows)


def _row(scenario, period, status, target, avg, eur, label=None):
    return {"scenario": scenario,
            "period": label or (f"{period[0]}-{period[-1]}" if len(period) > 1 else str(period[0])),
            "target": status, "target_gkm": target, "co2_median": np.nanmedian(avg) if np.isfinite(avg).any() else np.nan,
            "eur_bn_median": np.median(eur) / 1e9, "eur_bn_p5": np.percentile(eur, 5) / 1e9,
            "eur_bn_p95": np.percentile(eur, 95) / 1e9, "p_any_exposure": np.mean(eur > 0)}
