"""Checks from data/README.md, made automatic. Run with: pytest"""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from src import data_processing as dp
from src import decomposition as dec
from src import model, scenarios

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="module")
def cfg():
    c = yaml.safe_load((ROOT / "config.yaml").read_text())
    c["paths"] = {k: ROOT / v for k, v in c["paths"].items()}
    c["n_draws"] = 500   # enough for the checks, keeps the tests fast
    return c


@pytest.fixture(scope="module")
def eea(cfg):
    return dp.load_eea(cfg["paths"]["eea"], cfg["eu27"])


@pytest.fixture(scope="module")
def drv(eea):
    return dp.drivers(eea)


def test_eu27_only(eea):
    assert eea.country.nunique() == 27
    assert not eea.country.isin(["NO", "IS", "GB"]).any()


def test_registrations_2025(eea):
    # EU-27 total; the README's 10,833,597 also counts Norway and Iceland
    assert eea.loc[eea.year == 2025, "regs"].sum() == pytest.approx(10.64e6, rel=1e-3)


def test_wltp_nedc_ratio(eea):
    _, ratio = dp.observed_co2(eea)
    assert ratio == pytest.approx(1.21, abs=0.005)


def test_mix_identity_reproduces_observed(drv):
    # the model's formula rebuilds the observed average from the drivers (WLTP-only years)
    gap = (drv.co2_mix - drv.co2_avg).loc[2020:2025].abs()
    assert gap.max() < 0.03


def test_powertrain_shares_sum_to_one(eea):
    pt = dp.powertrain_table(eea)
    assert np.allclose(pt.groupby("year").share.sum(), 1)


def test_ev_share_matches_readme(drv):
    assert drv.ev_share.loc[2025] == pytest.approx(0.275, abs=0.001)


def test_targets(cfg):
    t = dp.load_targets(cfg["paths"]["targets"])
    assert [dp.target_value(t, y) for y in (2025, 2030, 2035)] == [93.6, 49.5, 0.0]
    assert dp.target_value(t, 2035, "proposal") == 11.0


def test_simulation_starts_at_observed_base_year(cfg, drv):
    sims, _, years = scenarios.build(cfg, drv)
    base = drv.co2_mix.loc[cfg["years"]["base"]]
    for sim in sims.values():
        assert sim["co2"].shape == (cfg["n_draws"], len(years))
        assert np.allclose(sim["co2"][:, 0], base)


def test_scenarios_are_ordered_in_2030(cfg, drv):
    sims, _, years = scenarios.build(cfg, drv)
    i = list(years).index(cfg["years"]["target"])
    med = {k: np.median(s["co2"][:, i]) for k, s in sims.items()}
    assert med["slow"] > med["steps"] > med["cps"]


def test_adding_a_scenario_does_not_change_the_others(cfg, drv):
    a, _, _ = scenarios.build(cfg, drv, only=["steps"])
    b, _, _ = scenarios.build(cfg, drv)
    assert np.array_equal(a["steps"]["co2"], b["steps"]["co2"])


def test_fit_predict_recovers_a_line():
    train = pd.DataFrame({"year": range(2000, 2010), "value": 2.0 * np.arange(10) + 5})
    f = model.fit_predict(train, 2)
    assert np.allclose(f["mean"], [25, 27])


def test_shapley_adds_up_exactly():
    rng = np.random.default_rng(0)
    start = {"ev_share": rng.uniform(0, 1, 100), "phev_part": rng.uniform(0, 1, 100),
             "co2_comb": rng.uniform(80, 150, 100), "co2_phev": rng.uniform(20, 60, 100)}
    end = {k: v * rng.uniform(0.5, 1.5, 100) for k, v in start.items()}
    c = dec.shapley(start, end)
    total = (model.mix_co2(end["ev_share"], end["phev_part"], end["co2_phev"], end["co2_comb"])
             - model.mix_co2(start["ev_share"], start["phev_part"], start["co2_phev"], start["co2_comb"]))
    assert np.allclose(sum(c.values()), total)


def test_shapley_single_factor_gets_everything():
    start = {"ev_share": 0.3, "phev_part": 0.4, "co2_comb": 130.0, "co2_phev": 30.0}
    end = {**start, "co2_comb": 120.0}
    c = dec.shapley(start, end)
    assert c["co2_comb"] == pytest.approx(0.7 * -10)
    assert c["ev_share"] == c["phev_part"] == c["co2_phev"] == 0


def test_metric_tables(cfg, eea, drv):
    from src import metrics
    sims, _, years = scenarios.build(cfg, drv)
    shares = metrics.powertrain_shares(dp.powertrain_table(eea), sims, years, 2021)
    proj = shares[(shares.scenario != "observed") & shares.powertrain.isin(["BEV", "PHEV", "COMB"])]
    assert np.allclose(proj.groupby(["scenario", "year"]).p50.sum(), 1)
    obs = shares[(shares.scenario == "observed") & shares.powertrain.isin(["BEV", "PHEV", "COMB"])]
    assert np.allclose(obs.groupby("year").p50.sum(), 1)

    t = dp.load_targets(cfg["paths"]["targets"])
    g = metrics.gaps(sims, years, t, "slow", [2030, 2035])
    row = g[(g.year == 2030) & (g.scenario == "slow") & (g.benchmark == "49.5 g/km")].iloc[0]
    assert row.gap_median == pytest.approx(row.co2_median - 49.5)
