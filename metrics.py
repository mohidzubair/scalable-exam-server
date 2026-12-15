"""Counters, latency samples and a 1-second JSON-lines dump usable for graphs."""
import json
import threading
import time
from collections import defaultdict


def pct(xs, p):
    if not xs:
        return None
    xs = sorted(xs)
    k = min(len(xs) - 1, max(0, int(round(p / 100 * (len(xs) - 1)))))
    return xs[k]


class Metrics:
    def __init__(self, path=None, gauges=None):
        self.lock = threading.Lock()
        self.counters = defaultdict(int)
        self.lat = defaultdict(list)       # op -> latencies in this interval (seconds)
        self.path = path
        self.gauges = gauges or {}
        if path:
            threading.Thread(target=self._dump_loop, daemon=True, name="metrics").start()

    def inc(self, name, n=1):
        with self.lock:
            self.counters[name] += n

    def observe(self, op, seconds):
        with self.lock:
            self.lat[op].append(seconds)

    def _dump_loop(self):
        with open(self.path, "a") as fh:
            while True:
                time.sleep(1.0)
                with self.lock:
                    lat, self.lat = self.lat, defaultdict(list)
                    row = {"t": time.time(), **self.counters}
                for k, fn in self.gauges.items():
                    row[k] = fn()
                for op, xs in lat.items():
                    row[op + "_n"] = len(xs)
                    row[op + "_p50_ms"] = round(pct(xs, 50) * 1000, 3)
                    row[op + "_p99_ms"] = round(pct(xs, 99) * 1000, 3)
                fh.write(json.dumps(row) + "\n")
                fh.flush()
