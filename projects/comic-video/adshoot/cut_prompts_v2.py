"""近景補回旁人後，就地改 prompts_cut/{h3,tts}/C2～C5.txt（動作譯文沿用 8006 的）。只能跑一次；重來先跑 cut_prompts.py。"""
import re, sys
from pathlib import Path
D = Path(__file__).parent; sys.path.insert(0, str(D))
from cut_prompts import subj, close, VOICE
ONE = "Exactly one person is visible."
BY = {"C2": "Behind <Subject 1> stands a woman whose head is out of frame: only her cream T-shirt, the white paper stack in her hands and her blue jeans are visible, out of focus. She stays there, almost still, for the whole video. Nobody else is visible.",
      "C3": "In the lower left foreground, the top of a seated man's black-haired head is visible from behind, out of focus. He stays seated there, almost still and silent, for the whole video. Nobody else is visible.",
      "C4": "At the right edge of the frame, part of the face and black cap of the man seated next to <Subject 3> is visible, out of focus. He stays seated there, silent with a closed mouth, for the whole video. The laptop stays on the table in front of <Subject 3>. Nobody else is visible.",
      "C5": "<Subject 3> stays seated at the left behind <Subject 4> for the whole video. Exactly these two people are visible."}
for ver in ("h3", "tts"):
    for k, by in BY.items():
        p = D / f"prompts_cut/{ver}/{k}.txt"; s = p.read_text(encoding="utf-8"); assert s.count(ONE) == 1, (ver, k)
        s = s.replace(ONE, by).replace("framing stays the same throughout, no edits.", "framing stays the same throughout, no edits. " + by)
        if k == "C5":
            s = s.replace(close(4), close(4) + "\n" + close(3))
            i, j = s.index("From 00:05.000 to 00:07.000:"), s.index("\n\noverall_soundscape")
            s = s[:i] + ("From 00:05.000 to 00:07.000: <Subject 3>, seated behind on the left, looks up, waves one hand toward the window and speaks with his mouth moving. "
                 "<Subject 4> turns his head toward <Subject 3> with a closed mouth and a wry smile. <Subject 3> (S3) says in a firm, stubborn voice, <d>[Chinese] 撐不出太陽啦。</d> Only <Subject 3> is speaking; <Subject 4> keeps the mouth closed.") + s[j:]
            a = "From 00:02.000 to 00:05.000: "; assert a in s
            s = s.replace(a, a + "<Subject 3> listens with a closed mouth. ")
            if ver == "tts": s = s.replace(f"S4 is {VOICE[4]}", f"S3 is {VOICE[3]}; S4 is {VOICE[4]}")
        p.write_text(s, encoding="utf-8")
