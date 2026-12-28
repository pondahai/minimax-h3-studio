"""首幀 1 的「拍攝通告」用真字型重寫 → frames/S01.png（原圖 S01_seed1.png 不動）。"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
D = Path(__file__).parent
im = Image.open(D / "frames/S01_seed1.png").convert("RGB")
# 塗掉舊字：每欄用字的上下方紙色線性內插
px = im.load()
for x in range(606, 696):
    a, b = px[x, 666], px[x, 687]
    for y in range(667, 687):
        t = (y - 666) / 21
        px[x, y] = tuple(round(a[i] * (1 - t) + b[i] * t) for i in range(3))
# 8 倍畫字，縮成 120×22（紙是斜躺的，字要壓扁）
f = ImageFont.truetype("C:/Windows/Fonts/msjhbd.ttc", 240)
l, t, r, b = f.getbbox("拍攝通告")
m = Image.new("L", (r - l, b - t)); ImageDraw.Draw(m).text((-l, -t), "拍攝通告", font=f, fill=255)
m = m.resize((120, 22), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.3))
im.paste((28, 28, 32), (592, 664), m)
im.save(D / "frames/S01.png")
c = Image.new("RGB", (1600, 1040))
c.paste(im.crop((560, 645, 760, 725)).resize((1600, 640), 3), (0, 0))
c.paste(im.resize((672, 384), Image.LANCZOS).crop((200, 200, 400, 370)).resize((470, 400), 3), (0, 640))
c.paste(im.crop((420, 380, 900, 768)).resize((495, 400)), (500, 640))
c.save(sys.argv[1])
