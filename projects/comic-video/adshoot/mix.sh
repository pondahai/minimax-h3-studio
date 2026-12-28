#!/bin/bash
# 兩支草稿混入同一段雨聲（台詞 -18 LUFS、雨聲 -36 LUFS）→ *_rain.mp4，再做左右並排版（左首幀、右資產）
set -eu
cd "$(dirname "$0")/out"
lufs() { ffmpeg -v info -i "$1" -af ebur128 -f null - 2>&1 | grep "I:" | tail -1 | awk '{print $2}'; }
g=$(python3 -c "print(-36-($(lufs rain.wav)))")
ffmpeg -y -v error -i rain.wav -i rain.wav -i rain.wav -i rain.wav -i rain.wav -filter_complex "[0][1]acrossfade=d=1.5[a];[a][2]acrossfade=d=1.5[b];[b][3]acrossfade=d=1.5[c];[c][4]acrossfade=d=1.5,atrim=end=45,volume=${g}dB,afade=t=in:d=0.3,afade=t=out:st=44:d=1" -ar 48000 -ac 2 rain45.wav
for m in fl ref; do
  v=$(python3 -c "print(-18-($(lufs adshoot_$m.mp4)))")
  ffmpeg -y -v error -i adshoot_$m.mp4 -i rain45.wav -filter_complex "[0:a]volume=${v}dB,aresample=48000,aformat=channel_layouts=stereo[d];[d][1:a]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.89:level=0[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -movflags +faststart adshoot_${m}_rain.mp4
  echo "$m 台詞增益 $v 雨聲增益 $g 成品 $(lufs adshoot_${m}_rain.mp4) LUFS"
  ffmpeg -v info -ss 30.2 -t 3.5 -i adshoot_${m}_rain.mp4 -af volumedetect -f null - 2>&1 | grep -E "mean_volume"
done
ffmpeg -y -v error -i adshoot_fl_rain.mp4 -i adshoot_ref_rain.mp4 -filter_complex "[0:v][1:v]hstack[v]" -map "[v]" -map 0:a -c:v libx264 -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart adshoot_compare.mp4
for f in adshoot_fl_rain adshoot_ref_rain adshoot_compare; do ffprobe -v error -show_entries format=duration,size -of csv=p=0 $f.mp4; done
ffmpeg -y -v error -i rain.wav -ac 1 -ar 16000 rain16.wav
