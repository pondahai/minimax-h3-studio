#!/bin/bash
# 剪接版混音：逐顆把台詞調到 -18 LUFS、接成 45 秒、混同一段雨聲（rain45.wav，-36 LUFS）→ out/adshoot_cut_{h3,tts}.mp4；再做兩支並排（左 h3 右 tts）
# 配音版的畫外音（L4 在 C4 第 5 秒、L6 在 C5 第 5 秒）在這裡疊上，該時段 H3 自己的聲音靜音。
set -eu
cd "$(dirname "$0")/out"
lufs() { ffmpeg -v info -i "$1" -af ebur128 -f null - 2>&1 | grep "I:" | tail -1 | awk '{print $2}'; }
gain() { python3 -c "print(max(-20,min(20,-18-($(lufs "$1")))))"; }
for ver in h3 tts; do
  d=cut_$ver; : > $d/list.txt
  for sd in C1:4 C2:8 C3:6 C4:9 C5:7 C6:11; do
    k=${sd%:*}; dur=${sd#*:}; g=0; [ $k = C1 ] || g=$(gain $d/$k.mp4); mute=""; ov=""; off=""
    if [ $ver = tts ]; then case $k in C4) ov=../audio/L4.wav; off=5;; C5) ov=../audio/L6.wav; off=5;; esac; fi
    base="aresample=48000,aformat=channel_layouts=stereo,volume=${g}dB"
    if [ -n "$ov" ]; then
      ffmpeg -y -v error -i $d/$k.mp4 -i $ov -filter_complex "[0:v]trim=end_frame=$((dur*24)),setpts=PTS-STARTPTS[v];[0:a]$base,volume=0:enable='gte(t,$off)'[a0];[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=$(gain $ov)dB,adelay=$((off*1000)):all=1[a1];[a0][a1]amix=inputs=2:normalize=0:duration=longest,apad,atrim=end=$dur[a]" -map "[v]" -map "[a]" -r 24 -c:v libx264 -crf 14 -pix_fmt yuv420p -c:a pcm_s16le $d/${k}_t.mkv
    else
      ffmpeg -y -v error -i $d/$k.mp4 -filter_complex "[0:v]trim=end_frame=$((dur*24)),setpts=PTS-STARTPTS[v];[0:a]$base,apad,atrim=end=$dur[a]" -map "[v]" -map "[a]" -r 24 -c:v libx264 -crf 14 -pix_fmt yuv420p -c:a pcm_s16le $d/${k}_t.mkv
    fi
    echo "file '${k}_t.mkv'" >> $d/list.txt; echo "$ver $k 增益 $g"
  done
  ffmpeg -y -v error -f concat -safe 0 -i $d/list.txt -i rain45.wav -filter_complex "[0:a][1:a]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.89:level=0[a]" -map 0:v -map "[a]" -c:v libx264 -crf 17 -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart adshoot_cut_$ver.mp4
  echo "$ver 成品 $(lufs adshoot_cut_$ver.mp4) LUFS $(ffprobe -v error -show_entries format=duration -of csv=p=0 adshoot_cut_$ver.mp4)s"
  ffmpeg -y -v error -i adshoot_cut_$ver.mp4 -vn -ac 1 -ar 16000 cut_$ver/final_$ver.wav
done
ffmpeg -y -v error -i adshoot_cut_h3.mp4 -i adshoot_cut_tts.mp4 -filter_complex "[0:v][1:v]hstack[v]" -map "[v]" -map 0:a -c:v libx264 -crf 18 -pix_fmt yuv420p -c:a copy -movflags +faststart cut_compare_h3voice.mp4
ffmpeg -y -v error -i cut_compare_h3voice.mp4 -i adshoot_cut_tts.mp4 -map 0:v -map 1:a -c copy -movflags +faststart cut_compare_ttsvoice.mp4
