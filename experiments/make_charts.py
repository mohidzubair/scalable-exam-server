"""Turns results/*.jsonl into PNG charts (mean with 95 % confidence interval)."""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")
OUT = os.path.join(RES, "charts")
os.makedirs(OUT, exist_ok=True)
C1, C2, C3 = "#2a6f97", "#e07a1f", "#6a8d3a"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})


def load(exp):
    p = os.path.join(RES, f"{exp}.jsonl")
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []


def mv(r, k):
    a = r["agg"][k]
    return (a["mean"], a["ci95"]) if isinstance(a, dict) else (None, 0)


def e1():
    rows = load("E1")
    if not rows:
        return
    fig, ax = plt.subplots(1, 3, figsize=(11, 3.2))
    for model, col in (("threaded", C1), ("async", C2)):
        rs = sorted([r for r in rows if r["model"] == model], key=lambda r: int(r["name"].split("_")[1]))
        n = [int(r["name"].split("_")[1]) for r in rs]
        for i, (k, lab) in enumerate((("save_p99_ms", "SAVE p99 (ms)"), ("cpu_pct", "Server CPU (%)"),
                                      ("rss_peak_mb", "Server memory RSS (MB)"))):
            m = [mv(r, k)[0] for r in rs]
            e = [mv(r, k)[1] for r in rs]
            ax[i].errorbar(n, m, yerr=e, marker="o", color=col, capsize=3,
                           label="V1 thread-per-conn" if model == "threaded" else "V3 asyncio")
            ax[i].set_xlabel("clients")
            ax[i].set_title(lab)
    ax[0].legend(frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "e1.png"), dpi=160)


def bars(exp, key, title, fname, labels=None, color=C1):
    rows = load(exp)
    if not rows:
        return
    names = [r["name"] for r in rows]
    m = [mv(r, key)[0] or 0 for r in rows]
    e = [mv(r, key)[1] for r in rows]
    fig, ax = plt.subplots(figsize=(7, 3.0))
    ax.bar(range(len(m)), m, yerr=e, color=color, capsize=3)
    ax.set_xticks(range(len(m)))
    ax.set_xticklabels(labels or names, fontsize=8)
    ax.set_title(title)
    for i, v in enumerate(m):
        ax.text(i, v, f"{v:.0f}" if v >= 10 else f"{v:.2f}", ha="center", va="bottom", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, fname), dpi=160)


if __name__ == "__main__":
    e1()
    lab2 = ["backlog 4096\n60 s", "4096\n10 s", "128\n10 s", "4096\n1 s", "128\n1 s", "16\n1 s"]
    bars("E2", "login_p95_ms", "E2: login latency p95 (ms), 2,000 logins", "e2.png", lab2)
    bars("E3", "submit_max_ms", "E3: slowest SUBMIT ACK (ms), 2,000 submits in 5 s", "e3.png",
         ["per-save flush", "group commit", "group commit +\nsplit writes, no NODELAY"], C2)
    bars("E4", "tw_client_peak", "E4: TIME_WAIT sockets on the client side (peak)", "e4c.png",
         ["persistent", "per-request\nclient closes", "per-request\nserver closes"], C3)
    bars("E8", "save_mean_ms", "E8: mean SAVE round trip (ms)", "e8.png",
         ["one write\nNODELAY off", "split writes\nNODELAY off", "split writes\nNODELAY on"], C1)
    print("charts written to", OUT)
