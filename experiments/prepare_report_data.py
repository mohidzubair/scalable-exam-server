"""Collects measured results and computes the analytical model numbers for the report."""
import glob
import json
import math
import os
import statistics as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.path.join(ROOT, "results")


def load(exp):
    p = os.path.join(RES, f"{exp}.jsonl")
    return {json.loads(l)["name"]: json.loads(l) for l in open(p)} if os.path.exists(p) else {}


def m(r, k):
    a = r["agg"][k]
    return a["mean"] if isinstance(a, dict) else None


def h(r, k):
    a = r["agg"][k]
    return a["ci95"] if isinstance(a, dict) else None


def f(x, d=1):
    if x is None:
        return "n/a"
    return f"{x:,.{d}f}"


def pm(r, k, d=1):
    return f"{f(m(r, k), d)} ± {f(h(r, k), d)}"


PREV_PATH = os.path.join(RES, "report_data.json")
PREV = json.load(open(PREV_PATH)) if os.path.exists(PREV_PATH) else {}
D = {}
E = {e: load(e) for e in ("E1", "E2", "E3", "E4", "E5", "E7", "E8")}
D["E"] = {e: {n: {k: ({"mean": v["mean"], "ci": v["ci95"]} if isinstance(v, dict) else v)
                  for k, v in r["agg"].items()} for n, r in rows.items()} for e, rows in E.items()}

# ---------- M/M/1 model vs E1 (async) ----------
e1 = E["E1"]
base = e1["async_100"]
S = m(base, "save_mean_ms")                     # measured service+network time at light load
model = []
for n in (100, 500, 1000, 2000):
    r = e1[f"async_{n}"]
    lam = n / 2 + n / 4                         # saves every 2 s + heartbeats every 4 s
    rho = m(r, "cpu_pct") / 100                 # utilisation of the single event-loop core
    pred = S * (1 - m(base, "cpu_pct") / 100) / (1 - rho)
    model.append({"n": n, "lam": lam, "rho": rho, "pred": pred, "meas": m(r, "save_mean_ms"),
                  "D_ms": 1000 * rho / lam})
D["mm1"] = model
D_ms = st.mean(x["D_ms"] for x in model[1:])
D["service_demand_ms"] = D_ms
D["max_rate"] = 1000 / D_ms
D["max_clients_real"] = (1000 / D_ms) / (1 / 30 + 1 / 20)

# ---------- group commit batch size during the deadline spike ----------
def batch(name):
    sizes = []
    for path in glob.glob(os.path.join(RES, "raw", f"E3_{name}_s*.metrics.jsonl")):
        rows = [json.loads(l) for l in open(path)]
        for a, b in zip(rows, rows[1:]):
            n = b.get("SUBMIT_n", 0)
            dc = b.get("commits", 0) - a.get("commits", 0)
            if n > 100 and dc > 0:
                sizes.append((n + b.get("SAVE_n", 0) + b.get("HEARTBEAT_n", 0) * 0) / dc)
    return st.mean(sizes) if sizes else None
D["batch_per_save"] = batch("per_save_nodelay1")
D["batch_group"] = batch("group_nodelay1")

# ---------- Little's law ----------
lam_steady = 2000 * (1 / 30 + 1 / 20)
w_steady = m(e1["async_2000"], "save_mean_ms") / 1000
lam_spike = 2000 / 5
w_spike = m(E["E3"]["group_nodelay1"], "submit_p50_ms") / 1000
inflight = []
for path in glob.glob(os.path.join(RES, "raw", "E3_group_nodelay1_s*.metrics.jsonl")):
    for l in open(path):
        r = json.loads(l)
        if r.get("SUBMIT_n", 0) > 100:
            inflight.append(r.get("inflight", 0) + r.get("store_queue", 0))
D["little"] = {"lam_steady": lam_steady, "w_steady_ms": w_steady * 1000, "L_steady": lam_steady * w_steady,
               "lam_spike": lam_spike, "w_spike_ms": w_spike * 1000, "L_spike": lam_spike * w_spike,
               "L_spike_observed": st.mean(inflight) if inflight else None, "n_samples": len(inflight)}

# ---------- SYN loss ----------
cum = [0, 1, 3, 7, 15, 31, 63]
def syn(p):
    q = 1 - (1 - p) ** 2                         # SYN or SYN-ACK lost
    exp_extra = sum((q ** k) * (1 - q) * cum[k] for k in range(len(cum)))
    return {"p": p, "q": q, "extra_ms": exp_extra * 1000, "p_over1": q, "p_over3": q * q}
D["syn"] = [syn(p) for p in (0.0, 0.001, 0.02, 0.05)]

# results/raw may be absent (it is large); keep the earlier values in that case
for k in ("batch_per_save", "batch_group"):
    if D[k] is None:
        D[k] = PREV.get(k)
if D["little"]["L_spike_observed"] is None:
    for k in ("L_spike_observed", "n_samples"):
        D["little"][k] = PREV.get("little", {}).get(k)
D["env"] = {"kernel": os.uname().release, "cpus": os.cpu_count()}
json.dump(D, open(os.path.join(RES, "report_data.json"), "w"), indent=1)
print(json.dumps({k: D[k] for k in ("mm1", "service_demand_ms", "max_rate", "max_clients_real",
                                    "batch_per_save", "batch_group", "little", "syn")}, indent=1))
