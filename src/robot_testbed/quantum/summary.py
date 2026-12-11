"""Resumen pareado por robot y visualización a partir de mediciones del piloto."""

from collections import defaultdict

import numpy as np


def describe(values):
    x = np.asarray(values, dtype=float)
    if not len(x):
        return {"n": 0}
    q25, median, q75 = np.percentile(x, [25, 50, 75]).tolist()
    return {"n": len(x), "mean": float(x.mean()), "sd": float(x.std(ddof=1)) if len(x)>1 else None,
            "median": median, "q25": q25, "q75": q75, "iqr": q75-q25}


def paired_difference(rows, reference):
    by_method = defaultdict(dict)
    for seed, method, rmse in rows:
        by_method[method][seed] = rmse
    if reference not in by_method:
        return {}
    result = {}
    for name, values in by_method.items():
        seeds = sorted(values.keys() & by_method[reference].keys())
        if not seeds:
            continue
        diff = np.array([values[s] - by_method[reference][s] for s in seeds])
        draws = np.random.default_rng(20261).choice(diff, size=(5000, len(diff)), replace=True)
        result[name] = {**describe(diff), "paired_seeds": seeds,
                        "bootstrap_mean_ci95": np.percentile(draws.mean(axis=1), [2.5, 97.5]).tolist()
                        if len(diff) > 1 else None}
    return result


def summarize(a1, a2):
    """Las unidades independientes son realizaciones del robot, no poses ni shots."""
    models = {}
    for robot in sorted({r["robot"] for r in a1}):
        rows = [r for r in a1 if r["robot"] == robot]
        methods = {}
        for method in sorted({r["method"] for r in rows}):
            sample = [r for r in rows if r["method"] == method]
            methods[method] = {
                key: describe([r[key] for r in sample if r.get(key) is not None])
                for key in ("test_rmse_mm", "test_physical_rmse_mm", "elapsed_s", "preparation_s",
                            "construction_s", "solver_s", "post_s", "initial_grid_gap_m2",
                            "initial_solver_gap_m2")
            }
        models[robot] = {"methods": methods, "physical_delta_vs_trf_mm": paired_difference(
            [(r["seed"], r["method"], r["test_physical_rmse_mm"]) for r in rows
             if r.get("test_physical_rmse_mm") is not None], "trf")}
    design = {}
    rows = [dict(r, seed=run["seed"]) for run in a2 for r in run["methods"]]
    for k in sorted({r["k"] for r in rows}):
        sample = [r for r in rows if r["k"] == k]
        methods = {}
        for method in sorted({r["method"] for r in sample}):
            all_rows = [r for r in sample if r["method"] == method]
            valid = [r for r in all_rows if r["feasible"]]
            methods[method] = {
                "attempts": len(all_rows), "valid": len(valid),
                "physical_rmse_mm": describe([r["physical"]["position_rmse_mm"] for r in valid]),
                "physical_orientation_rmse_deg": describe([r["physical"]["orientation_rmse_deg"] for r in valid]),
                "measured_rmse_mm": describe([r["measured"]["position_rmse_mm"] for r in valid]),
                "logdet_gap": describe([r["logdet_gap"] for r in valid]),
                "proxy_gap": describe([r["proxy_gap"] for r in valid]),
            }
        design[str(k)] = {"methods": methods, "physical_delta_vs_exhaustive_d_mm": paired_difference(
            [(r["seed"], r["method"], r["physical"]["position_rmse_mm"])
             for r in sample if r["feasible"]], "exhaustive_d")}
    return {"a1": models, "a2": design, "uncertainty_unit": "robot_seed",
            "bootstrap": {"resamples": 5000, "seed": 20261, "interval": "paired_percentile_95"}}


def make_figure(a1, a2, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(11.7, 4.4), constrained_layout=True)
    labels = {"nominal": "Nominal", "trf": "TRF", "exact": "QUBO exacto", "qaoa": "QAOA",
              "random": "Aleatorio", "greedy_d": "Greedy D", "exhaustive_d": "D exacto"}
    for i, robot in enumerate(("2R", "6R")):
        names = ["nominal", "trf", "exact", "qaoa"]
        for j, method in enumerate(names):
            data = [r["test_physical_rmse_mm"] for r in a1 if r["robot"] == robot and r["method"] == method]
            axes[i].scatter(np.full(len(data), j), data, color="#64969d", alpha=.65, s=18)
            axes[i].plot(j, np.median(data), marker="_", color="#0d3f46", markersize=20, mew=2)
        axes[i].set_xticks(range(len(names)), [labels[m] for m in names], rotation=25, ha="right")
        axes[i].set(title=f"A1 · manipulador {robot}", ylabel="RMSE físico de prueba (mm)", ylim=(0, None))
    rows = [dict(r, seed=run["seed"]) for run in a2 for r in run["methods"] if r["feasible"]]
    budgets = sorted({r["k"] for r in rows})
    names = ["random", "random_best_proxy", "greedy_d", "exact", "qaoa"]
    labels["random_best_proxy"] = "Mejor sorteo"
    axes[2].axhline(0, color="#aaa", linewidth=1)
    for idx, k in enumerate(budgets):
        color, marker = (("#166a82", "o"), ("#b75a28", "s"), ("#705096", "^"))[idx]
        scores = paired_difference(
            [(r["seed"], r["method"], r["physical"]["position_rmse_mm"])
             for r in rows if r["k"] == k], "exhaustive_d")
        for j, method in enumerate(names):
            if method not in scores:
                continue
            mean = scores[method]["mean"]
            ci = scores[method]["bootstrap_mean_ci95"]
            error = [[mean-ci[0]], [ci[1]-mean]] if ci else None
            axes[2].errorbar(j + .20*(idx-(len(budgets)-1)/2), mean, yerr=error, fmt=marker,
                             color=color, markersize=4.5, capsize=2, label=f"k = {k}" if j == 0 else None)
    axes[2].set_xticks(range(len(names)), [labels[m] for m in names], rotation=25, ha="right")
    axes[2].set(title="A2 · selección de poses", ylabel="Diferencia media de RMSE frente a D exacto (mm)")
    axes[2].margins(y=.18)
    axes[2].legend(frameon=False)
    for ax in axes:
        ax.grid(axis="y", alpha=.22)
        ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(path, dpi=150)
    plt.close(fig)
