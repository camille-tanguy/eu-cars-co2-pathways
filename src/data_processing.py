"""Ingestion and cleaning: turn the files in data/ into the yearly tables the model uses.

EEA rows are year x country x fuel type x fuel mode with registration-weighted sums
(see data/README.md), so every average here is sum_x / n_x after adding rows up.
"""
import numpy as np
import pandas as pd

POWERTRAINS = ["BEV", "PHEV", "HEV", "ICE"]


def load_eea(path, eu27):
    """EEA new cars, EU-27 only, with a powertrain label per row."""
    eea = pd.read_csv(path)
    eea = eea[eea.country.isin(eu27)].copy()   # targets are EU only: drop NO, IS, GB
    ft = eea.ft.fillna("").str.lower().str.strip()
    fm = eea.fm.fillna("").str.upper().str.strip()
    # Pure electric/hydrogen remains zero-emission; otherwise fuel mode H
    # identifies a regular (non-plug-in) hybrid even if the fuel label is mixed.
    eea["powertrain"] = np.select(
        [ft.isin(["electric", "hydrogen"]), fm.eq("H"), ft.str.contains("electric", regex=False)],
        ["BEV", "HEV", "PHEV"], "ICE")   # HEV flagged only from 2019
    # the model has three groups: regular hybrids count as combustion cars
    eea["group"] = eea.powertrain.replace({"HEV": "COMB", "ICE": "COMB"})
    return eea


def _wavg(sums, var):
    return sums[f"sum_{var}"] / sums[f"n_{var}"]


def observed_co2(eea):
    """Average CO2 of all new cars per year on the WLTP scale.

    WLTP exists properly from 2019. Before that, NEDC is scaled up with the WLTP/NEDC ratio of cars
    that report both values in 2019-2020. Returns (table, ratio).
    """
    cols = ["n_wltp", "sum_wltp", "n_nedc", "sum_nedc", "sum_wltp_both", "sum_nedc_both"]
    yr = eea.groupby("year")[cols].sum()
    ratio = yr.loc[[2019, 2020], "sum_wltp_both"].sum() / yr.loc[[2019, 2020], "sum_nedc_both"].sum()
    wltp = yr.index >= 2019
    out = pd.DataFrame({
        "year": yr.index.astype(int),
        "co2": np.where(wltp, _wavg(yr, "wltp"), _wavg(yr, "nedc") * ratio),
        "test": np.where(wltp, "WLTP", "NEDC x ratio"),
    })
    return out.reset_index(drop=True), ratio


def powertrain_table(eea):
    """Registrations, sales share, CO2, mass and power per year x powertrain (BEV, PHEV, HEV, ICE)."""
    cols = ["regs", "n_wltp", "sum_wltp", "n_mass", "sum_mass", "n_power", "sum_power"]
    g = eea.groupby(["year", "powertrain"])[cols].sum()
    out = pd.DataFrame({
        "regs": g.regs,
        "share": g.regs / g.regs.groupby("year").transform("sum"),
        "co2_wltp": _wavg(g, "wltp"),
        "mass_kg": _wavg(g, "mass"),
        "power_kw": _wavg(g, "power"),
    })
    return out.reset_index()


def drivers(eea):
    """The model's inputs per year: EV share, PHEV part of EVs, CO2 of PHEV and combustion cars.

    `co2_mix` rebuilds the average from these drivers (BEV counted at 0 g/km), `co2_avg` is the observed
    average of all cars. The two match from 2020 on; before that, WLTP coverage is partial.
    """
    g = eea.groupby(["year", "group"])[["regs", "n_wltp", "sum_wltp"]].sum()
    regs = g.regs.unstack(fill_value=0)
    co2 = _wavg(g, "wltp").unstack()
    total = eea.groupby("year")[["regs", "n_wltp", "sum_wltp"]].sum()
    ev = regs.BEV + regs.PHEV
    out = pd.DataFrame({
        "regs": regs.sum(axis=1),
        "ev_share": ev / regs.sum(axis=1),
        "phev_part": regs.PHEV / ev,
        "co2_phev": co2.PHEV,
        "co2_comb": co2.COMB,
        "co2_avg": _wavg(total, "wltp"),
    })
    out["co2_mix"] = out.ev_share * out.phev_part * out.co2_phev + (1 - out.ev_share) * out.co2_comb
    out.index = out.index.astype(int)
    return out.rename_axis("year")


def load_iea_phev_part(path, year):
    """PHEV part of EV sales in the IEA Europe projections for `year`, by IEA category (Projection-...)."""
    iea = pd.read_csv(path)
    p = iea[(iea.region == "Europe") & (iea.parameter == "EV sales") & (iea.year == year)
            & iea.category.str.startswith("Projection")]
    p = p.pivot_table(index="category", columns="powertrain", values="value")
    return (p.PHEV / p.EV).to_dict()


def load_report_figure(path, scenario, year, metric):
    """One number taken by hand from the IEA report (see iea_report_figures.csv for page numbers)."""
    rep = pd.read_csv(path)
    return rep.query("scenario == @scenario and year == @year and metric == @metric").value.item()


def load_targets(path):
    return pd.read_csv(path)


def target_value(targets, year, status="in force"):
    """EU fleet target (g/km) in a given year. status: 'in force' or 'proposal'."""
    t = targets[targets.status.str.startswith(status)
                & (targets.period_start <= year) & (targets.period_end >= year)]
    return t.target_gkm.item() if len(t) else np.nan


def combustion_profile(eea):
    """Combustion cars (ICE + regular hybrids) per year: CO2, mass, power, CO2 per 100 kg, hybrid share.

    Also CO2 of ICE-only and hybrid cars. Regular hybrids are only flagged from 2019.
    """
    cols = ["regs", "n_wltp", "sum_wltp", "n_mass", "sum_mass", "n_power", "sum_power"]
    comb = eea[eea.group == "COMB"]
    g = comb.groupby("year")[cols].sum()
    by_pt = comb.groupby(["year", "powertrain"])[cols].sum()
    out = pd.DataFrame({
        "co2": _wavg(g, "wltp"),
        "mass_kg": _wavg(g, "mass"),
        "power_kw": _wavg(g, "power"),
        "hev_share": by_pt.regs.unstack().get("HEV", 0) / g.regs,
        "co2_ice": _wavg(by_pt, "wltp").unstack()["ICE"],
        "co2_hev": _wavg(by_pt, "wltp").unstack().get("HEV"),
    })
    out["co2_per_100kg"] = out.co2 / out.mass_kg * 100
    out.index = out.index.astype(int)
    return out.rename_axis("year")
