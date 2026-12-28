"""把 review.md 交回 8006 修分鏡與首幀 prompt（兩件同時送）。用法：python adshoot/revise.py"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).parent
sys.path.insert(0, str(D.parent))
import comic
r = lambda p: (D / p).read_text(encoding="utf-8")
comic.ensure_llm()
def fix(job):
    src, dst, what = job
    out = comic.llm({"messages": [{"role": "system", "content": f"你修改自己寫的{what}。審稿意見逐條照做，沒提到的保留，台詞一字不改，格式不變。只輸出修改後的完整{what}。"},
        {"role": "user", "content": f"原稿：\n{r('brief.md')}\n\n你寫的{what}：\n{r(src)}\n\n{r('review.md')}"}],
        "temperature": 0.3, "max_tokens": 4000, "chat_template_kwargs": {"enable_thinking": False}}).strip() + "\n"
    (D / dst).write_text(out, encoding="utf-8")
    return out
with ThreadPoolExecutor(2) as ex:
    print("\n=====\n".join(ex.map(fix, [("storyboard_8006.md", "storyboard.md", "分鏡"), ("frame_prompts/S01_8006.txt", "frame_prompts/S01.txt", "首幀 prompt")])))
