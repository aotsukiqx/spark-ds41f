#!/usr/bin/env python3
"""memwatch.py OUT.csv [INTERVAL] : every INTERVAL seconds (default 30) append a row of each node's MemAvailable (GiB)
and GPU temperature (C) until ~/rt1201a/memwatch.stop exists; ^C ends it too. Nodes: the head locally, the three
workers over ssh. The build and the suites run under the bench's own guards (5/3 GiB); this is the record."""
import os, subprocess, sys, time, datetime
out = sys.argv[1]; interval = float(sys.argv[2]) if len(sys.argv) > 2 else 30
stop = os.path.expanduser("~/rt1201a/memwatch.stop")
hosts = [("spark-eb1a", "127.0.0.1"), ("spark-141e", "192.168.2.20"), ("spark-a89f", "192.168.2.21"), ("spark-2fe7", "192.168.2.22")]
def read(host):
    cmd = "awk '/MemAvailable/{print $2/1048576}' /proc/meminfo; printf ' '; nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits | head -1"
    if host == "127.0.0.1":
        r = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    else:
        r = subprocess.run(["ssh", "-n", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", host, cmd], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.stdout.strip().replace("\n", " ")
new = not os.path.exists(out)
f = open(out, "a")
if new:
    f.write("utc,node,memavail_gib,gpu_c\n")
while not os.path.exists(stop):
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for name, host in hosts:
        try:
            v = read(host).split()
            f.write(f"{now},{name},{v[0] if v else ''},{v[1] if len(v) > 1 else ''}\n")
        except Exception as e:
            f.write(f"{now},{name},,{type(e).__name__}\n")
    f.flush(); time.sleep(interval)
f.write(f"{datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')},end,,\n"); f.close()
