"""四段 Ref2VA prompt → prompts/SXX.txt。用法：python adshoot/h3_prompts.py
固定段落（主體、保留、聲音）由程式組；每列「畫面／動作＋鏡頭」由 8006 譯成英文；台詞由程式原文放進 <d>。"""
import json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).parent
sys.path.insert(0, str(D.parent))
import comic
WHO = {"製片": "<Subject 1> (S1)", "製作助理": "<Subject 2> (S2)", "導演": "<Subject 3> (S3)", "攝影師": "<Subject 4> (S4)"}
HOW = {"製片": "in a tired, worried voice", "製作助理": "in a soft, hesitant voice", "導演": "in a firm, stubborn voice", "攝影師": "in a relaxed, easy-going voice"}
SUBJ = """subject_definitions:
<Subject 1>: The producer in <Picture 1>, a Taiwanese man in his thirties seated at the front left of the table, short black hair, light grey button-up shirt with rolled-up sleeves, holding a black smartphone.
<Subject 2>: The production assistant in <Picture 1>, a Taiwanese woman in her twenties standing at the rear left behind <Subject 1>, long black hair with bangs, cream T-shirt, blue jeans, hugging a stack of blank-backed white paper.
<Subject 3>: The director in <Picture 1>, a Taiwanese man in his fifties seated at the rear right, glasses, short greying hair, moustache and goatee, dark button-up shirt, wristwatch, in front of the laptop that shows the storyboard drawings.
<Subject 4>: The cinematographer in <Picture 1>, a Taiwanese man in his fifties seated at the front right, plain black baseball cap, black work vest over a grey T-shirt, wristwatch, holding a white coffee cup."""
RET = """retention_analysis: Strictly preserve from <Picture 1> every person's face, hair, clothing and seat, the long table, both laptops with their screens, the call sheet stack, the sticky notes, the coffee cups, the rain-covered windows and the soft overcast daylight mixed with fluorescent light. The writing on the laptop screen and on the call sheet stays exactly as printed in <Picture 1> and never changes. Skin stays natural and matte, contrast does not increase. Exactly these four people are present."""
SOUND = """overall_soundscape: Steady rain pattering on the window glass and quiet meeting-room tone throughout, with light finger taps on the table and soft paper rustle. The only voices are the four people's lines, spoken in natural Taiwanese-accented Mandarin. No other voices.

non_diegetic_music: N/A"""
SYS = """Translate each storyboard row into present-tense English for a video model. For each row write 2-3 plain sentences: first the camera movement and framing, then what each person does. Use <Subject 1> for 製片, <Subject 2> for 製作助理, <Subject 3> for 導演, <Subject 4> for 攝影師; never use their job titles. State who has a closed mouth. Do not add actions, people, objects or dialogue. Do not quote any spoken words. Never use the words cut, shot or scene. Output only a JSON array of strings, one per row."""
def rows(sec): return [(int(a), int(b), v, c, s) for a, b, v, c, s in re.findall(r"^\| (\d+)–(\d+) \| (.+?) \| (.+?) \| (.+?) \|$", sec, re.M)]
def make(sec):
    sid, rs = sec[:3], rows(sec)
    ask = "\n".join(f"{i+1}. 動作：{v} 鏡頭：{c}" for i, (_, _, v, c, _) in enumerate(rs))
    for _ in range(3):
        out = comic.llm({"messages": [{"role": "system", "content": SYS}, {"role": "user", "content": ask}], "temperature": 0.3, "max_tokens": 2500, "chat_template_kwargs": {"enable_thinking": False}})
        try: en = json.loads(out[out.index("["):out.rindex("]") + 1])
        except ValueError: continue
        if len(en) == len(rs): break
    else: raise SystemExit(f"{sid} 翻譯失敗")
    parts = []
    for (a, b, _, _, s), t in zip(rs, en):
        p = (f"From 00:{a:02d}.000 to 00:{b:02d}.000, within the same continuous take: " + t.strip())
        if m := re.match(r"(\S+?)：「(.+)」", s):
            p += f" {WHO[m[1]]} says {HOW[m[1]]}, <d>[Chinese] {m[2]}</d> Only {WHO[m[1]][:11]} is speaking; the other three keep their mouths closed."
        else: p += " Nobody speaks."
        parts.append(p)
    start = "starting exactly from <Picture 1>" if sid == "S01" else "continuing seamlessly from the given frame at 0 seconds"
    txt = f"""{SUBJ}

summary: One uninterrupted handheld documentary-style take in a Taipei advertising production company's meeting room on a rainy day, {start}.

{RET}

detailed_description:
[Shot 1] Photorealistic live-action, natural matte skin, airy overcast light, gentle handheld movement, one continuous take with no edits. {' '.join(parts)}

{SOUND}
"""
    (D / f"prompts/{sid}.txt").write_text(txt, encoding="utf-8")
    return sid + "\n" + "\n".join(parts)
if __name__ == "__main__":
    comic.ensure_llm()
    secs = (D / "storyboard.md").read_text(encoding="utf-8").split("### ")[1:]
    with ThreadPoolExecutor(4) as ex: print("\n\n".join(ex.map(make, secs)))
