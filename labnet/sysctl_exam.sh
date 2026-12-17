#!/usr/bin/env bash
# Recommended kernel settings for the exam server (run as root on the server only).
set -euo pipefail
sysctl -w net.core.somaxconn=4096            # accept-queue cap for listen()
sysctl -w net.ipv4.tcp_max_syn_backlog=4096  # SYN_RECV (half-open) queue
sysctl -w net.ipv4.tcp_syncookies=1          # fall back to SYN cookies only when the SYN queue is full
sysctl -w net.ipv4.tcp_synack_retries=3      # give up on spoofed half-open entries sooner (default 5)
sysctl -w net.ipv4.ip_local_port_range="15000 65000"   # for the load generator hosts
sysctl -w fs.file-max=200000
# per-process: ulimit -n 20000 before starting the server
