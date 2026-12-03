"""Scenario construction: turn the `scenarios` block of config.yaml into model inputs.

IEA projections are at European level and given for 2035 only; the EU 2030 values are rebuilt here and
anchored to the EEA base-year EU-27 starting point (see data/README.md, section 2).
"""
import zlib

import numpy as np

from src import data_processing as dp
from src import model


def stream(seed, name):
    """A random generator per input, so adding a scenario never changes the draws of the others."""
    return np.random.default_rng([seed, zlib.crc32(name.encode())])


def market_sizes(drv, years):
    """New-car market (million registrations): smallest, base-year and largest over `years`."""
    m = drv.regs.loc[years[0]:years[1]] / 1e6
    return m.min(), m.loc[years[1]], m.max()


def ev_share_draws(spec, drv, cfg, rng):
    """Draws of the target-year EV share, plus a dict describing how they were made."""
    y, n = cfg["years"], cfg["n_draws"]
    base = drv.ev_share.loc[y["base"]]
    m_min, m_base, m_max = market_sizes(drv, cfg["years"]["market_range"])

    if spec["method"] == "trend":
        draws, f = model.trend_draws(drv.ev_share.loc[y["history_start"]:y["base"]], y["target"], rng, n)
        return np.clip(draws, 0, 1), {"distribution": f"{f['mean']:.3f} + {f['se']:.3f} * t({f['df']:.0f})",
                                      "mode": f["mean"], "source": "EEA EV share trend"}

    if spec["method"] == "iea_volume":
        vol = dp.load_report_figure(cfg["paths"]["iea_report"], spec["iea_scenario"], y["target"], spec["metric"])
        lo, mode, hi = vol / m_max, vol / m_base, vol / m_min
        src = f"IEA GEVO 2026: {vol:g}M EU EV sales in {y['target']} / EEA market size"
    elif spec["method"] == "scurve":
        k = (y["target"] - y["base"]) / (y["end"] - y["base"])
        if not 0 < spec["share_end"] < 1:
            raise ValueError("S-curve end share must be strictly between zero and one")
        mode = model.expit(model.logit(base) + k * (model.logit(spec["share_end"]) - model.logit(base)))
        vol = mode * m_base
        lo, hi = vol / m_max, min(vol / m_min, 1)
        src = f"S-curve from EEA {y['base']} share to {spec['share_end']:.0%} in {y['end']} (IEA: 'nearly 100%')"
    else:
        raise ValueError(f"unknown ev_share method {spec['method']}")
    if spec.get("market"):   # sensitivity: one market size instead of the spread over market_range
        m = {"largest": m_max, "smallest": m_min}[spec["market"]]
        point = min(vol / m, 1)
        return np.full(n, point), {"distribution": f"fixed {point:.3f} ({spec['market']} market)",
                                   "mode": point, "source": src}
    if not (np.isfinite([lo, mode, hi]).all() and 0 <= lo <= mode <= hi <= 1):
        raise ValueError(f"Invalid EV share distribution: min={lo}, mode={mode}, max={hi}. "
                         "Check market size, EV volume and scenario assumptions.")
    return rng.triangular(lo, mode, hi, n), {"distribution": f"Triangular({lo:.3f}, {mode:.3f}, {hi:.3f})",
                                             "mode": mode, "source": src}


def phev_part_end(spec, iea_phev_part):
    if spec["method"] == "constant":
        return None
    if spec["method"] == "iea":
        return iea_phev_part[spec["iea_category"]]
    raise ValueError(f"unknown phev_part method {spec['method']}")


def co2_phev_path(years, start, variant):
    """Illustrative PHEV emission multipliers, NOT statutory utility factors.

    `phev_80km_share` is a stipulated eligible share for the *draft* November 2026
    exemption through 2029, not an estimate from EEA aggregate data.
    """
    steps = variant.get("co2_phev_steps")
    exempt = variant.get("phev_80km_share")
    if exempt is not None and not 0 <= exempt <= 1:
        raise ValueError("phev_80km_share must be between zero and one")
    if exempt is not None and not steps:
        raise ValueError("phev_80km_share requires co2_phev_steps")
    if not steps:
        return None
    years = np.asarray(years)
    mult = np.ones(len(years), dtype=float)
    for year, factor in sorted(steps.items()):
        if factor <= 0 or not np.isfinite(factor):
            raise ValueError("PHEV emission multipliers must be positive finite values")
        mult[years >= int(year)] = factor
    if exempt is not None:
        mask = (years >= 2026) & (years < 2030)
        mult[mask] = 1 + (1 - exempt) * (mult[mask] - 1)
    return start["co2_phev"] * mult


def build(cfg, drv, only=None, variant=None):
    """Simulate every scenario. Returns (sims, inputs, years).

    sims: {key: dict of (n, len(years)) arrays from model.simulate}, inputs: one dict per scenario
    describing its assumptions (written to results so the paper can cite them), years: base..end.
    variant: optional sensitivity overrides (see `sensitivity` in config.yaml). Draws come from the same
    streams as the baseline, so a variant differs from it only by the assumption it changes.
    """
    y, seed, n = cfg["years"], cfg["seed"], cfg["n_draws"]
    v = variant or {}
    if not (y["history_start"] <= y["base"] < y["target"] < y["end"]):
        raise ValueError("Require history_start <= base < target < end")
    if n < 1:
        raise ValueError("n_draws must be at least one")
    if only:
        unknown = set(only) - set(cfg["scenarios"])
        if unknown:
            raise ValueError(f"Unknown scenario(s): {sorted(unknown)}")
    years = np.arange(y["base"], y["end"] + 1)
    start = drv.loc[y["base"], ["ev_share", "co2_comb", "co2_phev", "phev_part"]].to_dict()
    start["co2_phev"] *= v.get("co2_phev_factor", 1)
    iea_f = dp.load_iea_phev_part(cfg["paths"]["iea"], y["end"])

    # combustion-car CO2 is the same in every scenario (same draws, so scenario gaps are paired)
    comb, fc = model.trend_draws(drv.co2_comb.loc[y["history_start"]:y["base"]], y["target"],
                                 stream(seed, "co2_comb"), n)
    comb = start["co2_comb"] + v.get("co2_comb_pace", 1) * (comb - start["co2_comb"])   # 0 = flat, 2 = twice as fast

    sims, inputs = {}, []
    for key, spec in cfg["scenarios"].items():
        if only and key not in only:
            continue
        ev_spec = {**spec["ev_share"], **({"market": v["market"]} if "market" in v else {})}
        ev, info = ev_share_draws(ev_spec, drv, cfg, stream(seed, f"ev_share/{key}"))
        f_end = phev_part_end(v.get("phev_part", spec["phev_part"]), iea_f)
        f = model.phev_part_path(years, y["base"], start["phev_part"], y["end"], f_end)
        sims[key] = model.simulate(start, ev, comb, f, years, y["base"], y["target"], co2_phev_path(years, start, v))
        inputs.append({
            "scenario": key, "label": spec["label"],
            f"ev_share_{y['target']}_distribution": info["distribution"],
            f"ev_share_{y['target']}_mode": info["mode"],
            "ev_share_source": info["source"],
            f"phev_part_{y['base']}": start["phev_part"],
            f"phev_part_{y['end']}": start["phev_part"] if f_end is None else f_end,
            "phev_part_source": "constant" if f_end is None else f"IEA Europe {spec['phev_part'].get('iea_category')}",
            f"co2_comb_{y['target']}_distribution": f"{fc['mean']:.2f} + {fc['se']:.2f} * t({fc['df']:.0f})",
            "co2_phev": start["co2_phev"],
        })
    return sims, inputs, years
