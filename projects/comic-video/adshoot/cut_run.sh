cd "$(dirname "$0")/.."; for k in C2 C3 C4 C5; do python qwen_frame.py adshoot $k 3 adshoot/frames/crop_$k.png adshoot/frames/S01.png; done; echo EXIT
