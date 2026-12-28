"""近景首幀重做：從 S01.png 裁 16:9 實際取景（旁人、桌上物保留），Qwen 照同一構圖重畫清晰 → frames/DX_seedN.png。"""
import sys, time, urllib.parse, urllib.request
from pathlib import Path
from PIL import Image
D = Path(__file__).parent; sys.path.insert(0, str(D.parent))
import qwen_frame as q
q.urllib.parse = urllib.parse
HEAD = "把參考圖重新畫成清晰銳利的 16:9 真人寫實影片畫面。構圖、取景範圍、每個人的位置和姿勢、桌上每樣東西都和參考圖完全相同，不增加也不減少任何人或物品。臉、髮型、鬍子、衣服和參考圖相同。"
TAIL = "陰天自然光加日光燈，膚質自然霧面不油亮，手持紀錄片質感。所有人嘴巴都閉著。衣服和帽子上沒有任何文字或標誌。"
J = {"D5": ((800, 165, 1344, 471), "主角是右邊戴素面黑色棒球帽、穿黑色工作背心和灰色T恤、拿白色咖啡杯的五十多歲台灣男性，焦點在他臉上；左後方坐著戴眼鏡、留短鬍、穿深色襯衫的五十多歲台灣男性，稍微失焦但臉看得清楚。畫面裡剛好只有這兩個人。背景是有雨水的落地窗。"),
     "D4": ((640, 150, 1072, 393), "主角是中間戴眼鏡、留短鬍、穿深色襯衫的五十多歲台灣男性，焦點在他臉上；他前面桌上是一台螢幕顯示分鏡小圖格子的筆電；畫面右邊緣只露出旁邊戴黑帽男性的一點點身影。背景是有雨水的落地窗。"),
     "D2": ((30, 200, 510, 470), "主角是三十多歲、黑短髮、淺灰色襯衫、低頭看黑色手機的台灣男性，焦點在他臉上；他身後站著一位女性，畫面只看得到她的米白色上衣、手上的紙和藍色牛仔褲，失焦。"),
     "D3": ((130, 40, 610, 310), "主角是站著的二十多歲台灣女性，黑長髮有瀏海、米白色短袖上衣、雙手拿著一疊空白紙，焦點在她臉上；前景左下是坐著的黑短髮男性的頭和肩膀，稍微失焦。畫面裡剛好只有這兩個人。背景是有雨水的落地窗。")}
q.stop_tts(); q.ensure_comfy()
im = Image.open(D / "frames/S01.png")
for k, (box, t) in J.items():
    c = D / f"frames/crop_{k}.png"; im.crop(box).resize((1344, 768), Image.LANCZOS).save(c)
    (D / f"frame_prompts/{k}.txt").write_text(HEAD + t + TAIL + "\n", encoding="utf-8")
for k in J:
    n = [q.upload(D / f"frames/crop_{k}.png")]
    for s in (2, 3):
        t0 = time.time(); q.run(q.workflow(HEAD + J[k][1] + TAIL, n, s, f"adshoot_{k}"), D / f"frames/{k}_seed{s}.png"); print(k, s, f"{time.time()-t0:.0f}s", flush=True)
print("EXIT")
