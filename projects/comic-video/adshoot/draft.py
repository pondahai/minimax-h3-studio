"""8006 依 brief.md 起稿：分鏡（storyboard_8006.md）與首幀 prompt（frame_prompts/S01_8006.txt）。用法：python adshoot/draft.py"""
import sys
from pathlib import Path
D = Path(__file__).parent
sys.path.insert(0, str(D.parent))
import comic
brief = (D / "brief.md").read_text(encoding="utf-8")
def ask(s, u):
    return comic.llm({"messages": [{"role": "system", "content": s}, {"role": "user", "content": u}], "temperature": 0.4,
                      "max_tokens": 4000, "chat_template_kwargs": {"enable_thinking": False}}).strip() + "\n"
sb = ask("""你是分鏡師。把真人寫實短片原稿寫成一鏡到底的分鏡，分成 4 段（S01 12 秒、S02 11 秒、S03 11 秒、S04 11 秒），段與段是同一個鏡頭的延續，不切鏡。只輸出 markdown，格式：
### S01 標題 — 12s
| 秒 | 畫面／動作 | 鏡頭 | 聲音 |
|---|---|---|---|
| 0–1 | …… | …… | 無對白 |
| 1–7 | …… | …… | 製片：「台詞」 |
S02 起標題後加「⟶續」。規則：台詞一字不改；一列最多一句；秒數用整數，每段從 0 開始、首尾相接；鏡頭是同一台手持攝影機慢慢繞長桌移動，一次只換一級景別，不寫「切」；寫清楚誰開口、其他人閉嘴在做什麼；段尾那列寫明最後畫面的構圖，且沒有人在講話。
時間表照抄：S01：0–1 無對白；1–7 第1句；7–12 第2句。S02：0–1 無對白；1–6 第3句；6–11 第4句。S03：0–2 攝影師喝咖啡無對白；2–7 第5句；7–9 第6句（緊接插話）；9–11 無對白。S04：0–1 無對白；1–4 第7句；4–6 製片嘆氣拿起手機；6–8 第8句；8–11 製片把手機貼到耳邊等接通，鏡頭停住。""", brief)
(D / "storyboard_8006.md").write_text(sb, encoding="utf-8")
fp = ask("""你替 AI 繪圖模型 Qwen-Image 寫一張 16:9 真人寫實照片的中文 prompt，是影片第 0 秒的畫面。一段 250–400 字，只輸出 prompt。規則：攝影機在長桌尾端、略高於桌面，看向長桌，四個人都清楚看得到臉、集中在畫面中間、彼此不遮擋；逐一寫位置（左右前後）、外觀、動作；寫明畫面裡剛好只有這四個人；此刻沒有人在說話，嘴巴閉著；膚質自然霧面、不油亮；一台筆電螢幕轉向鏡頭，大字「降雨機率 60%」，另一台筆電螢幕是只有圖畫格子的分鏡表；前景一疊紙最上面一張標題「拍攝通告」；除了這兩處，畫面沒有其他可讀文字。""", brief)
(D / "frame_prompts/S01_8006.txt").write_text(fp, encoding="utf-8")
print(sb, "\n=====\n", fp)
