#!/bin/bash
# Spark 上跑：首幀模式（fl）4 段 → 資產模式（ref）4 段，各接成 45 秒。同首幀、同配音錨點、同 seed。
# 每段留 0～dur*24-1 幀，第 dur*24 幀（或最後一幀）交給下一段當第 0 幀，接縫不重複。已有的段會跳過。
# 用法：setsid -f bash run_modes.sh > run_modes.log 2>&1 < /dev/null；進度看 status
set -u
BASE=$(cd "$(dirname "$0")" && pwd); ROOT=$(dirname "$BASE"); cd "$BASE"
. "$ROOT/wait_cool.sh"
say() { echo "$(date '+%F %T') $*" | tee -a status; }
: > status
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
for mode in fl ref; do
  mkdir -p out/$mode; prev=$BASE/S01.png; : > out/$mode/list.txt
  for sd in S01:12 S02:11 S03:11 S04:11; do
    sid=${sd%:*}; dur=${sd#*:}; r=$BASE/run/$mode/$sid; mkdir -p "$r"
    if [ ! -f out/$mode/$sid.mp4 ]; then
      cp "$prev" "$r/first.png"; cp S01.png "$r/anchor.png"; cp audio/*.wav "$r/"
      if [ $mode = fl ]; then
        cp prompts_fl/$sid.txt "$r/prompt.txt"
        G=$(python3 -c "import json;print(json.dumps(json.load(open('guides.json'))['$sid'],separators=(',',':')))")
        M=(-e H3_INFERENCE_MODE=first_frame -e H3_INPUT_IMAGE=/content/run/first.png -e H3_FIRST_FRAME_FIT=crop)
      else
        cp prompts/$sid.txt "$r/prompt.txt"
        G=$(python3 -c "import json;print(json.dumps([{'image':'/content/run/first.png','frame':0}]+json.load(open('guides.json'))['$sid'],separators=(',',':')))")
        M=(-e H3_INFERENCE_MODE=reference -e 'H3_REFERENCE_IMAGES=["/content/run/anchor.png"]')
      fi
      say "$mode $sid 開始"; t=$(date +%s)
      docker run --rm --name h3-adshoot --gpus all --ipc host -e PYTORCH_NO_CUDA_MEMORY_CACHING=1 -e PYTHONUNBUFFERED=1 "${M[@]}" \
        -e 'H3_REFERENCE_AUDIOS=[]' -e 'H3_REFERENCE_VIDEOS=[]' -e "H3_GUIDES=$G" -e H3_PROMPT_FILE=/content/run/prompt.txt \
        -e H3_DURATION_SECONDS=$dur -e H3_SEED=164723 -e H3_OUTPUT_PREFIX=adshoot_${mode}_$sid -e H3_OUTPUT_PATH=/content/run/output.mp4 \
        -e H3_JOB_TIMEOUT_SECONDS=3600 -e H3_RESOLUTION=draft -e H3_CHARACTER_SWAP=0 -e H3_ASPECT=landscape -e H3_TEXT_ENCODER=heretic \
        -v ~/h3-bench/ComfyUI:/content/ComfyUI -v ~/h3-bench/models:/content/ComfyUI/models -v "$r":/content/run -v ~/h3-bench/bench.py:/content/bench.py:ro \
        --entrypoint sh h3-bench:latest -c 'touch /content/.h3_comfyui_setup_v1 && cd /content && python3 /content/bench.py' > "$r/bench.log" 2>&1
      rc=$?
      [ $rc = 0 ] && [ -f "$r/output.mp4" ] || { say "ABORT $mode $sid 失敗 rc=$rc"; exit 1; }
      cp "$r/output.mp4" out/$mode/$sid.mp4; say "$mode $sid 完成 $(( $(date +%s) - t ))s"
      wait_cool
    fi
    n=$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames -of csv=p=0 out/$mode/$sid.mp4 | tr -d ',')
    k=$((dur * 24)); [ $k -gt $((n - 1)) ] && k=$((n - 1))
    ffmpeg -y -v error -i out/$mode/$sid.mp4 -vf "select=eq(n\,$k)" -frames:v 1 out/$mode/${sid}_next.png || { say "ABORT 取末幀失敗"; exit 1; }
    s=$(python3 -c "print($k/24)")
    ffmpeg -y -v error -i out/$mode/$sid.mp4 -vf "trim=end_frame=$k,setpts=PTS-STARTPTS" -af "apad,atrim=end=$s,asetpts=PTS-STARTPTS" -r 24 -c:v libx264 -crf 14 -pix_fmt yuv420p -c:a pcm_s16le out/$mode/${sid}_t.mkv
    echo "file '${sid}_t.mkv'" >> out/$mode/list.txt; say "$mode $sid 共 $n 幀，取 $k"
    prev=$BASE/out/$mode/${sid}_next.png
  done
  ffmpeg -y -v error -f concat -safe 0 -i out/$mode/list.txt -c:v libx264 -crf 17 -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart out/adshoot_$mode.mp4 && say "$mode 接片完成"
done
say DONE
