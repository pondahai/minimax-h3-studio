"""把 prompts/（Ref2VA）轉成首幀模式（FL2VA）→ prompts_fl/。動作、秒數、台詞相同，只換格式與人物稱呼。"""
import re
from pathlib import Path
D = Path(__file__).parent
(D / "prompts_fl").mkdir(exist_ok=True)
N = {"1": "the producer", "2": "the assistant", "3": "the director", "4": "the cinematographer"}
for p in sorted((D / "prompts").glob("S*.txt")):
    s = p.read_text(encoding="utf-8")
    name = lambda t: re.sub(r"(^|[.:] )(the)\b", lambda m: m[1] + "The", re.sub(r"<Subject (\d)>", lambda m: N[m[1]], t))
    sec = lambda a, b: s.split(a, 1)[1].split(b, 1)[0].strip()
    who = [re.sub(r"^<Subject (\d)>: The .+? in <Picture 1>, ", lambda m: N[m[1]] + " is ", l) for l in sec("subject_definitions:", "summary:").splitlines()]
    keep = sec("retention_analysis:", "detailed_description:").replace("Strictly preserve from", "Keep unchanged from")
    body = sec("[Shot 1]", "overall_soundscape:")
    head, rest = body.split("From 00:00.000", 1)
    out = ("For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.\n\n"
           f"integrated_multimodal_description: [Shot 1] {head}The video continues directly from <Picture 1>, a Taipei advertising production company's meeting room on a rainy day. "
           f"{name(' '.join(who))} {keep} {name('From 00:00.000' + rest)}\n\noverall_soundscape:{s.split('overall_soundscape:', 1)[1]}")
    assert "<Subject" not in out and re.findall(r"<d>.*?</d>", out) == re.findall(r"<d>.*?</d>", s)
    (D / "prompts_fl" / p.name).write_text(out, encoding="utf-8")
print((D / "prompts_fl/S01.txt").read_text(encoding="utf-8"))
