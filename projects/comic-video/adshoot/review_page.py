"""首幀＋聲音候選＋分鏡做成單一檔 review_pick.html（圖、音內嵌，可直接轉傳）。"""
import base64, html, io, json, re
from pathlib import Path
from PIL import Image
D = Path(__file__).parent
b = lambda x: base64.b64encode(x).decode()
o = ["<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>會議室：挑首幀和聲音</title><style>body{font:16px/1.6 sans-serif;max-width:900px;margin:auto;padding:16px}img,audio{width:100%}table{border-collapse:collapse;width:100%;font-size:14px}td,th{border:1px solid #bbb;padding:6px;text-align:left;vertical-align:top}</style><h1>會議室：挑首幀和聲音</h1><h2>首幀（挑一張）</h2>"]
for i in (1, 2, 3):
    f = io.BytesIO(); Image.open(D / f"frames/S01_seed{i}.png").convert("RGB").save(f, "JPEG", quality=88)
    o.append(f"<h3>首幀 {i}</h3><img alt='首幀 {i}' src='data:image/jpeg;base64,{b(f.getvalue())}'>")
o.append("<h2>聲音（每個角色挑一個）</h2>")
last = None
for name, m in json.loads((D / "audio/candidates/candidates.json").read_text(encoding="utf-8")).items():
    who, n = name[:-4].split("_")
    if who != last: o.append(f"<h3>{who}</h3><p>「{html.escape(m['text'])}」</p>"); last = who
    o.append(f"<p><b>{who} {n}</b>：{m['desc']}（{m['sec']:.1f} 秒）</p><audio controls src='data:audio/wav;base64,{b((D / 'audio/candidates' / name).read_bytes())}'></audio>")
o.append("<h2>分鏡</h2>")
for sec in (D / "storyboard.md").read_text(encoding="utf-8").split("### ")[1:]:
    ls = sec.strip().splitlines(); o.append(f"<h3>{ls[0]}</h3><table>")
    for r in ls[1:]:
        if r.startswith("|---"): continue
        o.append("<tr>" + "".join(f"<td>{html.escape(c.strip())}</td>" for c in r.strip("|").split("|")) + "</tr>")
    o.append("</table>")
(D / "review_pick.html").write_text("\n".join(o), encoding="utf-8")
