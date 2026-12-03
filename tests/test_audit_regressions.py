"""Focused regressions for the December 2026 audit."""
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
import yaml
from src import data_processing as dp, model, scenarios

def test_hev_fuel_mode_precedes_mixed_fuel_label(tmp_path):
    p = tmp_path / "mini.csv"
    pd.DataFrame({
        "year": [2025, 2025, 2025, 2025], "country": ["SK"] * 4,
        "ft": ["petrol/electric", "petrol/electric", "electric", "petrol/electric"],
        "fm": ["H", "P", "", None], "regs": [2, 4, 5, 3],
    }).to_csv(p, index=False)
    assert dp.load_eea(p, ["SK"]).powertrain.tolist() == ["HEV", "PHEV", "BEV", "PHEV"]

def test_phev_freeze_expires_after_2029():
    years = np.arange(2025, 2032)
    start = {"co2_phev": 32.0}
    steps = {2026: 2.0, 2028: 2.86}
    def path(fraction):
        return scenarios.co2_phev_path(
            years, start, {"co2_phev_steps": steps, "phev_80km_share": fraction}
        ) / 32
    assert np.allclose(path(0.0), [1, 2, 2, 2.86, 2.86, 2.86, 2.86])
    assert np.allclose(path(0.5), [1, 1.5, 1.5, 1.93, 1.93, 2.86, 2.86])
    assert np.allclose(path(1.0), [1, 1, 1, 1, 1, 2.86, 2.86])

@pytest.mark.parametrize("fraction", [-0.01, 1.01])
def test_bad_freeze_fraction_rejected(fraction):
    with pytest.raises(ValueError, match="between zero and one"):
        scenarios.co2_phev_path([2028], {"co2_phev": 32}, {
            "co2_phev_steps": {2026: 2.0}, "phev_80km_share": fraction
        })

def test_freeze_fraction_without_steps_rejected():
    with pytest.raises(ValueError, match="requires co2_phev_steps"):
        scenarios.co2_phev_path([2028], {"co2_phev": 32},
                                {"phev_80km_share": 0.5})

def test_invalid_regression_inputs_rejected():
    df = pd.DataFrame({"year": [2020, 2021, 2022], "value": [10., 9., 8.]})
    with pytest.raises(ValueError, match="Unknown model"):
        model.fit_predict(df, 1, model="quadratic")
    with pytest.raises(ValueError, match="positive integer"):
        model.fit_predict(df, 0)
    with pytest.raises(ValueError, match="at least 3"):
        model.fit_predict(df.iloc[:2], 1)
    with pytest.raises(ValueError, match="unique years"):
        model.fit_predict(df.assign(year=[2020, 2020, 2022]), 1)
    with pytest.raises(ValueError, match="non-finite"):
        model.fit_predict(df.assign(value=[10, np.nan, 8]), 1)

def test_invalid_ev_scurve_rejected():
    cfg = yaml.safe_load(Path("config.yaml").read_text())
    spec = {"method": "scurve", "share_end": 1.0}
    drv = pd.DataFrame({"regs": [1e7] * 7, "ev_share": [0.2] * 7},
                       index=list(range(2019, 2026)))
    with pytest.raises(ValueError, match="strictly between"):
        scenarios.ev_share_draws(spec, drv, cfg, np.random.default_rng(42))

def test_snapshot_hybrid_edge_case():
    p = Path("data/eea/eea_summary.csv")
    raw = pd.read_csv(p)
    affected = raw[(raw.year == 2025) & (raw.country == "SK")
                   & (raw.ft.fillna("").str.lower() == "petrol/electric")
                   & (raw.fm == "H")]
    assert affected.regs.sum() == 2
    corrected = dp.load_eea(p, ["SK"])
    assert corrected.loc[affected.index, "powertrain"].eq("HEV").all()

def test_baseline_scenarios_unchanged():
    cfg = yaml.safe_load(Path("config.yaml").read_text())
    assert set(cfg["scenarios"]) == {"slow", "steps", "cps"}
    assert cfg["n_draws"] == 5000
    assert cfg["sensitivity"]["variants"]["phev_freeze_half"]["phev_80km_share"] == 0.5

def test_monte_carlo_reproducibility_and_conditional_effects():
    """Fixed-seed simulations repeat exactly, and draft eligibility ends in 2029."""
    from pathlib import Path
    cfg = yaml.safe_load(Path("config.yaml").read_text())
    root = Path.cwd()
    cfg["paths"] = {k: root / v for k, v in cfg["paths"].items()}
    cfg["n_draws"] = 250
    drv = dp.drivers(dp.load_eea(cfg["paths"]["eea"], cfg["eu27"]))
    baseline_a, _, years = scenarios.build(cfg, drv, only=["steps"])
    baseline_b, _, _ = scenarios.build(cfg, drv, only=["steps"])
    assert np.array_equal(baseline_a["steps"]["co2"], baseline_b["steps"]["co2"])
    steps = cfg["sensitivity"]["variants"]["phev_new_rules"]
    half = cfg["sensitivity"]["variants"]["phev_freeze_half"]
    full = cfg["sensitivity"]["variants"]["phev_freeze_all"]
    no_exempt, _, _ = scenarios.build(cfg, drv, only=["steps"], variant=steps)
    freeze_half, _, _ = scenarios.build(cfg, drv, only=["steps"], variant=half)
    freeze_all, _, _ = scenarios.build(cfg, drv, only=["steps"], variant=full)
    index_2028 = list(years).index(2028)
    index_2030 = list(years).index(2030)
    assert np.all(freeze_all["steps"]["co2"][:, index_2028]
                  <= freeze_half["steps"]["co2"][:, index_2028])
    assert np.all(freeze_half["steps"]["co2"][:, index_2028]
                  <= no_exempt["steps"]["co2"][:, index_2028])
    assert np.array_equal(freeze_half["steps"]["co2"][:, index_2030],
                          no_exempt["steps"]["co2"][:, index_2030])
    assert np.array_equal(freeze_all["steps"]["co2"][:, index_2030],
                          no_exempt["steps"]["co2"][:, index_2030])
