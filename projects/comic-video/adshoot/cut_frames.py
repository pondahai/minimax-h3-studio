"""剪接版近景首幀：8006 依分鏡起稿 frame_prompts/C2～C5.txt，並從 S01.png 裁出各人當參考（frames/crop_CX.png）。"""
import re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image
D = Path(__file__).parent; sys.path.insert(0, str(D.parent))
import comic
P = {"C2": ("製片", "三十多歲台灣男性，黑短髮，淺灰色襯衫、袖子捲起，手拿黑色手機，坐著", (40, 210, 440, 620), "背景是米白色牆面和一點模糊的窗"),
     "C3": ("製作助理", "二十多歲台灣女性，黑長髮有瀏海，米白色短袖上衣，雙手抱著一疊背面朝外的空白紙，站著", (210, 40, 480, 400), "背景是模糊的落地窗，玻璃上有雨水"),
     "C4": ("導演", "五十多歲台灣男性，戴眼鏡，黑髮夾一點灰，上唇與下巴短鬍，深色襯衫，手錶，坐著，一隻手的食指點在桌上的分鏡紙", (740, 160, 1040, 490), "背景是模糊的落地窗，玻璃上有雨水"),
     "C5": ("攝影師", "五十多歲台灣男性，素面黑色棒球帽，黑色工作背心、灰色T恤，手錶，手拿白色咖啡杯，靠著椅背坐著", (900, 230, 1290, 660), "背景是模糊的落地窗，玻璃上有雨水")}
SYS = """你替 AI 繪圖模型 Qwen-Image 寫 16:9 真人寫實影片某顆近景的第 0 秒首幀中文 prompt，一段 150–230 字，只輸出 prompt。
第一句固定：「參考圖1是這個人，參考圖2是同一間會議室的全景。畫這個人的近景，臉、髮型、鬍子、衣服和參考圖1完全相同，光線和色調和參考圖2相同：」
規則：胸口以上的近景，人在畫面中間，臉朝向鏡頭稍微側一點、看得清楚兩隻眼睛和嘴巴；只畫第 0 秒那一刻，嘴巴閉著；寫外觀、姿勢、表情、背景；不要寫職稱；寫「畫面裡剛好只有這一個人」；陰天自然光加日光燈，膚質自然霧面不油亮，手持紀錄片質感，背景淺景深；最後一句「畫面中完全沒有任何文字、字母、數字或標誌。」"""
def go(k):
    who, look, box, bg = P[k]
    c = Image.open(D / "frames/S01.png").crop(box); s = 1024 / max(c.size); c.resize((round(c.width * s), round(c.height * s)), Image.LANCZOS).save(D / f"frames/crop_{k}.png")
    sec = (D / "storyboard_cut.md").read_text(encoding="utf-8").split(f"### {k}")[1].split("###")[0]
    t = comic.llm({"messages": [{"role": "system", "content": SYS}, {"role": "user", "content": f"外觀：{look}\n背景：{bg}\n分鏡（第一列是第 0 秒）：{sec}"}], "temperature": 0.3, "max_tokens": 900, "chat_template_kwargs": {"enable_thinking": False}}).strip()
    (D / f"frame_prompts/{k}.txt").write_text(t + "\n", encoding="utf-8"); return f"{k} {t}"
comic.ensure_llm()
with ThreadPoolExecutor(4) as ex: print("\n\n".join(ex.map(go, P)))
