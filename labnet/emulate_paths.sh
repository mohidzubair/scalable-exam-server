#!/usr/bin/env bash
# Path profiles from Section 3.2, applied with tc on the CLIENT side of an
# isolated Docker/Mininet lab (needs root / NET_ADMIN). One veth per group.
#   campus : 100 Mbit,  2 ms, 0 %   loss
#   hostel :  10 Mbit, 15 ms, 0.1 % loss
#   mobile :   2 Mbit, 60 ms +-20 ms jitter, 2 % loss
# usage: emulate_paths.sh <dev_campus> <dev_hostel> <dev_mobile>
set -euo pipefail
shape () {   # dev rate delay jitter loss
  tc qdisc del dev "$1" root 2>/dev/null || true
  tc qdisc add dev "$1" root handle 1: htb default 10
  tc class add dev "$1" parent 1: classid 1:10 htb rate "$2"
  if [ -n "$4" ]; then
    tc qdisc add dev "$1" parent 1:10 handle 10: netem delay "$3" "$4" distribution normal loss "$5"
  else
    tc qdisc add dev "$1" parent 1:10 handle 10: netem delay "$3" loss "$5"
  fi
}
shape "$1" 100mbit 2ms  ""   0%
shape "$2" 10mbit  15ms ""   0.1%
shape "$3" 2mbit   60ms 20ms 2%
tc -s qdisc show
