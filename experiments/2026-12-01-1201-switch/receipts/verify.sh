#!/bin/sh
# post-switch verification: four nodes' image, env, tier line, binds; head health and doctor --live
R=$HOME/rt1201c; cd ~/nvmodels/spark-ds41f || exit 97
{
date -u +%FT%TZ
for n in spark-141e spark-a89f spark-2fe7; do
  ssh -n $n 'echo "== $(hostname) $(git -C ~/nvmodels/spark-ds41f rev-parse --short HEAD) dirty=$(git -C ~/nvmodels/spark-ds41f status --porcelain | wc -l)"; docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}}"; docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -E "PREFILL_CHUNK_TIER|DEV_MODE"; docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "mounts {{len .Mounts}}"; docker logs spark-ds41f 2>&1 | grep -m1 "8192-token tier" | cut -c1-220; docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"' </dev/null
done
echo "== spark-eb1a $(git rev-parse --short HEAD) dirty=$(git status --porcelain | wc -l)"
docker inspect spark-ds41f --format "image {{.Config.Image}} {{.Image}}"
docker inspect spark-ds41f --format "{{range .Config.Env}}{{println .}}{{end}}" | grep -E "PREFILL_CHUNK_TIER|DEV_MODE"
docker inspect spark-ds41f --format "bind {{range .HostConfig.Binds}}{{.}} {{end}}"; docker inspect spark-ds41f --format "mounts {{len .Mounts}}"
docker logs spark-ds41f 2>&1 | grep -m1 "8192-token tier" | cut -c1-220
docker ps --format "ps {{.Names}} {{.Image}} {{.Status}}"
echo "== health"; curl -s -o /dev/null -w "health %{http_code}\n" localhost:8000/health; curl -s -o /dev/null -w "models %{http_code}\n" localhost:8000/v1/models; curl -s localhost:8000/v1/models | head -c 200; echo
echo "== doctor --live"; ./bin/spark --cluster-config config/cluster.json doctor --live </dev/null; echo "doctor rc=$?"
} > "$R/5-verify.txt" 2>&1
cat "$R/5-verify.txt"
