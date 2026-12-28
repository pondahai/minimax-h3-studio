"""可疑句各重配 3 版 → audio/retakes/。用法：python adshoot/retake.py"""
import json, sys
from pathlib import Path
D = Path(__file__).parent
sys.path.insert(0, str(D.parent))
import tts
cfg = json.loads((D / "config.json").read_text(encoding="utf-8"))
out = D / "audio/retakes"; out.mkdir(exist_ok=True)
# 只改送 TTS 的字：欸→诶（同音，較常見的寫法）；备→倍（同音去聲）
J = [("S01_01_製片", "降雨機率六成……後天到底拍不拍？明天下午通告一定要發誒。"), ("S01_07_製作助理", "那……我要不要先印兩版？晴天一版、雨倍一版？")]
for name, text in J:
    who = name.split("_")[2]
    for v in (1, 2, 3):
        r = tts.clone(cfg, who, text, D / f"audio/ref_{who}.wav")
        tts.fetch(r["url"], out / f"{name}_v{v}.wav"); print(name, v, r["audio_sec"], flush=True)
