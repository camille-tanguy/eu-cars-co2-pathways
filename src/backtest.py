"""Back-test: hide the last observed years, predict them, compare with what happened.

The driver model is the projection model with the information available at the cutoff: EV share and
combustion-car CO2 on linear trends with Student-t prediction intervals, PHEV part of EVs and PHEV CO2 kept
at their cutoff-year value. It is compared with a linear trend on the average CO2 itself.
"""
import numpy as np
import pandas as pd

from src import model

LEVEL = 0.90


def _trend(series, horizon):
    train = pd.DataFrame({"year": series.index, "value": series.values})
    return model.fit_predict(train, horizon, "linear", LEVEL)


def _row(variant, mdl, quantity, year, actual, draws=None, f=None):
    """Prediction summary: from draws (driver model) or from a fit_predict row (direct trend)."""
    if draws is not None:
        pred, lo, hi = np.median(draws), *np.percentile(draws, [5, 95])
    else:
        pred, lo, hi = f["mean"], f["lo"], f["hi"]
    return {"variant": variant, "model": mdl, "quantity": quantity, "year": year, "actual": actual,
            "predicted": pred, "lo90": lo, "hi90": hi, "error": pred - actual,
            "inside_90": lo <= actual <= hi, "band_width": hi - lo}


def run(drv, observed, train_start, cutoff, last, rng, n, variant):
    """Fit on train_start..cutoff, predict cutoff+1..last. Returns one row per model x quantity x year."""
    h = last - cutoff
    ev_f = _trend(drv.ev_share.loc[train_start:cutoff], h)
    cc_f = _trend(drv.co2_comb.loc[train_start:cutoff], h)
    co2_obs = observed.set_index("year").co2
    avg_f = _trend(co2_obs.loc[train_start:cutoff], h)
    f0, cp0 = drv.phev_part.loc[cutoff], drv.co2_phev.loc[cutoff]

    rows = []
    for i, y in enumerate(range(cutoff + 1, last + 1)):
        ev = np.clip(ev_f["mean"][i] + ev_f["se"][i] * rng.standard_t(ev_f["df"][i], n), 0, 1)
        cc = cc_f["mean"][i] + cc_f["se"][i] * rng.standard_t(cc_f["df"][i], n)
        co2 = model.mix_co2(ev, f0, cp0, cc)
        rows += [
            _row(variant, "driver model", "ev_share", y, drv.ev_share.loc[y], draws=ev),
            _row(variant, "driver model", "co2_comb", y, drv.co2_comb.loc[y], draws=cc),
            _row(variant, "driver model", "co2", y, co2_obs.loc[y], draws=co2),
            _row(variant, "trend on average CO2", "co2", y, co2_obs.loc[y], f=avg_f.iloc[i]),
        ]
    return [{**r, "train_start": train_start, "cutoff": cutoff} for r in rows]


def backtest(drv, observed, windows, cutoff, last, seed_stream, n):
    """Run one back-test per training start year in `windows`, all with the same cutoff."""
    rows = []
    for start in windows:
        rows += run(drv, observed, start, cutoff, last, seed_stream(f"backtest/{start}"), n,
                    f"train {start}-{cutoff}")
    return pd.DataFrame(rows)


def summary(bt):
    """Per variant x model x quantity: mean absolute error, coverage of the 90% band, mean band width."""
    g = bt.groupby(["variant", "model", "quantity"], sort=False)
    return pd.DataFrame({"mae": g.error.apply(lambda e: e.abs().mean()), "coverage_90": g.inside_90.mean(),
                         "mean_band_width": g.band_width.mean(), "n_years": g.size()}).reset_index()
