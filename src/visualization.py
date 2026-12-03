"""Figures for the paper and the slides. Each function takes tables or draws and saves one PNG."""
import matplotlib

matplotlib.use("Agg")   # no display needed: main.py only writes files
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import data_processing as dp

plt.rcParams.update({"figure.dpi": 110, "axes.grid": True, "grid.alpha": 0.25})
UNIT = "gCO2/km (WLTP)"
# categorical slots in fixed order (validated colour-blind-safe for adjacent marks)
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#4a3aa7", "#e34948"]
INK, MUTED = "#0b0b0b", "#52514e"


def fan_chart(observed, sims, years, cfg, targets, path, figsize=(11, 6.5), title=True):
    """Observed average CO2, then median + 50% and 90% bands per scenario, with the EU targets.

    figsize/title: the paper uses a smaller figure without title (the caption replaces it), so the text
    prints at a readable size.
    """
    fig, ax = plt.subplots(figsize=figsize)
    for key, sim in sims.items():
        spec = cfg["scenarios"][key]
        q = np.percentile(sim["co2"], [5, 25, 50, 75, 95], axis=0)
        ax.fill_between(years, q[0], q[4], color=spec["color"], alpha=0.15, lw=0)
        ax.fill_between(years, q[1], q[3], color=spec["color"], alpha=0.35, lw=0)
        ax.plot(years, q[2], color=spec["color"], lw=2, label=f"{spec['label']}: median, 50% and 90% bands")

    first = int(observed.year.min())
    ax.plot(observed.year, observed.co2, "k.-", lw=2,
            label=f"observed (EEA, {first}-2018 converted from NEDC)")

    end = cfg["years"]["end"]
    tyears = np.arange(cfg["years"]["base"], end + 2)   # one year past the end so the last step shows
    ax.step(tyears, [dp.target_value(targets, y) for y in tyears], where="post", color="k", ls="--", lw=2,
            label="EU target in force (93.6 / 49.5 / 0 g/km)")
    prop = dp.target_value(targets, end, "proposal")
    ax.plot(end, prop, "kD", ms=7, label=f"{end} if relaxed: proposal, not yet adopted ({prop:g} g/km)")
    if title:   # in the paper the caption says it
        ax.text(end + 0.9, -7, f"0 g/km from {end} (current law)", ha="right", va="center", fontsize=9)

    ax.set_xlim(first, end + 1)
    ax.set_ylim(-12, 180)
    ax.set_xlabel("year", fontsize=11)
    ax.set_ylabel(f"average CO2 of new cars, {UNIT}" if title else "average CO2, g/km (WLTP)", fontsize=11)
    if title:
        ax.set_title("EU-27 new cars: average CO2, observed and projected by scenario", fontsize=13)
    ax.legend(fontsize=9 if title else 8, loc="lower left")
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def decomposition_chart(dec, cfg, path, width=10, horizons=None, title=True):
    """Stacked horizontal bars: change in average CO2 split by factor, observed then per scenario.

    dec: rows from decomposition.history / projection (uses the mean contributions, which add up exactly).
    width/horizons/title: the paper uses a narrower figure, only the target year and no title.
    """
    from src.decomposition import FACTORS, LABELS

    y = cfg["years"]
    # (scenario, from, to, label, group): groups are observed / to target year / to end year
    rows = [("observed", y["history_start"], y["base"], f"Observed {y['history_start']}-{y['base']}", 0)]
    for g, to in enumerate(horizons or (y["target"], y["end"]), start=1):
        rows += [(k, y["base"], to, f"{s['label']}, {y['base']}-{to}", g) for k, s in cfg["scenarios"].items()
                 if ((dec.scenario == k) & (dec.to_year == to)).any()]

    fig, ax = plt.subplots(figsize=(width, (0.55 if title else 0.38) * len(rows) + (1.6 if title else 0.9)))
    pos = []
    for j, (scen, a, b, _, group) in enumerate(rows):
        p = j + 0.6 * group   # a gap between groups
        pos.append(p)
        d = dec[(dec.scenario == scen) & (dec.from_year == a) & (dec.to_year == b)].set_index("factor")["mean"]
        left_neg, left_pos = 0.0, 0.0
        for i, f in enumerate(FACTORS):
            v = d.get(f, 0.0)
            if abs(v) < 1e-9:
                continue
            left = left_neg if v < 0 else left_pos
            ax.barh(p, v, left=left, height=0.62, color=PALETTE[i], edgecolor="white", linewidth=1.5,
                    label=LABELS[f] if j == 0 or f not in ax.get_legend_handles_labels()[1] else None)
            if v < 0:
                left_neg += v
            else:
                left_pos += v
        total = d.sum()
        ax.text(min(left_neg, 0) - 1, p, f"{total:+.1f}", va="center", ha="right", fontsize=9, color=INK)

    ax.set_yticks(pos, [r[3] for r in rows], fontsize=9, color=INK)
    ax.invert_yaxis()
    ax.axvline(0, color=MUTED, lw=1)
    shown = pd.concat([dec[(dec.scenario == r[0]) & (dec.from_year == r[1]) & (dec.to_year == r[2])] for r in rows])
    lo = shown.groupby(["scenario", "from_year", "to_year"])["mean"]
    ax.set_xlim(lo.apply(lambda s: s[s < 0].sum()).min() * 1.15, 3)
    ax.set_xlabel(f"change in average CO2 of new cars, {UNIT} (negative = cut)", fontsize=10, color=INK)
    if title:
        ax.set_title("Where the CO2 cut comes from: Shapley decomposition of the powertrain mix", fontsize=12)
    ax.grid(axis="y", visible=False)
    handles, labels = ax.get_legend_handles_labels()
    order = [labels.index(LABELS[f]) for f in FACTORS if LABELS[f] in labels]
    ax.legend([handles[i] for i in order], [labels[i] for i in order], fontsize=9, loc="upper left",
              frameon=False, title="Factor", title_fontsize=9)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def powertrain_chart(shares, cfg, path):
    """100% stacked columns per year: observed, then each scenario's median path, one panel per scenario."""
    groups = [("BEV", "Battery electric (BEV)"), ("PHEV", "Plug-in hybrid (PHEV)"),
              ("COMB", "Combustion incl. regular hybrids")]
    colors = dict(zip([g for g, _ in groups], PALETTE[:3]))   # same entities as in the decomposition chart
    keys = [k for k in cfg["scenarios"] if k in set(shares.scenario)]
    obs = shares[shares.scenario == "observed"].pivot(index="year", columns="powertrain", values="p50")
    base = cfg["years"]["base"]

    fig, axes = plt.subplots(1, len(keys), figsize=(4.2 * len(keys), 4.6), sharey=True, squeeze=False)
    for ax, key in zip(axes[0], keys):
        proj = shares[(shares.scenario == key) & (shares.year > base)].pivot(index="year", columns="powertrain",
                                                                              values="p50")
        both = pd.concat([obs[[g for g, _ in groups]], proj[[g for g, _ in groups]]])
        bottom = np.zeros(len(both))
        for g, label in groups:
            ax.bar(both.index, both[g] * 100, bottom=bottom, width=0.72, color=colors[g], edgecolor="white",
                   linewidth=1.2, label=label)
            bottom += both[g].to_numpy() * 100
        ax.axvline(base + 0.5, color=MUTED, lw=1)
        ax.text(base + 0.7, 102, "projected", fontsize=8, color=MUTED, va="bottom")
        ax.text(base + 0.3, 102, "observed", fontsize=8, color=MUTED, va="bottom", ha="right")
        ev_end = (1 - proj.COMB.iloc[-1]) * 100
        ax.set_title(f"{cfg['scenarios'][key]['label']}\nEV share {proj.index[-1]}: {ev_end:.0f}%", fontsize=10)
        ax.set_ylim(0, 108)
        ax.set_xticks(both.index[::2], both.index[::2], rotation=45, fontsize=8)
        ax.grid(axis="x", visible=False)
    axes[0][0].set_ylabel("share of new-car sales, %", fontsize=10)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=9, frameon=False, bbox_to_anchor=(0.5, -0.04))
    fig.suptitle("EU-27 new-car sales by powertrain: observed and median path per scenario", fontsize=12)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def backtest_chart(bt, drv, observed, path):
    """One row per training window, one column per quantity: observed line and the 2024-2025 predictions."""
    quantities = [("ev_share", "EV share of sales, %", 100), ("co2_comb", f"combustion-car CO2, {UNIT}", 1),
                  ("co2", f"average CO2 of new cars, {UNIT}", 1)]
    models = {"driver model": PALETTE[0], "trend on average CO2": PALETTE[1]}
    variants = list(dict.fromkeys(bt.variant))
    obs = {"ev_share": drv.ev_share, "co2_comb": drv.co2_comb, "co2": observed.set_index("year").co2}
    first = 2019

    fig, axes = plt.subplots(len(variants), 3, figsize=(13, 3.6 * len(variants)), squeeze=False)
    for r, v in enumerate(variants):
        for c, (q, label, scale) in enumerate(quantities):
            ax = axes[r][c]
            s = obs[q].loc[first:]
            ax.plot(s.index, s * scale, "-", color=INK, lw=2, marker="o", ms=4, label="observed", zorder=3)
            w = bt[bt.variant == v].iloc[0]
            ax.axvspan(w.train_start - 0.4, w.cutoff + 0.4, color=MUTED, alpha=0.08, lw=0)
            for k, (m, col) in enumerate(models.items()):
                d = bt[(bt.variant == v) & (bt.model == m) & (bt.quantity == q)]
                if d.empty:
                    continue
                x = d.year + (k - 0.5) * 0.18
                ax.errorbar(x, d.predicted * scale, yerr=[(d.predicted - d.lo90) * scale, (d.hi90 - d.predicted) * scale],
                            fmt="o", ms=6, color=col, ecolor=col, elinewidth=2, capsize=0, label=f"{m}: median, 90% band")
            ax.set_xticks(range(first, 2026), range(first, 2026), fontsize=8)
            if r == 0:
                ax.set_title(label, fontsize=10)
            if c == 0:
                ax.set_ylabel(f"{v}\n(grey = training years)", fontsize=9)
    handles, labels = [], []
    for ax in axes.flat:
        for h, l in zip(*ax.get_legend_handles_labels()):
            if l not in labels:
                handles.append(h)
                labels.append(l)
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=9, frameon=False, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle("Back-test: predict 2024-2025 from earlier years only", fontsize=12)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def tornado_chart(sens, scenario, year, target, path, label_scenario):
    """Median CO2 in one scenario and year: each assumption moves it from the baseline (one bar per variant)."""
    d = sens[(sens.scenario == scenario) & (sens.year == year)].set_index("variant")
    base = d.loc["baseline", "median"]
    d = d.drop("baseline").assign(abs_change=lambda x: x.change_vs_baseline.abs()).sort_values("abs_change")
    fig, ax = plt.subplots(figsize=(9.5, 0.55 * len(d) + 1.8))
    for i, (_, r) in enumerate(d.iterrows()):
        ax.barh(i, r.change_vs_baseline, left=base, height=0.55, color=PALETTE[0])
        x = base + r.change_vs_baseline
        ax.text(x + (0.6 if r.change_vs_baseline >= 0 else -0.6), i, f"{r['median']:.1f} ({r.change_vs_baseline:+.1f})",
                va="center", ha="left" if r.change_vs_baseline >= 0 else "right", fontsize=9, color=INK)
    ax.set_yticks(range(len(d)), [f"{l} *" if rw else l for l, rw in zip(d.label, d.real_world)],
                  fontsize=9, color=INK)
    ax.axvline(base, color=INK, lw=1.5)
    left_of_target = base < target   # put each label on the side away from the other line
    ax.text(base - 0.3 if left_of_target else base + 0.3, len(d) - 0.35, f"baseline {base:.1f}",
            ha="right" if left_of_target else "left", va="bottom", fontsize=9, color=INK)
    ax.axvline(target, color=MUTED, lw=1.5, ls="--")
    ax.text(target + 0.3 if left_of_target else target - 0.3, -0.75, f"target {target:g}",
            ha="left" if left_of_target else "right", va="top", fontsize=9, color=MUTED)
    lo = min(base + d.change_vs_baseline.min(), target)
    hi = max(base + d.change_vs_baseline.max(), target)
    ax.set_xlim(lo - 0.35 * (hi - lo), hi + 0.35 * (hi - lo))
    ax.set_ylim(-1.2, len(d) - 0.1)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel(f"median average CO2 of new cars in {year}, {UNIT}", fontsize=10)
    ax.set_title(f"{label_scenario}, {year}: which assumption moves the result?", fontsize=12)
    if d.real_world.any():
        fig.text(0.01, -0.02, "* real-world CO2: not comparable with the target, which is set on test values",
                 fontsize=8, color=MUTED, ha="left")
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def combustion_chart(profile, start_year, path):
    """Combustion cars (incl. regular hybrids), indexed to start_year = 100: CO2, mass, CO2 per kg, power."""
    series = [("co2", "CO2 per km"), ("mass_kg", "Mass"), ("co2_per_100kg", "CO2 per kg"), ("power_kw", "Engine power")]
    p = profile.loc[start_year:]
    fig, ax = plt.subplots(figsize=(8.5, 5))
    for i, (col, label) in enumerate(series):
        idx = p[col] / p[col].iloc[0] * 100
        ax.plot(idx.index, idx, color=PALETTE[i], lw=2, marker="o", ms=5, label=label)
        ax.text(idx.index[-1] + 0.15, idx.iloc[-1], f"{label} {idx.iloc[-1]:.0f}", va="center", fontsize=9, color=INK)
    ax.axhline(100, color=MUTED, lw=1)
    ax.set_xlim(p.index[0] - 0.3, p.index[-1] + 1.6)
    ax.set_xticks(p.index, p.index)
    ax.set_ylabel(f"index, {start_year} = 100", fontsize=10)
    hev = p.hev_share
    ax.set_title(f"Combustion cars (incl. regular hybrids): heavier, but cleaner per kg\n"
                 f"regular hybrids {hev.iloc[0]:.0%} of combustion sales in {start_year}, "
                 f"{hev.iloc[-1]:.0%} in {p.index[-1]}", fontsize=11)
    ax.legend(fontsize=9, frameon=False, loc="lower left")
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
