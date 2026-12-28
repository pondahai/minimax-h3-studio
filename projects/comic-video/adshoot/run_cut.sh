#!/bin/bash
# Spark 上跑：剪接版六顆（Ref2VA）：H3 自己配音（h3）→ 配音版（tts，TTS 錨點）。同首幀、同 seed；C1 無台詞兩版共用。
# 已有的段會跳過。
# 用法：setsid -f bash run_cut.sh > run_cut.log 2>&1 < /dev/null；進度看 status_cut
set -u
BASE=$(cd "$(dirname "$0")" && pwd); ROOT=$(dirname "$BASE"); cd "$BASE"
. "$ROOT/wait_cool.sh"
say() { echo "$(date '+%F %T') $*" | tee -a status_cut; }
: > status_cut
[ -n "$(docker ps --format '{{.Names}}' | grep -E '^h3-|^demucs')" ] && { say "ABORT 已有 H3／Demucs 在跑"; exit 3; }
busy() { curl -s -m 3 -X POST http://127.0.0.1:7860/busy_status -H 'Content-Type: application/json' -d "{\"busy\": $1, \"reason\": \"H3（adshoot）正在運作\"}" > /dev/null 2>&1 || true; }
finish() {
  busy false
  if ! pgrep -f "[l]lama-server.*--port 8002" > /dev/null && [ -x ~/models/qwen3.6-abliterated/start.sh ]; then
    setsid -f ~/models/qwen3.6-abliterated/start.sh >> ~/models/qwen3.6-abliterated/llama-server.log 2>&1 < /dev/null; say "還原 8002"
  fi
}
trap finish EXIT
trap 'exit 130' INT TERM
busy true
q=$(curl -s -m 5 http://127.0.0.1:8188/queue 2>/dev/null | python3 -c 'import sys,json
try: q=json.load(sys.stdin); print(1 if q.get("queue_running") or q.get("queue_pending") else 0)
except Exception: print(0)')
[ "$q" = 1 ] && { say "ABORT ComfyUI 有工作在跑"; exit 4; }
docker ps --format '{{.Names}}' | grep -qx qwen-image-comfyui && { docker stop qwen-image-comfyui > /dev/null; say "停 ComfyUI"; }
pkill -f "[c]hinese_tts_server.py" && say "停 TTS"
pkill -f "[l]lama-server.*--port 8002" && say "停 8002（跑完還原）"
sleep 5
for ver in h3 tts; do
  mkdir -p out/cut_$ver
  for sd in C1:4 C2:8 C3:6 C4:9 C5:7 C6:11; do
    k=${sd%:*}; dur=${sd#*:}; r=$BASE/run/cut_$ver/$k; o=out/cut_$ver/$k.mp4
    [ -f $o ] && continue
    [ $k = C1 ] && [ $ver = tts ] && { cp out/cut_h3/C1.mp4 $o; continue; }
    mkdir -p "$r"; cp cutframes/$k.png "$r/first.png"; cp audio/*.wav "$r/"; cp prompts_cut/$ver/$k.txt "$r/prompt.txt"
    G=$(V=$ver K=$k python3 -c "import json,os;g=json.load(open('guides_cut.json'))[os.environ['K']] if os.environ['V']=='tts' else [];print(json.dumps([{'image':'/content/run/first.png','frame':0}]+g,separators=(',',':')))")
    say "$ver $k 開始"; t=$(date +%s)
    docker run --rm --name h3-adshoot --gpus all --ipc host -e PYTORCH_NO_CUDA_MEMORY_CACHING=1 -e PYTHONUNBUFFERED=1 \
      -e H3_INFERENCE_MODE=reference -e 'H3_REFERENCE_IMAGES=["/content/run/first.png"]' \
      -e 'H3_REFERENCE_AUDIOS=[]' -e 'H3_REFERENCE_VIDEOS=[]' -e "H3_GUIDES=$G" -e H3_PROMPT_FILE=/content/run/prompt.txt \
      -e H3_DURATION_SECONDS=$dur -e H3_SEED=164723 -e H3_OUTPUT_PREFIX=adshoot_cut_${ver}_$k -e H3_OUTPUT_PATH=/content/run/output.mp4 \
      -e H3_JOB_TIMEOUT_SECONDS=3600 -e H3_RESOLUTION=draft -e H3_CHARACTER_SWAP=0 -e H3_ASPECT=landscape -e H3_TEXT_ENCODER=heretic \
      -v ~/h3-bench/ComfyUI:/content/ComfyUI -v ~/h3-bench/models:/content/ComfyUI/models -v "$r":/content/run -v ~/h3-bench/bench.py:/content/bench.py:ro \
      --entrypoint sh h3-bench:latest -c 'touch /content/.h3_comfyui_setup_v1 && cd /content && python3 /content/bench.py' > "$r/bench.log" 2>&1
    rc=$?
    [ $rc = 0 ] && [ -f "$r/output.mp4" ] || { say "ABORT $ver $k 失敗 rc=$rc"; exit 1; }
    cp "$r/output.mp4" $o; say "$ver $k 完成 $(( $(date +%s) - t ))s"
    wait_cool
  done
  say "$ver 全部完成"
done
say DONE
