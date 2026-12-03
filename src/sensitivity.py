"""One-at-a-time sensitivity: rerun every scenario with one assumption changed (see config.yaml)."""
import numpy as np
import pandas as pd

from src import data_processing as dp
from src import scenarios


def run(cfg, drv, targets, horizons, only=None):
    """Median, 90% interval and chance of meeting the targets, baseline and each variant, per scenario and year.

    Variants that change the CO2 basis (real-world PHEV values) are not comparable with the targets, which
    are set on test values, so their p_meet columns are left empty.
    """
    variants = {"baseline": {"label": "Baseline"}, **cfg["sensitivity"]["variants"]}
    rows = []
    for name, v in variants.items():
        sims, _, years = scenarios.build(cfg, drv, only=only, variant=v)
        comparable = "co2_phev_factor" not in v
        for key, sim in sims.items():
            for y in horizons:
                c = sim["co2"][:, list(years).index(y)]
                t_force, t_prop = dp.target_value(targets, y), dp.target_value(targets, y, "proposal")
                rows.append({
                    "variant": name, "label": v["label"], "scenario": key, "year": y, "real_world": not comparable,
                    "median": np.median(c), "p5": np.percentile(c, 5), "p95": np.percentile(c, 95),
                    "p_meet_in_force": np.mean(c <= t_force) if comparable else np.nan,
                    "p_meet_proposal": np.mean(c <= t_prop) if comparable and not np.isnan(t_prop) else np.nan,
                })
    out = pd.DataFrame(rows)
    base = out[out.variant == "baseline"].set_index(["scenario", "year"])["median"]
    out["change_vs_baseline"] = out["median"] - base.loc[list(zip(out.scenario, out.year))].to_numpy()
    return out
