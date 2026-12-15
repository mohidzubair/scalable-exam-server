"""Connection, rate and NAT-aware limits.

Idea: a whole lab can sit behind one public IP, so per-IP limits are loose
and only apply BEFORE login. After login, limits are per session token
(one student), which is fair even behind NAT.
"""
import threading
import time
from collections import defaultdict


class TokenBucket:
    def __init__(self, rate, burst):
        self.rate, self.burst = rate, burst
        self.tokens, self.t = burst, time.monotonic()

    def allow(self, cost=1.0):
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.t) * self.rate)
        self.t = now
        if self.tokens >= cost:
            self.tokens -= cost
            return True
        return False


class Limits:
    def __init__(self, max_conns=4000, max_prelogin_per_ip=300, login_rate_per_ip=100.0,
                 login_burst_per_ip=400, max_conns_per_session=2, save_rate_per_session=2.0,
                 save_burst_per_session=10, max_inflight=3000, naive_ip_limit=False):
        self.naive = naive_ip_limit   # for comparison only: count ALL connections per IP
        self.max_conns = max_conns
        self.max_prelogin_per_ip = max_prelogin_per_ip
        self.login_rate, self.login_burst = login_rate_per_ip, login_burst_per_ip
        self.max_conns_per_session = max_conns_per_session
        self.save_rate, self.save_burst = save_rate_per_session, save_burst_per_session
        self.max_inflight = max_inflight
        self.lock = threading.Lock()
        self.conns = 0
        self.inflight = 0
        self.prelogin = defaultdict(int)
        self.login_buckets = {}
        self.session_conns = defaultdict(int)
        self.save_buckets = {}

    def on_connect(self, ip):
        with self.lock:
            if self.conns >= self.max_conns:
                return "server full"
            if self.prelogin[ip] >= self.max_prelogin_per_ip:
                return "too many unauthenticated connections from this address"
            self.conns += 1
            self.prelogin[ip] += 1
            return None

    def on_login(self, ip, token):
        """Called when LOGIN/RESUME succeeds: move the connection from the
        per-IP pre-login pool to the per-session pool."""
        with self.lock:
            if self.session_conns[token] >= self.max_conns_per_session:
                return "too many connections for this session"
            if not self.naive:
                self.prelogin[ip] -= 1
            self.session_conns[token] += 1
            return None

    def login_allowed(self, ip):
        with self.lock:
            b = self.login_buckets.get(ip)
            if b is None:
                b = self.login_buckets[ip] = TokenBucket(self.login_rate, self.login_burst)
            return b.allow()

    def save_allowed(self, token):
        with self.lock:
            b = self.save_buckets.get(token)
            if b is None:
                b = self.save_buckets[token] = TokenBucket(self.save_rate, self.save_burst)
            return b.allow()

    def on_disconnect(self, ip, token):
        with self.lock:
            self.conns -= 1
            if token is None or self.naive:
                self.prelogin[ip] -= 1
            if token is not None:
                self.session_conns[token] -= 1

    def enter(self):
        with self.lock:
            if self.inflight >= self.max_inflight:
                return False
            self.inflight += 1
            return True

    def leave(self):
        with self.lock:
            self.inflight -= 1
