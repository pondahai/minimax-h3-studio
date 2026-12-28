#!/bin/bash
# 等 run_modes.sh 結束後，生成 12 秒純雨聲（文生影片，只取聲音）→ out/rain.wav；跑完還原 8002
set -u
cd "$(dirname "$0")"
while pgrep -f "[r]un_modes.sh" > /dev/null; do sleep 5; done
say() { echo "$(date '+%F %T') $*" | tee -a status; }
grep -q '^.* DONE$' status || { say "雨聲略過：run_modes 沒有 DONE"; exit 1; }
docker ps --format '{{.Names}}' | grep -qE '^h3-|^demucs' && { say "雨聲 ABORT：H3 忙碌"; exit 3; }
finish() { pgrep -f "[l]lama-server.*--port 8002" > /dev/null || { setsid -f ~/models/qwen3.6-abliterated/start.sh >> ~/models/qwen3.6-abliterated/llama-server.log 2>&1 < /dev/null; say "雨聲後還原 8002"; }; }
trap finish EXIT
pkill -f "[l]lama-server.*--port 8002"; sleep 5
mkdir -p run/rain; cp prompts/rain.txt run/rain/prompt.txt; say "rain 開始"
docker run --rm --name h3-adshoot --gpus all --ipc host -e PYTORCH_NO_CUDA_MEMORY_CACHING=1 -e PYTHONUNBUFFERED=1 -e H3_INFERENCE_MODE=first_frame -e H3_T2VA=1 \
  -e 'H3_REFERENCE_AUDIOS=[]' -e 'H3_REFERENCE_VIDEOS=[]' -e H3_PROMPT_FILE=/content/run/prompt.txt -e H3_DURATION_SECONDS=12 -e H3_SEED=164723 \
  -e H3_OUTPUT_PREFIX=adshoot_rain -e H3_OUTPUT_PATH=/content/run/output.mp4 -e H3_JOB_TIMEOUT_SECONDS=1800 -e H3_RESOLUTION=draft -e H3_CHARACTER_SWAP=0 -e H3_ASPECT=landscape -e H3_TEXT_ENCODER=heretic \
  -v ~/h3-bench/ComfyUI:/content/ComfyUI -v ~/h3-bench/models:/content/ComfyUI/models -v "$PWD/run/rain":/content/run -v ~/h3-bench/bench.py:/content/bench.py:ro \
  --entrypoint sh h3-bench:latest -c 'touch /content/.h3_comfyui_setup_v1 && cd /content && python3 /content/bench.py' > run/rain/bench.log 2>&1 \
  && ffmpeg -y -v error -i run/rain/output.mp4 -vn -ac 2 out/rain.wav && say "RAIN 完成" || say "RAIN ABORT 失敗"
