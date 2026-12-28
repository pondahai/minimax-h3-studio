"""四個角色各 3 個聲音候選 → audio/candidates/。用法：python adshoot/voices.py"""
import json, sys
from pathlib import Path
D = Path(__file__).parent
sys.path.insert(0, str(D.parent))
import tts
C = {
 "製片": ("降雨機率六成……後天到底拍不拍？明天下午通告一定要發欸。", [
   "三十多歲的台灣男生，台灣華語口音，聲音偏低、疲憊苦惱，像在自言自語，日常說話不像配音",
   "三十五歲左右的台灣男性上班族，台灣國語腔調，中音，有點焦急、語速稍快，自然口語",
   "三十多歲的台灣男生，台灣華語口音，聲音乾淨略帶沙啞，無奈、壓著情緒說話"]),
 "製作助理": ("那……我要不要先印兩版？晴天一版、雨備一版？", [
   "二十多歲的台灣年輕女生，台灣華語口音，聲音輕柔、猶豫不確定，自然口語",
   "二十三歲的台灣女生，台灣國語腔調，聲音清亮、有點呆呆的茫然，日常說話",
   "二十多歲的台灣女生，台灣華語口音，音調中等、小心翼翼，語速偏慢"]),
 "導演": ("這場一定要有太陽，陰天就不是這支片了。", [
   "五十多歲的台灣男性，台灣華語口音，聲音低沉沙啞、固執堅定，自然口語",
   "五十五歲的台灣男導演，台灣國語腔調，聲音渾厚、語氣急切不耐煩",
   "五十多歲的台灣男性，台灣華語口音，中低音，語速慢、斬釘截鐵，帶點文人氣"]),
 "攝影師": ("光的部分我盡量撐，你們怎麼決定我都配合。", [
   "五十多歲的台灣男性，台灣國語腔調，聲音溫厚放鬆、慢條斯理，像老師傅聊天",
   "五十多歲的台灣男性，台灣華語口音，聲音粗獷帶笑意、隨和，日常說話",
   "五十多歲的台灣大叔，台灣國語腔調，聲音略帶菸嗓、懶洋洋、很輕鬆"]),
}
out = D / "audio/candidates"
meta = {}
html = ["<meta charset=utf-8><title>會議室 聲音候選</title><body style='font-family:sans-serif;max-width:720px;margin:auto;padding:16px'><h1>聲音候選（每個角色挑一個）</h1>"]
speak = tts.make_speakable({"t2s": True})
for who, (text, descs) in C.items():
    html.append(f"<h2>{who}</h2><p>試唸：{text}</p>")
    for i, desc in enumerate(descs, 1):
        f = out / f"{who}_{i}.wav"
        r = tts.post_json({"text": speak(text), "voice": desc, "stable_voice": True})
        tts.fetch(r["url"], f)
        meta[f.name] = {"desc": desc, "text": text, "sec": r["audio_sec"]}
        print(f.name, r["audio_sec"], flush=True)
        html.append(f"<h3>{who} {i}（{r['audio_sec']:.1f} 秒）</h3><p>{desc}</p><audio controls src='{f.name}'></audio>")
(out / "candidates.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
(out / "candidates.html").write_text("\n".join(html), encoding="utf-8")
