"""Run the whole analysis: data -> drivers -> scenarios -> tables and figures in results/.

    python main.py                    # everything, from the data in data/
    python main.py --refresh-data     # download EEA and IEA data again first (needs internet)
    python main.py --scenario steps   # only some scenarios, written to results/partial/<names>/

All assumptions are in config.yaml.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from src import backtest as bt
from src import data_processing as dp
from src import decomposition as dec
from src import metrics, risk, sensitivity
from src import scenarios
from src import visualization as viz

ROOT = Path(__file__).resolve().parent
FETCH_SCRIPTS = ["data/eea/fetch_eea.py", "data/iea/fetch_iea.py"]


def shown(path):
    """Path relative to the repository when it is inside it, absolute otherwise (e.g. a config in /tmp)."""
    path = Path(path).resolve()
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_commit():
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                                check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True,
                               check=True).stdout.strip() != ""
        return commit, dirty
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None, None


def run_info(cfg, config_path, out):
    """Everything needed to tell which code, data and settings produced the results."""
    commit, dirty = git_commit()
    return {
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": commit,
        "git_dirty": dirty,
        "python": sys.version.split()[0],
        "packages": {m: __import__(m).__version__ for m in ["numpy", "pandas", "scipy", "matplotlib", "yaml"]},
        "config": shown(config_path),
        "config_sha256": sha256(config_path),
        "seed": cfg["seed"],
        "n_draws": cfg["n_draws"],
        "inputs_sha256": {k: sha256(ROOT / p) for k, p in cfg["paths"].items() if k != "results"},
        "outputs": sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file()),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=ROOT / "config.yaml", type=Path)
    ap.add_argument("--refresh-data", action="store_true", help="download EEA and IEA data again first")
    ap.add_argument("--scenario", action="append", help="run only this scenario (key in config.yaml)")
    args = ap.parse_args(argv)

    cfg = yaml.safe_load(args.config.read_text())
    cfg["paths"] = {k: ROOT / v for k, v in cfg["paths"].items()}
    out = cfg["paths"]["results"]
    if args.scenario:   # a partial run must not overwrite the full results
        out = out / "partial" / "-".join(args.scenario)
    (out / "tables").mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(parents=True, exist_ok=True)

    if args.refresh_data:
        for script in FETCH_SCRIPTS:
            print(f"refreshing data: {script}", flush=True)
            if subprocess.run([sys.executable, str(ROOT / script)]).returncode != 0:
                sys.exit(f"stopped: {script} failed (see above)")

    # 1. ingestion and cleaning
    eea = dp.load_eea(cfg["paths"]["eea"], cfg["eu27"])
    targets = dp.load_targets(cfg["paths"]["targets"])
    observed, ratio = dp.observed_co2(eea)
    drv = dp.drivers(eea)
    print(f"EEA: {len(eea):,} rows, {eea.country.nunique()} countries, WLTP/NEDC ratio {ratio:.3f}")

    # 2. scenarios and Monte Carlo
    sims, inputs, years = scenarios.build(cfg, drv, only=args.scenario)
    print(f"simulated {len(sims)} scenarios x {cfg['n_draws']:,} draws, {years[0]}-{years[-1]}")

    # 3. decomposition: electrification vs combustion efficiency
    y = cfg["years"]
    horizons = [y["target"], y["end"]]
    decomp = pd.DataFrame(dec.history(drv, y["history_start"], y["base"])
                          + dec.projection(sims, years, horizons)
                          + (dec.between_scenarios(sims, years, "slow", horizons) if "slow" in sims else []))
    hist = drv.co2_comb.loc[y["history_start"]:y["base"]]
    comb_cut = -np.polyfit(hist.index, hist.values, 1)[0]   # g/km per year, observed trend
    # variants reported next to the baseline (e.g. the new PHEV test rules)
    alt = {name: scenarios.build(cfg, drv, only=args.scenario, variant=cfg["sensitivity"]["variants"][name])[0]
           for name in cfg.get("also_report", [])}
    levers = pd.concat([dec.required_levers(s, years, targets, y["base"], comb_cut, horizons).assign(variant=name)
                        for name, s in {"baseline": sims, **alt}.items()], ignore_index=True)
    levers = levers[["variant"] + [c for c in levers.columns if c != "variant"]]

    # 4. metric tables
    paths = metrics.co2_paths(drv, sims, years, y["history_start"])
    shares = metrics.powertrain_shares(dp.powertrain_table(eea), sims, years, y["history_start"])
    gaps = metrics.gaps(sims, years, targets, "slow", horizons)

    # 5. back-test
    b = cfg["backtest"]
    back = bt.backtest(drv, observed, b["train_starts"], b["cutoff"], y["base"],
                       lambda name: scenarios.stream(cfg["seed"], name), cfg["n_draws"])

    # 6. sensitivity, combustion-car drivers, indicative exposure
    # Include the 2028–2029 window: a proposed PHEV exemption expires at
    # the end of 2029 and therefore has no direct 2030 effect in this model.
    sensitivity_years = sorted(set(horizons + [year for year in (2028, 2029)
                                              if y["base"] <= year <= y["end"]]))
    sens = sensitivity.run(cfg, drv, targets, sensitivity_years, only=args.scenario)
    profile = dp.combustion_profile(eea)
    comb_drivers = dec.combustion_drivers(profile, y["history_start"], y["base"])
    r = cfg["risk"]
    regs = drv.regs.loc[y["base"]]
    expo = pd.concat([risk.exposure(s, years, targets, regs, r["premium_eur_per_gkm"], r["averaging"]).assign(variant=name)
                      for name, s in {"baseline": sims, **alt}.items()], ignore_index=True)
    expo = expo[["variant"] + [c for c in expo.columns if c != "variant"]]

    # 7. outputs
    tables, figures = out / "tables", out / "figures"
    paths.to_csv(tables / "co2_paths.csv", index=False)
    shares.to_csv(tables / "powertrain_shares.csv", index=False)
    gaps.to_csv(tables / "gaps.csv", index=False)
    back.to_csv(tables / "backtest.csv", index=False)
    bt.summary(back).to_csv(tables / "backtest_summary.csv", index=False)
    sens.to_csv(tables / "sensitivity.csv", index=False)
    profile.to_csv(tables / "combustion_profile.csv")
    comb_drivers.to_csv(tables / "combustion_drivers.csv", index=False)
    expo.to_csv(tables / "exposure.csv", index=False)
    observed.to_csv(tables / "observed_co2.csv", index=False)
    drv.to_csv(tables / "drivers_observed.csv")
    pd.DataFrame(inputs).to_csv(tables / "scenario_inputs.csv", index=False)
    decomp.to_csv(tables / "decomposition.csv", index=False)
    levers.to_csv(tables / "required_levers.csv", index=False)
    viz.fan_chart(observed, sims, years, cfg, targets, figures / "fig_uncertainty.png")
    viz.decomposition_chart(decomp, cfg, figures / "fig_decomposition.png")
    # smaller versions for the paper, so their text prints at a readable size
    viz.fan_chart(observed, sims, years, cfg, targets, figures / "fig_uncertainty_paper.png", figsize=(6.7, 3.4),
                  title=False)
    viz.decomposition_chart(decomp, cfg, figures / "fig_decomposition_paper.png", width=6.7,
                            horizons=[y["target"]], title=False)
    viz.powertrain_chart(shares, cfg, figures / "fig_powertrain_shares.png")
    viz.backtest_chart(back, drv, observed, figures / "fig_backtest.png")
    if "steps" in sims:
        viz.tornado_chart(sens, "steps", y["target"], dp.target_value(targets, y["target"]),
                          figures / "fig_sensitivity.png", cfg["scenarios"]["steps"]["label"])
    viz.combustion_chart(profile, 2019, figures / "fig_combustion.png")

    info = run_info(cfg, args.config, out)
    (out / "run_info.json").write_text(json.dumps(info, indent=2))
    print(f"wrote {len(info['outputs'])} files to {shown(out)}/")


if __name__ == "__main__":
    main()
