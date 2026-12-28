#!/bin/bash
# 配音版聲軌：不用 H3 輸出的聲音，八句原始 TTS 各調到 -18 LUFS，放回錨點秒數，加同一段雨聲；畫面沿用 cut_mix.sh 接好的。再重做並排。
set -eu
cd "$(dirname "$0")/out"
lufs() { ffmpeg -v info -i "$1" -af "apad=pad_dur=1,ebur128" -f null - 2>&1 | grep "I:" | tail -1 | awk '{print $2}'; }
in=(); f=""; m=""; n=0
for x in L1:5 L2:13 L3:19 L4:23 L5:29 L6:32 L7:35 L8:40; do   # 全片秒數＝鏡頭起點＋錨點
  p=../audio/${x%:*}.wav; in+=(-i $p); g=$(python3 -c "print(max(-20,min(20,-18-($(lufs $p)))))"); echo "$x 增益 $g"
  f+="[$n:a]aresample=48000,aformat=channel_layouts=stereo,volume=${g}dB,adelay=$((${x#*:}*1000)):all=1[a$n];"; m+="[a$n]"; n=$((n+1))
done
ffmpeg -y -v error "${in[@]}" -i rain45.wav -filter_complex "$f$m[$n:a]amix=inputs=$((n+1)):normalize=0:duration=longest,alimiter=limit=0.89:level=0,atrim=end=45[a]" -map "[a]" tts_track.wav
ffmpeg -y -v error -i adshoot_cut_tts.mp4 -i tts_track.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -movflags +faststart t.mp4 && mv t.mp4 adshoot_cut_tts.mp4
ffmpeg -y -v error -i cut_compare_h3voice.mp4 -i adshoot_cut_tts.mp4 -map 0:v -map 1:a -c copy -movflags +faststart cut_compare_ttsvoice.mp4
ffmpeg -y -v error -i adshoot_cut_tts.mp4 -vn -ac 1 -ar 16000 cut_tts/final_tts.wav
for v in h3 tts; do echo "$v $(ffmpeg -v info -i adshoot_cut_$v.mp4 -af ebur128 -f null - 2>&1 | grep 'I:' | tail -1)"; echo "  dB:" $(ffmpeg -v info -i cut_$v/final_$v.wav -af "asetnsamples=16000,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level" -f null - 2>&1 | grep -oE "RMS_level=-?[0-9]+" | cut -d= -f2); done
