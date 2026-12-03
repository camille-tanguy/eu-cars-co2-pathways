"""Checks from data/README.md, made automatic. Run with: pytest"""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from src import backtest as bt
from src import data_processing as dp
from src import decomposition as dec
from src import model, risk, scenarios, sensitivity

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


def test_backtest_does_not_see_the_test_years(eea, drv):
    observed, _ = dp.observed_co2(eea)
    stream = lambda name: scenarios.stream(1, name)
    a = bt.backtest(drv, observed, [2021], 2023, 2025, stream, 200)
    # change what happened in 2024-2025: the predictions must not move
    drv2, obs2 = drv.copy(), observed.copy()
    drv2.loc[[2024, 2025], ["ev_share", "co2_comb"]] *= 1.5
    obs2.loc[obs2.year >= 2024, "co2"] *= 1.5
    b = bt.backtest(drv2, obs2, [2021], 2023, 2025, stream, 200)
    assert np.allclose(a.predicted, b.predicted)
    assert not np.allclose(a.actual, b.actual)


def test_sensitivity_variants_move_the_right_way(cfg, drv):
    t = dp.load_targets(cfg["paths"]["targets"])
    s = sensitivity.run(cfg, drv, t, [2030], only=["steps"]).set_index("variant")["change_vs_baseline"]
    assert s["baseline"] == 0
    assert s["comb_flat"] > 0 > s["comb_double"]
    assert s["market_largest"] > 0 > s["market_smallest"]
    assert s["phev_constant"] > 0 and s["phev_real_world"] > 0 and s["phev_new_rules"] > 0


def test_combustion_drivers_add_up(eea):
    d = dec.combustion_drivers(dp.combustion_profile(eea), 2021, 2025)
    for _, g in d.groupby("split"):
        assert g.contribution.sum() == pytest.approx(g.total_change.iloc[0])
        assert g.total_change.iloc[0] == pytest.approx(g.observed_change.iloc[0], abs=0.05)


def test_exposure_is_zero_below_target():
    t = pd.DataFrame({"period_start": [2025, 2030], "period_end": [2029, 2034], "target_gkm": [90.0, 50.0],
                      "status": ["in force", "in force"]})
    years = np.arange(2025, 2031)
    co2 = np.tile([95, 92, 89, 80, 70, 60], (10, 1)).astype(float)   # 2025-27 average 92 -> 2 g/km over
    e = risk.exposure({"s": {"co2": co2}}, years, t, 1e6, 95, [2025, 2027]).set_index("period")
    assert e.loc["2025-2027", "eur_bn_median"] == pytest.approx(2 * 95 * 1e6 * 3 / 1e9)
    assert e.loc["2028", "eur_bn_median"] == 0
    assert e.loc["2030", "eur_bn_median"] == pytest.approx(10 * 95 * 1e6 / 1e9)


def test_phev_steps_path():
    start = {"co2_phev": 32.0}
    path = scenarios.co2_phev_path(np.arange(2025, 2030), start, {"co2_phev_steps": {2026: 2.0, 2028: 2.86}})
    assert np.allclose(path, [32, 64, 64, 32 * 2.86, 32 * 2.86])
    assert scenarios.co2_phev_path(np.arange(2025, 2030), start, {}) is None


def test_exposure_higher_under_new_phev_rules(cfg, drv):
    t = dp.load_targets(cfg["paths"]["targets"])
    base, _, years = scenarios.build(cfg, drv, only=["steps"])
    new, _, _ = scenarios.build(cfg, drv, only=["steps"], variant=cfg["sensitivity"]["variants"]["phev_new_rules"])
    regs = drv.regs.loc[cfg["years"]["base"]]
    tot = lambda sims: risk.exposure(sims, years, t, regs, 95, [2025, 2027]).set_index("period").loc["2025-2035 total", "eur_bn_median"]
    assert tot(new) > tot(base)


def test_main_runs_with_a_config_outside_the_repo(tmp_path):
    import main
    c = yaml.safe_load((ROOT / "config.yaml").read_text())
    c["paths"] = {k: str(ROOT / v) for k, v in c["paths"].items()}
    c["paths"]["results"] = str(tmp_path / "out")
    c["n_draws"] = 200
    (tmp_path / "my.yaml").write_text(yaml.safe_dump(c))
    main.main(["--config", str(tmp_path / "my.yaml")])
    assert (tmp_path / "out" / "tables" / "co2_paths.csv").exists()
    assert (tmp_path / "out" / "run_info.json").exists()
