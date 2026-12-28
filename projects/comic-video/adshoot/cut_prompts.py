"""剪接版 Ref2VA prompt：prompts_cut/tts/CX.txt（配音版）、prompts_cut/h3/CX.txt（H3 自己配音）。動作由 8006 譯英一次，兩版共用。
配音版的畫外音不進 prompt（事後混入），H3 版寫成 off-screen voice。"""
import json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).parent; sys.path.insert(0, str(D)); sys.path.insert(0, str(D.parent))
import comic
from h3_prompts import SUBJ, RET, SYS, HOW, rows
N = {"製片": 1, "製作助理": 2, "導演": 3, "攝影師": 4}
CAST = {"C1": [1, 2, 3, 4], "C2": [1], "C3": [2], "C4": [3], "C5": [4], "C6": [1, 2, 3, 4]}
VOICE = {1: "a Taiwanese man in his thirties with a clean, slightly husky mid-range voice, weary and holding back emotion", 2: "a Taiwanese woman in her twenties with a light, soft, uncertain voice",
         3: "a Taiwanese man in his fifties with a mid-low, slow, decisive voice", 4: "a Taiwanese man in his fifties with a slightly smoky, lazy, relaxed voice"}
subj = dict(zip((1, 2, 3, 4), SUBJ.splitlines()[1:]))
def close(n):  # 近景只有一個人：拿掉座位相對描述
    t = subj[n]
    for a in (" seated at the front left of the table", " standing at the rear left behind <Subject 1>", " seated at the rear right", " seated at the front right", ", in front of the laptop that shows the storyboard drawings"): t = t.replace(a, "")
    return t
def make(sec):
    k, rs, cast = sec[:2], rows(sec), CAST[sec[:2]]; solo = len(cast) == 1
    me = [w for w, n in N.items() if n == cast[0]][0] if solo else ""
    hide = lambda v: re.sub("|".join(w for w in N if w != me), "畫面外的人", v) if solo else v
    talk = [bool(re.match(r"\S+?：「", r[4])) and "畫外音" not in r[4] for r in rs]
    ask = "\n".join(f"{i+1}. 動作：{hide(v)} 鏡頭：{c}（{'這一列有人說話，說話的人嘴巴在動，不要寫他閉嘴' if tk else '這一列畫面裡沒有人說話'}）" for i, ((_, _, v, c, _), tk) in enumerate(zip(rs, talk)))
    bad = lambda en: solo and (set(re.findall(r"<Subject (\d)>", " ".join(en))) - {str(cast[0])} or any(tk and re.search(r"closed mouth|mouth closed", t) for t, tk in zip(en, talk)))
    s = SYS + (f" Only <Subject {cast[0]}> is visible; call other people 'the others off-screen'." if solo else "")
    for _ in range(5):
        o = comic.llm({"messages": [{"role": "system", "content": s}, {"role": "user", "content": ask}], "temperature": 0.3, "max_tokens": 2000, "chat_template_kwargs": {"enable_thinking": False}})
        try: en = json.loads(o[o.index("["):o.rindex("]") + 1])
        except ValueError: continue
        if len(en) == len(rs) and not bad(en): break
    else: raise SystemExit(f"{k} 翻譯失敗")
    for ver in ("tts", "h3"):
        parts, spk = [], set()
        for (a, b, _, _, snd), t in zip(rs, en):
            p = f"From 00:{a:02d}.000 to 00:{b:02d}.000: {t.strip()}"; m = re.match(r"(\S+?)(（畫外音）)?：「(.+)」", snd)
            if m and m[2]:
                n = N[m[1]]
                if ver == "h3": spk.add(n); p += f" An off-screen voice, {VOICE[n]} (S{n}), says {HOW[m[1]]}, <d>[Chinese] {m[3]}</d> <Subject {cast[0]}> keeps the mouth closed and only listens."
                else: p += f" <Subject {cast[0]}> keeps the mouth closed and only listens in silence. Nobody speaks."
            elif m:
                n = N[m[1]]; spk.add(n); p += f" <Subject {n}> (S{n}) says {HOW[m[1]]}, <d>[Chinese] {m[3]}</d>" + ("" if solo else f" Only <Subject {n}> is speaking; the other three keep their mouths closed.")
            else: p += " Nobody speaks."
            parts.append(p)
        ret = RET if not solo else f"retention_analysis: Strictly preserve from <Picture 1> the exact face, hair, clothing and props of <Subject {cast[0]}>, the background, the framing and the soft overcast light. Skin stays natural and matte. Exactly one person is visible. No text appears."
        v = "" if not spk else (" Voices, all in natural Taiwanese-accented Mandarin, conversational: " + "; ".join(f"S{n} is {VOICE[n]}" for n in sorted(spk)) + ".")
        snd = "overall_soundscape: Clearly audible steady rain on the window glass and quiet meeting-room tone throughout." + (v + " No other voices." if spk else " No voices, no speech.")
        txt = "subject_definitions:\n" + "\n".join(close(n) if solo else subj[n] for n in cast) + f"\n\nsummary: A handheld documentary-style {'close-up' if solo else 'wide shot'} in a Taipei advertising company's meeting room on a rainy day, starting exactly from <Picture 1>.\n\n{ret}\n\ndetailed_description:\n[Shot 1] Photorealistic live-action, natural matte skin, slight handheld sway, framing stays the same throughout, no edits. {' '.join(parts)}\n\n{snd}\n\nnon_diegetic_music: N/A\n"
        q = D / "prompts_cut" / ver; q.mkdir(parents=True, exist_ok=True); (q / f"{k}.txt").write_text(txt, encoding="utf-8")
    return k + ": " + " | ".join(en)
if __name__ == "__main__":
    comic.ensure_llm()
    with ThreadPoolExecutor(6) as ex: print("\n".join(ex.map(make, (D / "storyboard_cut.md").read_text(encoding="utf-8").split("### ")[1:])))
