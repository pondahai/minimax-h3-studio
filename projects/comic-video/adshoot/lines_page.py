"""剪掉每句頭尾空白（→ audio/trim/）、量時長、做 45 秒節奏預覽與試聽頁 lines_listen.html。原檔不動。"""
import base64, json
from pathlib import Path
import numpy as np, soundfile as sf
D = Path(__file__).parent; A = D / "audio"; (A / "trim").mkdir(exist_ok=True)
OFF = {"S01": 0, "S02": 12, "S03": 23, "S04": 34}
def trim(p):
    x, r = sf.read(p); x = x if x.ndim == 1 else x.mean(1); h = int(r * .02)
    e = np.sqrt([np.mean(x[i:i+h] ** 2) for i in range(0, len(x) - h, h)]); v = np.where(e > e.max() * .02)[0]
    y = x[max(0, v[0] * h - int(.06 * r)):(v[-1] + 1) * h + int(.12 * r)].copy()
    n = int(.01 * r); y[:n] *= np.linspace(0, 1, n); y[-n:] *= np.linspace(1, 0, n)
    q = A / "trim" / p.name; sf.write(q, y, r); return q, y, r, len(y) / r
b = lambda p: base64.b64encode(p.read_bytes()).decode()
row = lambda t, p, s: f"<p><b>{t}</b>（{s:.1f} 秒）</p><audio controls src='data:audio/wav;base64,{b(p)}'></audio>"
o = ["<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>會議室：台詞試聽</title><style>body{font:16px/1.6 sans-serif;max-width:760px;margin:auto;padding:16px}audio{width:100%}</style><h1>會議室：台詞試聽</h1>"]
body, mix = [], None
for ln in json.loads((A / "lines.json").read_text(encoding="utf-8")):
    q, y, r, s = trim(A / ln["file"])
    if mix is None: mix = np.zeros(45 * r)
    y2 = y * (.08 / np.sqrt(np.mean(y ** 2))); i = int((OFF[ln["sid"]] + ln["start"]) * r); mix[i:i+len(y2)] += y2
    end = ln["start"] + s; print(ln["file"], f"{s:.2f}s，{ln['start']}→{end:.2f} / {ln['end']}", "" if end <= ln["end"] else "<-- 超出")
    body.append(f"<h3>{ln['who']}：{ln['text']}</h3>")
    vs = sorted((A / "retakes").glob(ln["file"][:-4] + "_v*.wav"))
    body.append(row("原版" if vs else "唯一版本", q, s))
    for v in vs:
        q, _, _, s = trim(v); print("  ", v.name, f"{s:.2f}s"); body.append(row("重配 " + v.stem[-1], q, s))
sf.write(A / "preview_45s.wav", np.clip(mix, -1, 1), r)
o.append(row("整段 45 秒節奏預覽（只有台詞，用原版）", A / "preview_45s.wav", 45)); o += body
(D / "lines_listen.html").write_text("\n".join(o), encoding="utf-8")
