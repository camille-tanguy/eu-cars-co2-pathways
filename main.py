"""Run the whole analysis: data -> drivers -> scenarios -> tables and figures in results/.

    python main.py                    # everything, from the data in data/
    python main.py --refresh-data     # download EEA and IEA data again first (needs internet)
    python main.py --scenario steps   # only some scenarios (repeat the flag for several)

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

from src import data_processing as dp
from src import decomposition as dec
from src import metrics
from src import scenarios
from src import visualization as viz

ROOT = Path(__file__).parent
FETCH_SCRIPTS = ["data/eea/fetch_eea.py", "data/iea/fetch_iea.py"]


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
        "config": str(Path(config_path).resolve().relative_to(ROOT)),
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
    (out / "tables").mkdir(parents=True, exist_ok=True)
    (out / "figures").mkdir(parents=True, exist_ok=True)

    if args.refresh_data:
        for script in FETCH_SCRIPTS:
            print(f"refreshing data: {script}")
            subprocess.run([sys.executable, str(ROOT / script)], check=True)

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
    levers = dec.required_levers(sims, years, targets, y["base"], comb_cut, horizons)

    # 4. metric tables (M1-M3)
    paths = metrics.co2_paths(drv, sims, years, y["history_start"])
    shares = metrics.powertrain_shares(dp.powertrain_table(eea), sims, years, y["history_start"])
    gaps = metrics.gaps(sims, years, targets, "slow", horizons)

    # 5. outputs
    tables, figures = out / "tables", out / "figures"
    paths.to_csv(tables / "co2_paths.csv", index=False)
    shares.to_csv(tables / "powertrain_shares.csv", index=False)
    gaps.to_csv(tables / "gaps.csv", index=False)
    observed.to_csv(tables / "observed_co2.csv", index=False)
    drv.to_csv(tables / "drivers_observed.csv")
    pd.DataFrame(inputs).to_csv(tables / "scenario_inputs.csv", index=False)
    decomp.to_csv(tables / "decomposition.csv", index=False)
    levers.to_csv(tables / "required_levers.csv", index=False)
    viz.fan_chart(observed, sims, years, cfg, targets, figures / "fig_uncertainty.png")
    viz.decomposition_chart(decomp, cfg, figures / "fig_decomposition.png")
    viz.powertrain_chart(shares, cfg, figures / "fig_powertrain_shares.png")

    info = run_info(cfg, args.config, out)
    (out / "run_info.json").write_text(json.dumps(info, indent=2))
    print(f"wrote {len(info['outputs'])} files to {out.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
