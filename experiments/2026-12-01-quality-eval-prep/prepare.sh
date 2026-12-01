#!/usr/bin/env bash
# Build every input the quality evals need, on a CPU with network, under one work directory.
# Idempotent: every step checks its artifact's hash and skips work that is already done.
# Nothing here starts, stops or touches the serving cluster.
#
#   WORK=.work/quality-eval-prep experiments/2026-12-01-quality-eval-prep/prepare.sh [--ruler-pilot] [--accept-corpus-drift]
#
# --ruler-pilot also regenerates and freezes the 52-case RULER pilot (about 15 minutes on a
# laptop); the screen the runbook uses needs it. --accept-corpus-drift lets step 6 keep today's
# essay corpus when it no longer hashes to the lock (it did not on 2026-12-01: four
# paulgraham.com essays were edited); the cases are then frozen as their own set under
# $WORK/sets/ and the committed set files stay as they are.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
WORK=${WORK:-$ROOT/.work/quality-eval-prep}
HERE=$ROOT/experiments/2026-12-01-quality-eval-prep
ANSWER=$ROOT/experiments/2026-11-05-answer-quality
CONTEXT=$ROOT/experiments/2026-11-05-context-quality
LB=$WORK/datasets/longbench-v2/ac35867b9c9436dc81c4c7535fe640ba7cf47877/policy-65536-v1
EP=$WORK/datasets/evalplus/v0.1.10
RU=$WORK/datasets/ruler/db43f92ff634bbce1c33d1fb15858aec4bba509a/policy-65536-v1/pilot
RECEIPTS=${RECEIPTS:-$WORK/receipts}
mkdir -p "$WORK/datasets" "$RECEIPTS"
log() { printf '%s %s\n' "$(date -u +%H:%M:%S)" "$*"; }

# 1. A uv that knows Python 3.12.16 (the interpreter ruler.lock.json pins); the system one may be older.
if ! command -v uv >/dev/null || ! uv python find 3.12.16 >/dev/null 2>&1; then
  if [ ! -x "$WORK/bin/uv" ]; then
    log "installing a scoped uv into $WORK/bin"
    curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$WORK/bin" UV_NO_MODIFY_PATH=1 sh >/dev/null
  fi
  export PATH="$WORK/bin:$PATH"
fi
uv python install 3.12.16 >/dev/null
PY=$WORK/venv-ruler/bin/python
if [ ! -x "$PY" ]; then
  log "venv-ruler: Python 3.12.16 + requirements/ruler-generation.txt"
  uv venv -q "$WORK/venv-ruler" --python 3.12.16
  # The lock's hashes were resolved on macOS; on Linux the same versions install by pin.
  uv pip install -q --python "$PY" --require-hashes -r "$ROOT/requirements/ruler-generation.txt" 2>/dev/null \
    || uv pip install -q --python "$PY" -r <(sed '/--hash/d; s/ *\\$//' "$ROOT/requirements/ruler-generation.txt")
fi
uv pip freeze --python "$PY" > "$RECEIPTS/venv-ruler.freeze.txt"

# 2. tool-eval-bench at the commit 1107 ran (3.0.1.dev10+g1cd7309e5, 104 scenarios), its own venv.
TEB=$WORK/tool-eval-bench
if [ ! -d "$TEB/.git" ]; then
  log "cloning SeraphimSerapis/tool-eval-bench at 1cd7309e5bf0"
  git clone -q --filter=blob:none --no-checkout https://github.com/SeraphimSerapis/tool-eval-bench.git "$TEB"
  git -C "$TEB" checkout -q 1cd7309e5bf0fe4c86b6546b23f582e4c4ba29c6
fi
[ "$(git -C "$TEB" rev-parse HEAD)" = 1cd7309e5bf0fe4c86b6546b23f582e4c4ba29c6 ] || { echo "tool-eval-bench is not at 1cd7309e5" >&2; exit 1; }
if [ ! -x "$TEB/.venv/bin/tool-eval-bench" ]; then
  log "venv for tool-eval-bench: Python 3.13 + pinned deps"
  uv venv -q "$TEB/.venv" --python 3.13
  uv pip install -q --python "$TEB/.venv/bin/python" -r "$HERE/requirements-tool-eval-bench.txt"
  uv pip install -q --python "$TEB/.venv/bin/python" --no-deps -e "$TEB"
fi
"$TEB/.venv/bin/tool-eval-bench" --version | tee "$RECEIPTS/tool-eval-bench.version.txt"

# 3. NVIDIA/RULER at the locked revision, and the model tokenizer its generators tokenise with.
#    RULER keeps its *.json on Git LFS; the word generators read english_words.json from the
#    checkout, so git-lfs is required and the one file is pulled by its pointer's hash.
if [ ! -d "$WORK/ruler/.git" ]; then
  log "cloning NVIDIA/RULER at db43f92f"
  git clone -q --filter=blob:none --no-checkout https://github.com/NVIDIA/RULER.git "$WORK/ruler"
  git -C "$WORK/ruler" checkout -q db43f92ff634bbce1c33d1fb15858aec4bba509a
fi
command -v git-lfs >/dev/null || { echo "git-lfs is required: RULER's english_words.json is on Git LFS" >&2; exit 1; }
if ! git -C "$WORK/ruler" lfs env >/dev/null 2>&1; then git -C "$WORK/ruler" lfs install --local >/dev/null; fi
git -C "$WORK/ruler" lfs pull --include=scripts/data/synthetic/json/english_words.json >/dev/null
[ "$(shasum -a 256 "$WORK/ruler/scripts/data/synthetic/json/english_words.json" | cut -c1-64)" = affcd6d45fdf3cc843d585c99c97ad615094e760e6c4756b654bab6c73bc2eca ] \
  || { echo "english_words.json does not match its LFS pointer" >&2; exit 1; }
for file in tokenizer.json tokenizer_config.json config.json; do
  if [ ! -f "$WORK/tokenizer/$file" ]; then
    log "tokenizer $file from deepseek-ai/DeepSeek-V4.1-Flash-1017@1bae0e10"
    mkdir -p "$WORK/tokenizer"
    curl -sS -L -m 600 --retry 5 -o "$WORK/tokenizer/$file" \
      "https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017/resolve/1bae0e1088993b9b82de08f59de5be5a34e42170/$file"
  fi
done
"$PY" - "$WORK" "$CONTEXT/ruler.lock.json" <<'EOF'
import hashlib, json, sys
from pathlib import Path
lock = json.loads(Path(sys.argv[2]).read_text())['tokenizer']['files']
for name, want in lock.items():
    data = (Path(sys.argv[1]) / 'tokenizer' / name).read_bytes()
    assert len(data) == want['bytes'] and hashlib.sha256(data).hexdigest() == want['sha256'], name
print('tokenizer files match ruler.lock.json')
EOF

# 4. LongBench v2: the dataset and the pinned official prompt and extractor, then the frozen selection.
#    huggingface.co resets connections now and then; the same canonical URL is retried.
if [ ! -f "$LB/selection.json" ]; then
  mkdir -p "$LB"
  for attempt in 1 2 3 4 5 6; do
    log "LongBench v2 download (attempt $attempt)"
    python3 "$ANSWER/prepare.py" download --cache "$LB" && break
    sleep 5
  done
  log "LongBench v2 catalog (tokenising 503 documents)"
  "$PY" "$ANSWER/prepare.py" catalog --cache "$LB" --tokenizer "$WORK/tokenizer/tokenizer.json" > "$RECEIPTS/longbench-catalog.json"
  "$PY" "$ANSWER/prepare.py" export --cache "$LB" | tee "$RECEIPTS/longbench-export.json"
fi
"$PY" - "$LB" "$ANSWER/sources.lock.json" <<'EOF'
import hashlib, json, sys
from pathlib import Path
cache, lock = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())
digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert digest(cache / 'selection.json') == lock['selection_sha256'], 'selection differs from the lock'
selection = json.loads((cache / 'selection.json').read_text())
for split in ('pilot', 'heldout'):
    assert digest(cache / (split + '-requests.jsonl')) == selection['artifact_sha256'][split + '-requests.jsonl']
print('LongBench v2 selection and request files match the lock: %d pilot, %d heldout' % (len(selection['pilot']), len(selection['heldout'])))
EOF

# 5. EvalPlus v0.1.10: dataset, official checker source, the 164 frozen prompts.
if [ ! -f "$EP/requests.jsonl" ]; then
  log "EvalPlus prepare"
  python3 "$ANSWER/code_quality.py" prepare --cache "$EP" | tee "$RECEIPTS/evalplus-prepare.json"
fi

# 6. RULER inputs (SQuAD, HotpotQA, NLTK, the essay corpus), then the pilot cases.
PILOT=0; DRIFT=
for flag in "$@"; do
  case "$flag" in
    --ruler-pilot) PILOT=1 ;;
    --accept-corpus-drift) DRIFT=--accept-corpus-drift ;;
    *) echo "unknown flag $flag" >&2; exit 2 ;;
  esac
done
if [ ! -f "$WORK/assets/inputs/PaulGrahamEssays.json" ]; then
  log "RULER assets"
  "$PY" "$HERE/fetch_ruler_assets.py" --assets "$WORK/assets" --source "$WORK/ruler" --receipt "$RECEIPTS/ruler-assets.json" $DRIFT
fi
if [ "$PILOT" = 1 ] && [ ! -f "$RU/evaluation.json" ]; then
  log "RULER pilot generation (52 cases) and freeze"
  mkdir -p "$(dirname "$RU")" "$WORK/sets"
  "$PY" "$CONTEXT/prepare.py" --source "$WORK/ruler" --tokenizer "$WORK/tokenizer" --assets "$WORK/assets" --out "$RU" --split pilot $DRIFT
  rm -f "$WORK/ruler-pilot.set.json"
  "$PY" "$CONTEXT/freeze.py" --source "$WORK/ruler" --cache "$RU" --split pilot --out "$WORK/ruler-pilot.set.json" $DRIFT
  if cmp -s "$WORK/ruler-pilot.set.json" "$CONTEXT/pilot.set.json"; then
    log "regenerated pilot matches the committed pilot.set.json: run evaluate.py with the committed sets"
  else
    log "regenerated pilot differs from the committed pilot.set.json (corpus drift): freezing its own screen"
    cp "$WORK/ruler-pilot.set.json" "$WORK/sets/pilot.set.json"
    rm -f "$WORK/sets/screen.set.json"
    "$PY" "$HERE/freeze_screen.py" --cache "$RU" --from-screen "$CONTEXT/screen.set.json" --out "$WORK/sets/screen.set.json" >/dev/null
    log "run evaluate.py with --set-dir $WORK/sets"
  fi
fi
