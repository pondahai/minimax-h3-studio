#!/bin/bash
# 用法：bash cut_check.sh <h3|tts>：每秒一格總覽、跳鏡偵測、16k 音檔、每 0.5 秒音量
cd "$(dirname "$0")/out/cut_$1"; rm -f f_*.jpg
for k in C1 C2 C3 C4 C5 C6; do
  ffmpeg -y -v error -i $k.mp4 -vf "fps=1,scale=300:-1,drawtext=text=$k:fontsize=22:fontcolor=yellow:x=4:y=4" -q:v 3 f_${k}_%02d.jpg
  ffmpeg -y -v error -i $k.mp4 -vn -ac 1 -ar 16000 $1_$k.wav
  echo "$k 跳鏡:" $(ffmpeg -v info -i $k.mp4 -vf "select=gt(scene\,0.2),metadata=print" -an -f null - 2>&1 | grep -oE "pts_time:[0-9.]+")
  echo "  dB:" $(ffmpeg -v info -i $1_$k.wav -af "asetnsamples=8000,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level" -f null - 2>&1 | grep -oE "RMS_level=-?[0-9]+" | cut -d= -f2)
done
ffmpeg -y -v error -pattern_type glob -i 'f_*.jpg' -vf tile=8x7 -frames:v 1 all.jpg
