"""尾幀連續接續：第 1 段用指定圖當首幀，之後每段用上一段最後一幀當首幀，最後接成一支。

透過本機 Studio API（/api/generate、/api/status）送出，一次只跑一段（Studio 本身也只允許一個任務）。
每段完成就寫入 state.json，中斷後用同一個 --out 重跑會從下一段接著做。

  python scripts/chain_continue.py --image first.png --out outputs/chain_x --segments 5 --resolution draft
"""
import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import cv2

API = "http://127.0.0.1:7860"
ANCHOR = "For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced."
DEFAULT_PROMPT = (
    "integrated_multimodal_description: [Shot 1] Live-action, cinematic. The video continues directly from <Picture 1>: "
    "the same people shown in <Picture 1>, preserving every person's face, hair, clothing, position, the setting, weather and lighting, "
    "keep moving forward at a slow, steady, laborious walking pace, step after step, in the same direction they are already heading. "
    "Anything they are pushing or carrying moves forward with them. Nobody stops, turns around or leaves the group. "
    "The camera moves backward smoothly at the same speed as the group, keeping the same framing and distance throughout.\n\n"
    "overall_soundscape: Steady footsteps and the natural ambient sounds of the scene shown in <Picture 1>, continuous and unchanging.\n\n"
    "non_diegetic_music: N/A"
)


def call(method, path, body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def wait_idle():
    while call("GET", "/api/status").get("is_running"):
        time.sleep(30)


def last_frame(video: Path, dest: Path):
    cap = cv2.VideoCapture(str(video))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    frame = None
    # 有些檔案最後一格讀不到，往前退幾格
    for i in range(n - 1, max(-1, n - 6), -1):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, f = cap.read()
        if ok:
            frame = f
            break
    cap.release()
    if frame is None:
        raise RuntimeError(f"讀不到最後一幀：{video}")
    cv2.imwrite(str(dest), frame)


def generate(frame: Path, prompt: str, args, index: int) -> Path:
    body = {
        "title": f"chain {index:02d}", "mode": "first_frame", "reference_images": [str(frame)],
        "prompt": ANCHOR + "\n\n" + prompt, "duration_seconds": args.seconds, "aspect": "landscape",
        "first_frame_fit": "crop", "backend": args.backend, "resolution": args.resolution,
        "timeout": args.timeout,
    }
    for attempt in range(1, args.retries + 2):
        wait_idle()
        try:
            call("POST", "/api/generate", body)
        except urllib.error.HTTPError as e:  # 剛好被別的任務搶走，等一下再試
            log(f"段 {index} 送出被拒：{e.read().decode('utf-8', 'replace')}")
            time.sleep(60)
            continue
        log(f"段 {index} 已送出（第 {attempt} 次）")
        time.sleep(10)
        while True:
            st = call("GET", "/api/status")
            if not st.get("is_running"):
                break
            time.sleep(30)
        jobs = st.get("jobs") or []
        out = Path(jobs[0]["output"]) if jobs and jobs[0].get("output") else None
        if st.get("status") == "completed" and out and out.is_file():
            return out
        log(f"段 {index} 失敗：status={st.get('status')} error={st.get('error')}")
        if st.get("status") in ("stopped", "cancelled"):
            sys.exit("使用者中斷，停止接續。")
        time.sleep(120)
    raise RuntimeError(f"段 {index} 重試後仍失敗")


def merge(state, out_dir: Path, ffmpeg: str):
    """第 2 段起去掉第一幀（和上一段最後一幀重複），影音一起接。"""
    segs = [Path(s["video"]) for s in state["segments"]]
    cap = cv2.VideoCapture(str(segs[0]))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    cap.release()
    inputs, parts = [], []
    for i, p in enumerate(segs):
        inputs += ["-i", str(p)]
        skip = 0 if i == 0 else 1 / fps
        parts.append(f"[{i}:v]trim=start={skip:.6f},setpts=PTS-STARTPTS[v{i}];"
                     f"[{i}:a]atrim=start={skip:.6f},asetpts=PTS-STARTPTS[a{i}];")
    concat = "".join(f"[v{i}][a{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=1[v][a]"
    final = out_dir / f"{out_dir.name}_merged.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-y", *inputs, "-filter_complex", "".join(parts) + concat,
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "16", "-preset", "slow",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(final)], check=True)
    return final


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--segments", type=int, default=5)
    ap.add_argument("--seconds", type=int, default=12)
    ap.add_argument("--resolution", default="draft", choices=["draft", "full"])
    ap.add_argument("--backend", default="spark")
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--prompt-file")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    args = ap.parse_args()

    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    state_file = out_dir / "state.json"
    prompt = Path(args.prompt_file).read_text(encoding="utf-8").strip() if args.prompt_file else DEFAULT_PROMPT
    if state_file.is_file():
        state = json.loads(state_file.read_text(encoding="utf-8"))
    else:
        first = out_dir / "frame_00.png"
        img = cv2.imread(str(Path(args.image).resolve()))
        if img is None:
            sys.exit(f"讀不到圖：{args.image}")
        cv2.imwrite(str(first), img)
        state = {"prompt": prompt, "args": vars(args), "segments": [], "next_frame": str(first)}
        (out_dir / "prompt.txt").write_text(ANCHOR + "\n\n" + prompt, encoding="utf-8")
        state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    while len(state["segments"]) < args.segments:
        i = len(state["segments"]) + 1
        t0 = time.time()
        video = generate(Path(state["next_frame"]), state["prompt"], args, i)
        seg = out_dir / f"seg_{i:02d}.mp4"
        seg.write_bytes(video.read_bytes())
        frame = out_dir / f"frame_{i:02d}.png"
        last_frame(seg, frame)
        state["segments"].append({"video": str(seg), "source": str(video), "minutes": round((time.time() - t0) / 60, 1)})
        state["next_frame"] = str(frame)
        state_file.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        log(f"段 {i}/{args.segments} 完成，{state['segments'][-1]['minutes']} 分鐘")

    final = merge(state, out_dir, args.ffmpeg)
    log(f"全部完成：{final}")


if __name__ == "__main__":
    main()
