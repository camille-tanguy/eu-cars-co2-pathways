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
        mode = model.expit(model.logit(base) + k * (model.logit(spec["share_end"]) - model.logit(base)))
        vol = mode * m_base
        lo, hi = vol / m_max, min(vol / m_min, 1)
        src = f"S-curve from EEA {y['base']} share to {spec['share_end']:.0%} in {y['end']} (IEA: 'nearly 100%')"
    else:
        raise ValueError(f"unknown ev_share method {spec['method']}")
    return rng.triangular(lo, mode, hi, n), {"distribution": f"Triangular({lo:.3f}, {mode:.3f}, {hi:.3f})",
                                             "mode": mode, "source": src}


def phev_part_end(spec, iea_phev_part):
    if spec["method"] == "constant":
        return None
    if spec["method"] == "iea":
        return iea_phev_part[spec["iea_category"]]
    raise ValueError(f"unknown phev_part method {spec['method']}")


def build(cfg, drv, only=None):
    """Simulate every scenario. Returns (sims, inputs, years).

    sims: {key: dict of (n, len(years)) arrays from model.simulate}, inputs: one dict per scenario
    describing its assumptions (written to results so the paper can cite them), years: base..end.
    """
    y, seed, n = cfg["years"], cfg["seed"], cfg["n_draws"]
    years = np.arange(y["base"], y["end"] + 1)
    start = drv.loc[y["base"], ["ev_share", "co2_comb", "co2_phev", "phev_part"]].to_dict()
    iea_f = dp.load_iea_phev_part(cfg["paths"]["iea"], y["end"])

    # combustion-car CO2 is the same in every scenario (same draws, so scenario gaps are paired)
    comb, fc = model.trend_draws(drv.co2_comb.loc[y["history_start"]:y["base"]], y["target"],
                                 stream(seed, "co2_comb"), n)

    sims, inputs = {}, []
    for key, spec in cfg["scenarios"].items():
        if only and key not in only:
            continue
        ev, info = ev_share_draws(spec["ev_share"], drv, cfg, stream(seed, f"ev_share/{key}"))
        f_end = phev_part_end(spec["phev_part"], iea_f)
        f = model.phev_part_path(years, y["base"], start["phev_part"], y["end"], f_end)
        sims[key] = model.simulate(start, ev, comb, f, years, y["base"], y["target"])
        inputs.append({
            "scenario": key, "label": spec["label"],
            f"ev_share_{y['target']}_distribution": info["distribution"],
            f"ev_share_{y['target']}_mode": info["mode"],
            "ev_share_source": info["source"],
            f"phev_part_{y['base']}": start["phev_part"],
            f"phev_part_{y['end']}": start["phev_part"] if f_end is None else f_end,
            "phev_part_source": "constant" if f_end is None else f"IEA Europe {spec['phev_part']['iea_category']}",
            f"co2_comb_{y['target']}_distribution": f"{fc['mean']:.2f} + {fc['se']:.2f} * t({fc['df']:.0f})",
            "co2_phev": start["co2_phev"],
        })
    return sims, inputs, years
