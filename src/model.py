"""The projection model.

Average CO2 of new cars is written as a powertrain mix (BEV at 0 g/km):

    CO2 = s * f * c_phev + (1 - s) * c_comb

s = EV share of sales (BEV + PHEV), f = PHEV part of EV sales, c_phev / c_comb = CO2 of PHEVs and of
combustion cars (incl. regular hybrids). We project the drivers, not the CO2 curve: a trend on total
CO2 fitted on 2010-2020 missed all five years 2021-2025 (Lab 5, Part B).
"""
import numpy as np
import pandas as pd
from scipy import stats


def mix_co2(ev_share, phev_part, co2_phev, co2_comb):
    return ev_share * phev_part * co2_phev + (1 - ev_share) * co2_comb


def logit(p):
    return np.log(p / (1 - p))


def expit(x):
    return 1 / (1 + np.exp(-x))


def fit_predict(train, horizon, model="linear", level=0.90):
    """OLS trend on `train` (columns year, value), Student-t prediction interval for the next `horizon` years.

    model="loglinear" fits log(value) and exponentiates. Returns year, mean, lo, hi, plus se (the standard
    error of a new observation) and df, so callers can draw from the same interval.
    """
    if model not in ("linear", "loglinear"):
        raise ValueError(f"Unknown model: {model}")
    if not 0 < level < 1:
        raise ValueError("Prediction level must be between zero and one")
    if not isinstance(horizon, (int, np.integer)) or horizon < 1:
        raise ValueError("Horizon must be a positive integer")
    if len(train) < 3 or train.year.duplicated().any():
        raise ValueError("OLS trend needs at least 3 observations with unique years")
    if not np.isfinite(train[["year", "value"]].to_numpy(dtype=float)).all():
        raise ValueError("OLS trend cannot contain missing or non-finite observations")
    y = train.value.to_numpy(float)
    if model == "loglinear":
        if (y <= 0).any():
            raise ValueError("loglinear needs all values > 0")
        y = np.log(y)
    yrs = train.year.to_numpy(float)
    t_mean = yrs.mean()   # centre the year
    X = np.column_stack([np.ones_like(yrs), yrs - t_mean])
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    n, k = X.shape
    s2 = np.sum((y - X @ beta) ** 2) / (n - k)
    XtX_inv = np.linalg.inv(X.T @ X)

    fut = np.arange(yrs.max() + 1, yrs.max() + 1 + horizon)
    X0 = np.column_stack([np.ones_like(fut), fut - t_mean])
    lev = np.einsum("ij,jk,ik->i", X0, XtX_inv, X0)   # x0' (X'X)^-1 x0
    se = np.sqrt(s2 * (1 + lev))
    half = stats.t.ppf(0.5 + level / 2, n - k) * se
    mean = X0 @ beta
    lo, hi = mean - half, mean + half
    if model == "loglinear":
        mean, lo, hi = np.exp(mean), np.exp(lo), np.exp(hi)
    return pd.DataFrame({"year": fut.astype(int), "mean": mean, "lo": lo, "hi": hi, "se": se, "df": n - k})


def trend_draws(series, year, rng, n):
    """n draws of `series` (indexed by year) in `year`: linear trend + Student-t prediction interval."""
    train = pd.DataFrame({"year": series.index, "value": series.values}).sort_values("year")
    f = fit_predict(train, year - int(train.year.max()), "linear").iloc[-1]
    return f["mean"] + f["se"] * rng.standard_t(f["df"], n), f


def phev_part_path(years, base_year, f_base, end_year, f_end=None):
    """PHEV part of EV sales: straight line from its base value to f_end in end_year (constant if f_end is None)."""
    years = np.asarray(years)
    if f_end is None:
        return np.full(years.shape, f_base, dtype=float)
    return f_base + (f_end - f_base) * (years - base_year) / (end_year - base_year)


def simulate(start, ev_target, comb_target, phev_part, years, base_year, target_year, co2_phev=None):
    """Year-by-year paths for every draw.

    start: base-year values {"ev_share", "co2_comb", "co2_phev"}.
    co2_phev: optional (len(years),) PHEV CO2 per year; by default it stays at its base-year value.
    ev_target, comb_target: draws (n,) of the EV share and combustion CO2 in target_year.
    phev_part: (len(years),) PHEV part of EV sales per year.
    The EV share follows an S-curve (straight line in logit) through the base value and each draw,
    continued past target_year; combustion CO2 a straight line through the base value and each draw.
    Returns a dict of (n, len(years)) arrays: ev_share, phev_part, co2_comb, co2_phev, co2.
    """
    k = (np.asarray(years) - base_year) / (target_year - base_year)
    ev_target = np.clip(ev_target, 1e-3, 1 - 1e-3)
    s0 = logit(start["ev_share"])
    ev = expit(s0 + np.outer(logit(ev_target) - s0, k))
    cc = start["co2_comb"] + np.outer(comb_target - start["co2_comb"], k)
    f = np.broadcast_to(phev_part, ev.shape)
    cp = np.broadcast_to(start["co2_phev"] if co2_phev is None else co2_phev, ev.shape).astype(float)
    return {"ev_share": ev, "phev_part": f, "co2_comb": cc, "co2_phev": cp, "co2": mix_co2(ev, f, cp, cc)}

