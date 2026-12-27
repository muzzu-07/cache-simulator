"""Changes one cache setting at a time, saves results.csv and draws graphs."""
import csv
import os

from cache_sim import simulate, load_trace
from workloads import WORKLOADS, TRACE_DIR

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = {"size": 4096, "block": 32, "assoc": 2, "policy": "LRU"}
EXPERIMENTS = {
    "size": [1024, 4096, 16384],
    "block": [16, 32, 64],
    "assoc": [1, 2, 4, 8, 0],                  # 0 = fully associative
    "policy": ["LRU", "FIFO", "RANDOM"],
}
# miss_rate alone misleads: workloads have different access counts and
# write-after-read hits, so the graphs also show read miss rate and miss count
METRICS = [("miss_rate", "miss rate"), ("read_miss_rate", "read miss rate"),
           ("misses", "misses")]


def label(value):
    return "full" if value == 0 else str(value)


def run_all():
    rows = []
    for name, (_, sizes) in WORKLOADS.items():
        for n in sizes:
            trace = load_trace(os.path.join(TRACE_DIR, f"{name}_{n}.txt"))
            for setting, values in EXPERIMENTS.items():
                for value in values:
                    config = {**DEFAULT, setting: value}
                    result = simulate(trace, **config)
                    rows.append({"experiment": setting, "workload": name, "n": n, **config, **result})
            print("done:", name, n)
    return rows


def draw(fig, series, setting, title):
    """series: {line name: [result dict per value of EXPERIMENTS[setting]]}"""
    fig.clear()
    labels = [label(v) for v in EXPERIMENTS[setting]]
    axes = fig.subplots(1, len(METRICS))
    for ax, (key, name) in zip(axes, METRICS):
        values = []
        for line, results in series.items():
            values += [r[key] for r in results]
            ax.plot(labels, [r[key] for r in results], marker="o", label=line)
        ax.grid(alpha=0.3)
        ax.set_xlabel(setting)
        # log scale only helps when counts differ by more than 10x
        if key == "misses" and min(values) > 0 and max(values) / min(values) > 10:
            ax.set_yscale("log")
            name += " (log scale)"
        ax.set_title(name)
    fig.suptitle(title)
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, loc="lower center", ncol=min(len(names), 6), frameon=False)
    fig.tight_layout(rect=(0, 0.08, 1, 1))  # leave room at the bottom for the legend


if __name__ == "__main__":
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = run_all()
    with open(os.path.join(HERE, "results.csv"), "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    os.makedirs(os.path.join(HERE, "graphs"), exist_ok=True)
    for setting in EXPERIMENTS:
        series = {name: [r for r in rows if r["experiment"] == setting
                         and r["workload"] == name and r["n"] == sizes[-1]]
                  for name, (_, sizes) in WORKLOADS.items()}
        fig = plt.figure(figsize=(15, 5))
        draw(fig, series, setting, f"Effect of {setting} (larger input)")
        fig.savefig(os.path.join(HERE, "graphs", f"{setting}.png"), dpi=150)
        plt.close(fig)
