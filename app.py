import os
import re
import sys
import json
import time
import uuid
import shutil
import threading
from pathlib import Path
from typing import List, Optional, Dict, Any

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

try:
    import cv2
except ImportError:
    cv2 = None

BASE_DIR = Path(__file__).resolve().parent
LOCAL_SCRIPTS = BASE_DIR / "scripts"
GLOBAL_SCRIPTS = Path.home() / ".agents" / "skills" / "minimax-h3-colab" / "scripts"

if LOCAL_SCRIPTS.is_dir():
    if str(LOCAL_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(LOCAL_SCRIPTS))
elif GLOBAL_SCRIPTS.is_dir():
    if str(GLOBAL_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(GLOBAL_SCRIPTS))

import runner
import runner_spark

UPLOADS_DIR = BASE_DIR / "uploads"
OUTPUTS_DIR = BASE_DIR / "outputs"
STATIC_DIR = BASE_DIR / "static"
PROGRESS_FILE = BASE_DIR / "current_progress.json"

for d in (UPLOADS_DIR, OUTPUTS_DIR, STATIC_DIR):
    d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="MiniMax H3 Colab Studio 2.0", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")

# 生成後端：colab（Google Colab A100，扣 CU）或 spark（DGX Spark 上的 h3-bench 容器，和漫畫流程共用 GPU）
BACKENDS = {"colab": runner.COLAB, "spark": runner_spark.SPARK}
BACKEND_LABELS = {"colab": "Google Colab A100", "spark": "DGX Spark"}


def _backend(name: Optional[str]):
    if (name or "colab") not in BACKENDS:
        raise HTTPException(status_code=400, detail=f"未知的生成後端：{name}")
    return BACKENDS[name or "colab"]


def _active_backend():
    return BACKENDS.get(current_state.get("backend") or "colab", runner.COLAB)


generation_lock = threading.Lock()
active_generation_thread: Optional[threading.Thread] = None
current_state = {
    "is_running": False,
    "task": None,
    "status": "idle",
    "stage": 0,
    "stage_label": "系統就緒",
    "session": None,
    "current_job": None,
    "jobs": [],
    "log_tail": [],
    "updated_at": None,
    "error": None,
    "backend": "colab",
}

balance_cache = {
    "data": None,
    "last_fetched": 0,
}

@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.is_file():
        raise HTTPException(status_code=404, detail="index.html not found")
    return index_file.read_text(encoding="utf-8")


@app.get("/api/balance")
def get_balance(force_refresh: bool = False):
    """Fetch current Colab compute-unit balance and status."""
    now = time.time()
    if not force_refresh and balance_cache["data"] and (now - balance_cache["last_fetched"] < 30):
        return balance_cache["data"]

    try:
        usage = runner.get_usage()
        result = {
            "ok": True,
            "balance": usage["balance"],
            "rate_per_hour": usage["rate_per_hour"],
            "active_assignments": usage["active_assignments"],
            "checked_at": usage["checked_at"],
        }
        balance_cache["data"] = result
        balance_cache["last_fetched"] = now
        return result
    except Exception as exc:
        return {
            "ok": False,
            "error": str(exc),
            "checked_at": runner.now_iso(),
        }


@app.post("/api/upload")
async def upload_assets(files: List[UploadFile] = File(...)):
    """Upload multi-modal reference assets: images, audio, or video."""
    uploaded = []
    image_exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
    audio_exts = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}
    video_exts = {".mp4", ".mov", ".webm", ".mkv"}

    for file in files:
        ext = Path(file.filename).suffix.lower() or ".bin"
        if ext in image_exts:
            asset_type = "image"
            prefix = "ref_img"
        elif ext in audio_exts:
            asset_type = "audio"
            prefix = "ref_audio"
        elif ext in video_exts:
            asset_type = "video"
            prefix = "ref_video"
        else:
            asset_type = "other"
            prefix = "ref_file"

        saved_filename = f"{prefix}_{uuid.uuid4().hex[:8]}_{Path(file.filename).stem[:20]}{ext}"
        saved_path = UPLOADS_DIR / saved_filename
        with open(saved_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        uploaded.append({
            "filename": saved_filename,
            "original_name": file.filename,
            "path": str(saved_path),
            "url": f"/uploads/{saved_filename}",
            "type": asset_type,
            "size": saved_path.stat().st_size,
        })
    return {"ok": True, "files": uploaded}


class ExtractLastFrameRequest(BaseModel):
    video_filename: str


@app.post("/api/extract_last_frame")
def extract_last_frame(req: ExtractLastFrameRequest):
    """Extract the very last frame of a generated video for continuation."""
    video_path = OUTPUTS_DIR / Path(req.video_filename).name
    if not video_path.is_file():
        raise HTTPException(status_code=404, detail="Video file not found.")

    if cv2 is None:
        raise HTTPException(status_code=500, detail="OpenCV (cv2) is not installed.")

    cap = cv2.VideoCapture(str(video_path))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total_frames <= 0:
        cap.release()
        raise HTTPException(status_code=400, detail="Could not read video frames.")

    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, total_frames - 1))
    ret, frame = cap.read()
    cap.release()

    if not ret:
        raise HTTPException(status_code=500, detail="Failed to capture last frame.")

    frame_filename = f"last_frame_{int(time.time())}_{uuid.uuid4().hex[:6]}.png"
    frame_path = UPLOADS_DIR / frame_filename
    cv2.imwrite(str(frame_path), frame)

    return {
        "ok": True,
        "filename": frame_filename,
        "url": f"/uploads/{frame_filename}",
        "path": str(frame_path),
        "total_frames": total_frames,
    }


class AICoPilotRequest(BaseModel):
    concept: str
    genre: Optional[str] = "cinematic"
    has_audio: bool = False
    has_image: bool = True
    image_count: int = 1


@app.post("/api/ai_copilot")
def ai_copilot(req: AICoPilotRequest):
    """Built-in creative AI copilot that generates complete Ref2VA structures."""
    concept = req.concept.strip() or "A cinematic moment with rich atmosphere."
    genre = req.genre or "cinematic"

    audio_clause = " S1 speaks with the exact vocal timbre, pitch, and accent of <Audio 1>." if req.has_audio else ""
    audio_shot = " S1 speaks with the voice of <Audio 1>, saying, <d>[Chinese] 很高興與你相遇，期待我們接下來的旅程。</d>" if req.has_audio else " S1 smiles gently, saying, <d>[Chinese] 很高興與你相遇，期待我們接下來的旅程。</d>"

    templates = {
        "cinematic": {
            "subject": f"The subject (S1) is the character from <Picture 1>.{audio_clause}",
            "summary": f"Cinematic narrative sequence: {concept}",
            "retention": "Retain key facial features, outfit texture, lighting mood, and overall character consistency from <Picture 1>.",
            "shot1": f"The camera slowly dollies in on S1 in warm cinematic lighting as S1 turns toward the lens.{audio_shot}",
            "shot2": "the camera cuts to a close-up tracking shot capturing S1's expressive eyes and subtle head motion under atmospheric bokeh.",
            "soundscape": "Gentle outdoor breeze, soft urban ambience, and subtle organic footsteps.",
            "music": "Warm cinematic strings with emotive acoustic piano chords.",
        },
        "scifi": {
            "subject": f"The subject (S1) is the futuristic operative from <Picture 1>.{audio_clause}",
            "summary": f"Cyberpunk sci-fi sequence: {concept}",
            "retention": "Retain cybernetic details, neon reflections, costume design, and facial features from <Picture 1>.",
            "shot1": f"The camera pans smoothly across the rainy neon-lit street as S1 steps forward into the glow.{audio_shot}",
            "shot2": "the camera cuts to a dynamic low-angle tracking shot as neon reflections gleam on S1's jacket.",
            "soundscape": "Continuous city rainfall, distant hovercraft hums, and neon sign electric buzzing.",
            "music": "Pulsing synthwave bassline with dark analog synthesizer textures.",
        },
        "commercial": {
            "subject": f"The subject (S1) is the charismatic presenter from <Picture 1>.{audio_clause}",
            "summary": f"High-end commercial showcase: {concept}",
            "retention": "Preserve immaculate lighting, professional wardrobe, and confident expression from <Picture 1>.",
            "shot1": f"The camera glides smoothly around S1 in clean modern studio lighting as S1 looks engagingly at the viewer.{audio_shot}",
            "shot2": "the camera cuts to an elegant medium shot emphasizing S1's poised demeanor with modern lifestyle backdrop.",
            "soundscape": "Clean studio acoustic ambience with subtle room resonance.",
            "music": "Uplifting, optimistic modern acoustic guitar with crisp percussion.",
        },
        "dialogue": {
            "subject": f"The subject (S1) is the character from <Picture 1>.{audio_clause}",
            "summary": f"Emotional character monologue: {concept}",
            "retention": "Retain subtle facial expressions, micro-emotions, and distinctive features from <Picture 1>.",
            "shot1": f"A stationary medium close-up frames S1 under soft window lighting as S1 begins speaking with poignant emotion.{audio_shot}",
            "shot2": "the camera cuts to a tight close-up emphasizing S1's lips and eyes conveying heartfelt sincerity.",
            "soundscape": "Quiet interior room tone with gentle rain tapping on the windowpane.",
            "music": "Subtle melancholic cello layered with soft felt piano notes.",
        },
    }

    selected = templates.get(genre, templates["cinematic"])
    shots = [
        {"start_seconds": 0.0, "description": selected["shot1"]},
        {"start_seconds": 6.0, "description": selected["shot2"]},
    ]

    return {
        "ok": True,
        "subject_definitions": selected["subject"],
        "summary": selected["summary"],
        "retention_analysis": selected["retention"],
        "shots": shots,
        "overall_soundscape": selected["soundscape"],
        "non_diegetic_music": selected["music"],
    }


# LLM 提示詞擴寫：OpenAI 相容的 /v1/chat/completions（llama.cpp、Ollama、LM Studio、雲端皆可）
LLM_BASE_URL = os.environ.get("H3_LLM_BASE_URL", "http://100.89.149.50:8006/v1")  # Spark vLLM qwen3.8，擴寫效果比 8002 好.rstrip("/")
LLM_MODEL = os.environ.get("H3_LLM_MODEL", "")  # 空白 = 用伺服器第一個模型
LLM_API_KEY = os.environ.get("H3_LLM_API_KEY", "")
LLM_TIMEOUT = float(os.environ.get("H3_LLM_TIMEOUT", "180"))
LLM_THINKING = os.environ.get("H3_LLM_THINKING", "1") == "1"  # Qwen3 等推理模型先推理再作答
LLM_MAX_TOKENS = int(os.environ.get("H3_LLM_MAX_TOKENS", "16000"))  # 推理＋正文總額度

# 擴寫一律照 MiniMax 官方指南（docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md 與 _ref_en.md，2026-11-06 查證）：
# T2VA／首幀用三欄位，Ref2VA 用六段；時間點只能用 [Shot N] At MM:SS.mmm 表達（散文寫「第 4 秒」H3 會把事件擠到開頭）
EXPAND_COMMON_RULES = """General rules:
- Write the user's idea faithfully; add concrete visual detail, never change its intent. Keep actions physically plausible and paced to fit the requested duration.
- Camera motion is natural prose (e.g. The camera pushes in with small amplitude at slow speed toward ...), not stacked labels; give amplitude and speed once when the move starts, not in every sentence. On-screen text goes in double quotes.
- Spoken lines go only inside <d>[Chinese] ...</d> (or <d>[English] ...</d>), right after who speaks, e.g. The woman (S1) says, <d>[Chinese] 你好。</d> Give each speaking character a stable speaker ID (S1), (S2); characters who never speak get no ID. The tag is exactly [Chinese], never [Traditional Chinese], but the line itself is Traditional Chinese as used in Taiwan; keep the user's wording. Voiceover: "says in an off-screen voiceover", then state that the on-screen lips remain closed. Never write dialogue in the sound sections.
- If the user gives no spoken lines, write no <d> tags and no speaker IDs (do not add sentences like "no dialogue").

Shot and timing rules:
- [Shot 1] opens the clip and has no timestamp. Every later shot is written as [Shot N] At MM:SS.mmm, the shot cuts to ... (8 seconds = 00:08.000), with strictly increasing times inside the requested duration.
- Every event the user times (e.g. "at 4 seconds", "第8秒") gets its own shot starting exactly at that time. Never merge two timed events, never move an event earlier, and in the earlier shot say what is still calm or unchanged.
- An event that happens again (a second blast) is written again in full in its own shot, as its own stronger or different event.
- If the user wants a fixed camera, each timed shot cuts to the same framing (e.g. the shot cuts to the same fixed wide view of the living room, where ...) and describes the new state.
- Without timed events, use a new shot only when it brings new information (subject, space, state, viewpoint or time); otherwise use camera motion inside one shot.

Sound rules:
- overall_soundscape: 1-4 English sentences in one paragraph of the sounds people in the scene hear, concrete sources and textures, in playback order and tied to the shot events (e.g. When the second blast hits, ...). Write N/A only if the user asks for complete silence.
- non_diegetic_music: 1-3 English sentences of music only the audience hears: instruments, tempo, rhythm, dynamics; no abstract mood words; instrumental only. Write N/A if there is no music or the user asks for none."""

EXPAND_BASE_FORMAT = """Output ONLY the final prompt in English, exactly in this structure (no markdown, no explanation):

integrated_multimodal_description: [Shot 1] Live-action, cinematic, a medium-wide shot frames ... (style in plain words, then scene, subjects with concrete look, camera and action) [Shot 2] At 00:05.000, the shot cuts to ...

overall_soundscape: ...

non_diegetic_music: ...

Never output angle-bracket placeholders like <style>; the only angle-bracket tags allowed are real asset tags and <d>."""

EXPAND_T2VA_SYSTEM_PROMPT = """You write prompts for MiniMax H3, a video model that generates video with synchronized audio. This is text-only mode (T2VA): there are no reference assets, so never use <Picture>, <Video> or <Audio> tags. Introduce every subject and the setting with concrete visual detail (age, look, clothing, materials) and keep them consistent.

""" + EXPAND_BASE_FORMAT + "\n\n" + EXPAND_COMMON_RULES

# 首幀錨定句由程式加（官方原句），不讓 LLM 抄寫
FIRST_FRAME_ANCHOR = "For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced."
# 官方首尾幀開頭句：Picture 2（尾幀）對齊最後一個分鏡、片長秒數；生成時依實際秒數重寫
FIRST_LAST_ANCHOR = ("How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with the 0.00-second mark "
                     "of the target video; Picture 2 (from Shot {shot}) aligns with the {sec:.2f}-second mark of the target video.")
FIRST_LAST_RULE = ("\n\nThere is also an end frame: <Picture 2> is the exact last frame of the video. Plan the action so it ends exactly on what "
                   "<Picture 2> shows (same framing, poses and setting); keep the camera within one shot-size step between the two frames. "
                   "Use the tags <Picture 1> and <Picture 2> only.")


def _with_frame_anchor(prompt: str, seconds: float, last_frame: bool) -> str:
    """Strip any alignment sentence and prepend the official one (first frame, or first + last frame)."""
    lines = [l for l in prompt.strip().splitlines()
             if l.strip() != FIRST_FRAME_ANCHOR and not l.strip().startswith("How the reference pictures align")]
    body = "\n".join(lines).strip()
    if last_frame:
        shots = [int(n) for n in re.findall(r"\[Shot (\d+)\]", body)]
        head = FIRST_LAST_ANCHOR.format(shot=max(shots or [1]), sec=seconds)
    else:
        head = FIRST_FRAME_ANCHOR
    return head + "\n\n" + body

EXPAND_FIRST_FRAME_SYSTEM_PROMPT = """You write prompts for MiniMax H3, a video model that generates video with synchronized audio. This is first-frame mode: <Picture 1> is the exact first frame of [Shot 1]. Start [Shot 1] from what <Picture 1> shows (the subject shown in <Picture 1> ..., preserving appearance, clothing, position and setting), then describe what happens next. Do not write any alignment sentence; it is added automatically. Use no tags other than <Picture 1>.

""" + EXPAND_BASE_FORMAT + "\n\n" + EXPAND_COMMON_RULES

EXPAND_REF_SYSTEM_PROMPT = """You write prompts for MiniMax H3 in full-reference mode (Ref2VA): the video is generated from text plus reference images <Picture N>, videos <Video N> and audio <Audio N>. Only use tags for assets that exist.
Output ONLY the final prompt in English, exactly these six sections in this order, each label on its own line followed by its text (no markdown, no explanation):

subject_definitions:
<one line per item, e.g. "<Subject 1> is the young woman in <Picture 1>, with long dark hair, a blue cardigan, and a thin silver necklace." / "<Video 1> is the source video for the target video edit." / "<Audio 1> is the voice-timbre reference for <Subject 1> (S1).">

summary:
<the task type in square brackets, then one or two sentences, e.g. "[reference generation] The target video shows ..."; types: reference generation, keyframe completion, video editing (only when a <Video N> is edited), video continuation, audio reuse, audio reference, combined with " + " inside the brackets>

retention_analysis:
<one line per subject or asset, e.g. "<Subject 1> (appears in [Shot 1], [Shot 2]): fully_preserved - ..."; visual markers fully_preserved / partially_preserved / attribute_transfer / weak_reference; audio markers fully_copy / partially_copy / reference / weak_reference>

detailed_description:
<one or two sentences of style, then [Shot 1] ... [Shot 2] At MM:SS.mmm, the shot cuts to ... ; refer to subjects as <Subject N> with a short reminder of their look; 350-500 words>

overall_soundscape:
<...>

non_diegetic_music:
<...>

- When frames of a reference video are attached, describe its setting, subjects, camera and action exactly as the frames show them; never relocate or reinvent what <Video N> contains.
- When no frames of a reference video are attached, you cannot see it: do not invent its setting, subjects or action; describe it only as the user's idea does.
- Reference pictures of people give appearance only (face, hair, body, clothing). Do not carry their original background, furniture or props (tables, food, machines) into the video unless the user asks; place the subjects directly in the one setting the idea calls for, with no split screens or merging scenes. subject_definitions describe the look, not the old background.
- retention_analysis lists only what is kept from the reference (look, clothing, voice), never actions or fighting styles.
- Use 2-3 shots for clips up to 12 seconds. Every shot lasts at least 3 seconds, the last shot included, and holds only as much action as fits its length.

""" + EXPAND_COMMON_RULES

# 換人模式維持原本的段落寫法（已驗證可用），保留原片音軌，不加音效段
EXPAND_SYSTEM_PROMPT = """You write prompts for MiniMax H3, a video model that generates video with synchronized audio from reference assets.
Output ONLY the final prompt in English: one paragraph, no title, no markdown, no explanation.

Rules:
- Refer to reference images exactly as <Picture 1> ... <Picture N>, reference videos as <Video 1> ... <Video N>, reference audio as <Audio 1> ... <Audio N>. Only use tags for assets that exist.
- Describe who the subject is (tie them to their <Picture N>), what they do moment by moment, camera framing and movement, setting, lighting, and the soundscape.
- Spoken lines go inside <d>[Chinese] ...</d> (or <d>[English] ...</d>), preceded by who speaks, e.g. The woman says, <d>[Chinese] 你好。</d>
- The language tag is always exactly [Chinese] (never [Traditional Chinese] or anything else, never omitted), but the characters of the line itself are Traditional Chinese as used in Taiwan, never Simplified; keep the user's wording when they give the line. Example: <d>[Chinese] 這裡的風景很美。</d>
- Keep actions physically plausible and paced to fit the requested duration.
- Write the user's idea faithfully; add concrete visual detail, never change its intent.
- When frames of a reference video are attached, describe its setting, subjects, camera and action exactly as the frames show them; never relocate or reinvent what <Video N> contains.
- When no frames of a reference video are attached, you cannot see it: do not invent its setting, subjects or action; describe it only as the user's idea does."""

EXPAND_SWAP_RULES = """Character swap mode: <Video 1> is the source performance, <Picture 1> is the new character.
- Start with: Replace the [describe the person in <Video 1>] in <Video 1> with the character from <Picture 1>.
- State to keep the reference character's face, hair, body and clothing from <Picture 1> (unless the user says otherwise); describe that look briefly if the image is attached.
- Follow the source performance's pose, gaze, expression, movement and timing; describe the actions concretely, in the order the frames show them.
- Preserve the scene, camera, other people and the original audio of <Video 1>.
- This is a replacement from the first frame, not a transformation: never describe dissolving, morphing or one figure turning into another.
- Do not invent dialogue; the original audio is kept.
- Do not invent exact timestamps, prop types or outcomes that neither the frames nor the user's idea show."""

# 換人＋換聲：有 <Audio> 時後端不送原片音軌（bench.py／notebook 的 USE_VIDEO_AUDIO），提示詞要改要求 <Audio 1> 音色
EXPAND_SWAP_VOICE_RULES = """Voice swap: <Audio 1> is attached, so the replaced person also takes the voice of <Audio 1>; the original voice of <Video 1> is NOT kept.
These rules override the original-audio rules above.
- Add right after the opening sentence: Replace the original voice with the voice of <Audio 1>.
- Write the person's speech as: S1 speaks with the exact vocal timbre, pitch, and accent of <Audio 1>, saying, <d>[Chinese] line</d>. Use the lines from the user's idea; if none are given, keep the speech timing of <Video 1> and write short lines that fit the mouth movement.
- Keep the scene, camera and other people of <Video 1>; describe the ambient sound in overall_soundscape instead of saying the original audio is kept.
- When the assets list when speech is heard in <Video 1>, the new lines must be spoken at those same times so they match the mouth movement: begin the sentence that carries each line with its start time, e.g. At 00:00.000, he smiles at the camera and speaks. The man (S1) speaks with the exact vocal timbre, pitch, and accent of <Audio 1>, saying, <d>[Chinese] …</d> Put each line in the order of the speech spans, and put actions that happen after the speech after it. This overrides the rule against inventing timestamps."""

LLM_VISION = os.environ.get("H3_LLM_VISION", "1") == "1"  # 把參考圖與影片畫面一起送給支援看圖的 LLM
LLM_VIDEO_FRAMES = 6


class ExpandPromptRequest(BaseModel):
    idea: str
    current_prompt: Optional[str] = ""
    image_count: int = 0
    video_count: int = 0
    audio_count: int = 0
    character_swap: bool = False
    t2va: bool = False
    mode: Optional[str] = None  # ref2va / fl2va / t2va
    has_last_frame: bool = False  # FL2VA 有尾幀
    duration_seconds: float = 12
    image_paths: Optional[List[str]] = []
    video_path: Optional[str] = None


def _upload_file(path: Optional[str]) -> Optional[Path]:
    """Only read files the user uploaded (or generated) through Studio."""
    if not path:
        return None
    p = Path(path)
    if not p.is_absolute():
        p = UPLOADS_DIR / p.name
    p = p.resolve()
    if p.is_file() and any(p.is_relative_to(d.resolve()) for d in (UPLOADS_DIR, OUTPUTS_DIR)):
        return p
    return None


def _jpeg_data_url(frame, max_side: int = 768) -> str:
    import base64
    h, w = frame.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1.0:
        frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


def _speech_spans(video: Path) -> List[tuple]:
    """原片音軌中有人聲的時段（秒）。換聲時 LLM 聽不到原片，台詞沒寫時間點就會被 H3 排到片尾，和原片嘴型對不上。"""
    import subprocess
    import numpy as np
    exe = shutil.which("ffmpeg")
    if not exe:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
    proc = subprocess.run([exe, "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                          capture_output=True, timeout=60)
    x = np.frombuffer(proc.stdout, np.int16).astype(np.float32)
    hop = 800  # 50 ms
    if proc.returncode != 0 or len(x) < hop:
        return []
    rms = np.sqrt((x[: len(x) // hop * hop].reshape(-1, hop) ** 2).mean(axis=1))
    loud = rms > max(300.0, 0.2 * float(np.percentile(rms, 95)))
    spans: List[list] = []
    for i, on in enumerate(loud):
        t = i * hop / 16000
        if not on:
            continue
        if spans and t - spans[-1][1] <= 0.4:  # 句中短停頓併成同一段
            spans[-1][1] = t + 0.05
        else:
            spans.append([t, t + 0.05])
    return [(round(a, 1), round(b, 1)) for a, b in spans if b - a >= 0.3]


def _cv2_imread(path: Optional[Path]):
    """Read an image with OpenCV, supporting non-ASCII (e.g. Chinese) paths on Windows."""
    if not path or cv2 is None:
        return None
    import numpy as np
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
        return cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None
    except Exception:
        return None


def _vision_parts(req: "ExpandPromptRequest") -> tuple:
    """Reference images and evenly spaced video frames as chat image parts, plus the video length."""
    parts: List[dict] = []
    video_seconds = None
    if cv2 is None:
        return parts, video_seconds
    for index, path in enumerate((req.image_paths or [])[:4], start=1):
        p = _upload_file(path)
        image = _cv2_imread(p)
        if image is not None:
            parts += [{"type": "text", "text": f"<Picture {index}>:"},
                      {"type": "image_url", "image_url": {"url": _jpeg_data_url(image)}}]
    video = _upload_file(req.video_path)
    if video:
        cap = cv2.VideoCapture(str(video))
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 24
        if total > 0:
            video_seconds = total / fps
            parts.append({"type": "text", "text": f"Frames of <Video 1> in order ({video_seconds:.1f} s long):"})
            for i in range(LLM_VIDEO_FRAMES):
                index = int(i * (total - 1) / (LLM_VIDEO_FRAMES - 1))
                cap.set(cv2.CAP_PROP_POS_FRAMES, index)
                ok, frame = cap.read()
                if ok:
                    parts += [{"type": "text", "text": f"t={index / fps:.1f}s"},
                              {"type": "image_url", "image_url": {"url": _jpeg_data_url(frame)}}]
        cap.release()
    return parts, video_seconds


class LLMTruncated(RuntimeError):
    """LLM 輸出到 max_tokens 被截斷（多半是推理吃光額度），半截提示詞不能拿去生成。"""


def _llm_chat(messages: List[Dict[str, Any]], thinking: Optional[bool] = None) -> str:
    import urllib.request
    import re

    def call(path: str, payload: Optional[dict] = None) -> dict:
        headers = {"Content-Type": "application/json"}
        if LLM_API_KEY:
            headers["Authorization"] = f"Bearer {LLM_API_KEY}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(LLM_BASE_URL + path, data=data, headers=headers)
        with urllib.request.urlopen(request, timeout=LLM_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))

    thinking = LLM_THINKING if thinking is None else thinking
    model = LLM_MODEL or call("/models")["data"][0]["id"]
    result = call("/chat/completions", {
        "model": model,
        "messages": messages,
        "temperature": 0.7,
        # 推理與正文共用額度：8000 曾把 Ref2VA 正文截掉（聲音段全沒了），推理模式放寬到 16000
        "max_tokens": LLM_MAX_TOKENS if thinking else 3000,
        "chat_template_kwargs": {"enable_thinking": thinking},
    })
    choice = result["choices"][0]
    if choice.get("finish_reason") == "length":
        raise LLMTruncated("LLM 輸出被截斷（max_tokens 不足）。")
    text = (choice["message"].get("content") or "").strip()
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if not text:
        raise RuntimeError("LLM 沒有回傳內容。")
    return text


@app.post("/api/expand_prompt")
def expand_prompt(req: ExpandPromptRequest):
    """Expand a short idea (or refine the current prompt) into a full H3 prompt via an LLM."""
    if not req.idea.strip() and not (req.current_prompt or "").strip():
        raise HTTPException(status_code=400, detail="請先輸入構想或現有提示詞。")
    parts, video_seconds = _vision_parts(req) if LLM_VISION else ([], None)
    assets = (f"Available assets: {req.image_count} image(s), {req.video_count} video(s), "
              f"{req.audio_count} audio clip(s). Requested duration: {req.duration_seconds:g} seconds.")
    if video_seconds:
        assets += f" <Video 1> is {video_seconds:.1f} seconds long."
    mode = "t2va" if req.t2va else (req.mode or "ref2va")
    first_frame = mode == "fl2va" and req.image_count > 0 and not req.character_swap
    if req.character_swap:
        system = EXPAND_SYSTEM_PROMPT + "\n\n" + EXPAND_SWAP_RULES
    elif mode == "t2va":
        system = EXPAND_T2VA_SYSTEM_PROMPT
    elif first_frame:
        system = EXPAND_FIRST_FRAME_SYSTEM_PROMPT
        if req.has_last_frame:
            system = system.replace(" Use no tags other than <Picture 1>.", "") + FIRST_LAST_RULE
    else:
        system = EXPAND_REF_SYSTEM_PROMPT
    if req.character_swap and req.audio_count > 0:
        system += "\n\n" + EXPAND_SWAP_VOICE_RULES
        video = _upload_file(req.video_path)
        try:
            spans = _speech_spans(video) if video else []
        except Exception:
            spans = []
        if spans:
            assets += " Speech is heard in <Video 1> at: " + ", ".join(f"{a:.1f}-{b:.1f} s" for a, b in spans) + "."
    user = assets + "\n\nUser idea (may be in Chinese):\n" + (req.idea.strip() or "(none)")
    if (req.current_prompt or "").strip():
        user += "\n\nCurrent prompt to improve (keep what still fits the idea):\n" + req.current_prompt.strip()
    text_only = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    used_vision = bool(parts)
    with_vision = [text_only[0], {"role": "user", "content": [{"type": "text", "text": user}, *parts]}]

    def ask(thinking: Optional[bool] = None) -> str:
        nonlocal used_vision
        if used_vision:
            try:
                return _llm_chat(with_vision, thinking)
            except LLMTruncated:
                raise
            except Exception:
                # LLM 不支援看圖時退回純文字
                used_vision = False
        return _llm_chat(text_only, thinking)

    # 換人模式是單段落，其餘模式都必須有聲音段；缺了代表輸出不完整
    required = [] if req.character_swap else ["overall_soundscape:", "non_diegetic_music:"]
    if mode not in ("t2va",) and not first_frame and not req.character_swap:
        required += ["subject_definitions:", "detailed_description:"]
    try:
        try:
            prompt = ask()
        except LLMTruncated:
            prompt = ask(thinking=False)  # 推理吃光額度時，關掉推理重寫一次
        missing = [k for k in required if k not in prompt]
        if missing:
            prompt = ask(thinking=False)
            missing = [k for k in required if k not in prompt]
            if missing:
                raise RuntimeError(f"輸出缺少段落 {', '.join(missing)}，請再按一次擴寫。")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"LLM 擴寫失敗（{LLM_BASE_URL}）：{exc}")
    if first_frame:
        prompt = _with_frame_anchor(prompt, req.duration_seconds, req.has_last_frame)
    return {"ok": True, "prompt": prompt, "used_vision": used_vision}


class ShotItem(BaseModel):
    start_seconds: float
    description: str
    dialogue: Optional[str] = ""
    speaker: Optional[str] = "The subject (S1)"


class Ref2VAPromptRequest(BaseModel):
    subject_definitions: str
    summary: str
    retention_analysis: str
    shots: List[ShotItem]
    overall_soundscape: str
    non_diegetic_music: str
    image_count: int
    duration_seconds: float
    detailed_description: Optional[str] = ""


@app.post("/api/compose_prompt")
def compose_prompt(req: Ref2VAPromptRequest):
    """Compose and validate structured Ref2VA prompt using skill runner."""
    try:
        shots_data = [shot.model_dump() for shot in req.shots]
        prompt = runner.compose_ref2va_prompt(
            subject_definitions=req.subject_definitions,
            summary=req.summary,
            retention_analysis=req.retention_analysis,
            shots=shots_data,
            overall_soundscape=req.overall_soundscape,
            non_diegetic_music=req.non_diegetic_music,
            image_count=req.image_count,
            duration_seconds=req.duration_seconds,
            detailed_description=req.detailed_description or "",
        )
        return {"ok": True, "prompt": prompt}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


class GenerateRequest(BaseModel):
    title: Optional[str] = "MiniMax Video"
    mode: Optional[str] = "ref2va"
    reference_images: List[str] = []
    reference_audios: Optional[List[str]] = []
    reference_videos: Optional[List[str]] = []
    character_swap: bool = False
    aspect: Optional[str] = "landscape"
    text_encoder: Optional[str] = "heretic"
    first_frame_fit: Optional[str] = "crop"
    last_frame_image: Optional[str] = None  # FL2VA 尾幀
    prompt: str
    idea: Optional[str] = None  # 擴寫前的原始構想，只存進歷史紀錄，不送 H3
    duration_seconds: int = 12
    gpu: str = "A100"
    high_mem: bool = True
    timeout: int = 1500
    seed: Optional[int] = None
    output_name: Optional[str] = None
    backend: Optional[str] = "spark"
    resolution: Optional[str] = "draft"


def _job_settings(job: dict) -> dict:
    """Inputs worth keeping next to an output: the prompt and what it was generated from."""
    names = lambda paths: [Path(p).name for p in paths or []]
    return {
        "idea": job.get("idea"),
        "prompt": job.get("prompt"),
        "mode": job.get("mode"),
        "character_swap": job.get("character_swap", False),
        "aspect": job.get("aspect"),
        "text_encoder": job.get("text_encoder", "official"),
        "first_frame_fit": job.get("first_frame_fit"),
        "resolution": "draft_fast" if job.get("fast_steps") else job.get("resolution", "draft"),
        "requested_seconds": job.get("duration_seconds"),
        "reference_images": names(job.get("reference_images")),
        "reference_audios": names(job.get("reference_audios")),
        "reference_videos": names(job.get("reference_videos")),
        "last_frame_image": Path(job["last_frame_image"]).name if job.get("last_frame_image") else None,
    }


def _begin_run(task: str, backend: str = "colab") -> None:
    """Mark a new run before its thread starts, so the first status poll doesn't
    read the previous run's finished progress file and stop polling."""
    PROGRESS_FILE.unlink(missing_ok=True)
    # run 編號：中斷後立刻重新生成時，舊任務的背景執行緒結束得比較晚，不能讓它改到新任務的狀態
    current_state.update(run=current_state.get("run", 0) + 1, is_running=True, task=task, status="starting", stage=1, error=None,
                         backend=backend, stage_label=f"準備 {BACKEND_LABELS[backend]} GPU", log_tail=["[*] 準備啟動新的生成任務..."])


def _background_worker(manifest_data: dict, gpu: str, high_mem: bool, timeout: int, backend: str = "colab"):
    global current_state
    run = current_state.get("run")

    def superseded() -> bool:
        return current_state.get("run") != run or current_state["status"] in ("stopped", "cancelled")

    manifest_path = BASE_DIR / f".manifest_{uuid.uuid4().hex[:8]}.json"
    manifest_path.write_text(json.dumps(manifest_data, ensure_ascii=False, indent=2), encoding="utf-8")

    current_state["is_running"] = True
    current_state["task"] = "single"
    current_state["status"] = "starting"
    current_state["stage"] = 1
    current_state["stage_label"] = f"準備 {BACKEND_LABELS[backend]} GPU"
    current_state["error"] = None
    current_state["log_tail"] = [f"[*] 正在準備 {BACKEND_LABELS[backend]} 執行環境..."]

    try:
        result = runner.run_batch(
            manifest_path,
            session=None,
            gpu=gpu,
            high_mem=high_mem,
            stop_on_complete=True,
            progress_path=PROGRESS_FILE,
            output_dir=OUTPUTS_DIR,
            exec_timeout=timeout,
            transport=BACKENDS[backend],
        )
        if not superseded():
            current_state["status"] = result.get("status", "completed")
            current_state["is_running"] = False
            current_state["stage"] = 5
            current_state["stage_label"] = "影片已完成並下載至本地"
            current_state["log_tail"].append(f"[*] 批次生成完成，{BACKEND_LABELS[backend]} 已釋放。")

        # Save metadata for history（連同提示詞與輸入設定，方便事後檢討與重現）
        settings = {j["id"]: _job_settings(j) for j in manifest_data["jobs"]}
        for job in result.get("jobs", []):
            meta_file = OUTPUTS_DIR / f"{Path(job['output']).stem}.json"
            meta = {**job, **settings.get(job.get("id"), {})}
            meta_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    except Exception as exc:
        if superseded():
            return
        current_state["status"] = "failed"
        current_state["error"] = str(exc)
        current_state["is_running"] = False
        current_state["stage"] = 0
        current_state["stage_label"] = "生成中斷"
        current_state["log_tail"].append(f"錯誤：{exc}")
    finally:
        manifest_path.unlink(missing_ok=True)


@app.post("/api/generate")
def start_generation(req: GenerateRequest):
    """Trigger MiniMax H3 reference-to-video generation."""
    global active_generation_thread
    with generation_lock:
        if current_state["is_running"]:
            raise HTTPException(status_code=400, detail="另一個影片生成任務正在進行中。")
        _backend(req.backend)

        mode_val = str(req.mode or "").lower()
        mode_val = "t2va" if mode_val == "t2va" else "first_frame" if mode_val in ("fl2va", "first_frame") else "reference"
        if mode_val == "t2va":
            if req.reference_images or req.reference_videos or req.character_swap:
                raise HTTPException(status_code=400, detail="T2VA 純文字模式不使用參照圖片或影片。")
        elif not (1 <= len(req.reference_images) <= 9):
            raise HTTPException(status_code=400, detail="需要提供 1 到 9 張參照圖片。")

        if not (4 <= req.duration_seconds <= 15):
            raise HTTPException(status_code=400, detail="影片秒數必須介於 4 到 15 秒之間。")

        # Resolve image paths
        resolved_images = []
        for img in req.reference_images:
            p = Path(img)
            if not p.is_absolute():
                p = UPLOADS_DIR / p.name
            if not p.is_file():
                raise HTTPException(status_code=400, detail=f"找不到參照圖片：{img}")
            resolved_images.append(str(p))

        # Resolve audio paths
        resolved_audios = []
        for aud in (req.reference_audios or []):
            ap = Path(aud)
            if not ap.is_absolute():
                ap = UPLOADS_DIR / ap.name
            if ap.is_file():
                resolved_audios.append(str(ap))

        # Resolve video paths (<Video 1>–<Video 3>)
        resolved_videos = []
        for vid in (req.reference_videos or []):
            vp = Path(vid)
            if not vp.is_absolute():
                vp = UPLOADS_DIR / vp.name
            if not vp.is_file():
                raise HTTPException(status_code=400, detail=f"找不到參照影片：{vid}")
            resolved_videos.append(str(vp))
        if len(resolved_videos) > 3:
            raise HTTPException(status_code=400, detail="最多 3 支參照影片。")
        # 官方限制：參照影片合計 ≤ 15 秒（留 0.1 秒給影格取整誤差）
        if len(resolved_videos) > 1:
            total = sum(_video_duration(Path(v)) for v in resolved_videos)
            if total > 15.1:
                raise HTTPException(status_code=400, detail=f"參照影片總長 {total:.1f} 秒，超過 15 秒上限，請裁短或減少支數。")
        if req.character_swap and not resolved_videos:
            raise HTTPException(status_code=400, detail="換人模式需要上傳一支原片。")

        # 尾幀（官方首尾幀）：只有 FL2VA；Spark bench.py 與 Colab notebook 都接到 last_frame
        last_frame = None
        prompt = req.prompt
        if req.last_frame_image:
            if mode_val != "first_frame" or req.character_swap:
                raise HTTPException(status_code=400, detail="尾幀只能用在 FL2VA 首幀模式。")
            lp = _upload_file(req.last_frame_image)
            if not lp:
                raise HTTPException(status_code=400, detail=f"找不到尾幀圖片：{req.last_frame_image}")
            last_frame = str(lp)
            prompt = _with_frame_anchor(prompt, req.duration_seconds, True)

        job_id = f"job_{int(time.time())}_{uuid.uuid4().hex[:4]}"
        output_name = req.output_name or f"h3_{job_id}"
        if not output_name.endswith(".mp4"):
            output_name += ".mp4"

        manifest_data = {
            "jobs": [
                {
                    "id": job_id,
                    "title": req.title or "MiniMax H3 Video",
                    "mode": mode_val,
                    "reference_images": resolved_images,
                    "reference_audios": resolved_audios,
                    "reference_videos": resolved_videos,
                    "character_swap": req.character_swap,
                    "aspect": "portrait" if req.aspect == "portrait" else "landscape",
                    "text_encoder": req.text_encoder or "heretic",
                    "first_frame_fit": req.first_frame_fit or "crop",
                    # Colab 一律 1376×768；草稿只在 Spark 上有效
                    "resolution": "full" if (req.backend or "spark") == "colab" or req.resolution == "full" else "draft",
                    # 「草稿 2 步」：只在 Spark 草稿有效（2026-11-13 實測推論約 80 秒，畫面偏軟）
                    "fast_steps": 2 if (req.backend or "spark") == "spark" and req.resolution == "draft_fast" else None,
                    "last_frame_image": last_frame,
                    "prompt": prompt,
                    "idea": req.idea or None,  # runner 不讀這欄，只給歷史紀錄
                    "duration_seconds": req.duration_seconds,
                    "seed": req.seed if req.seed is not None else int(time.time()) % 1000000,
                    "output_name": output_name,
                }
            ]
        }

        backend = req.backend or "spark"
        _begin_run("single", backend)
        active_generation_thread = threading.Thread(
            target=_background_worker,
            args=(manifest_data, req.gpu, req.high_mem, req.timeout, backend),
            daemon=True,
        )
        active_generation_thread.start()
        return {"ok": True, "job_id": job_id, "message": f"任務已排入 {BACKEND_LABELS[backend]} 佇列"}


# 長片分段換人：原片切成 ≤ 8 秒的段落，依序換人（上一段結尾畫面當下一段的接續參考），最後接成一支
LONG_SWAP_MAX_SEGMENT = 8.0
LONG_SWAP_CONTINUITY = (
    " The video starts exactly like <Picture {n}>: same person, same pose, same framing and lighting;"
    " <Picture {n}> is only a continuity frame, the character identity still comes from <Picture 1>."
)


class LongSwapRequest(BaseModel):
    title: Optional[str] = "Long Character Swap"
    reference_images: List[str]
    reference_audios: Optional[List[str]] = []  # 換聲：每段都帶同一組 <Audio>
    source_video: str
    aspect: Optional[str] = "landscape"
    text_encoder: Optional[str] = "heretic"
    prompt: str
    idea: Optional[str] = None  # 擴寫前的原始構想，只存進歷史紀錄
    gpu: str = "A100"
    high_mem: bool = True
    timeout: int = 1500
    seed: Optional[int] = None
    backend: Optional[str] = "spark"
    resolution: Optional[str] = "draft"


def _ffmpeg_path() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        try:  # requirements 已有 imageio-ffmpeg，沒裝系統 ffmpeg 時用它附的
            import imageio_ffmpeg
            return imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            raise RuntimeError("找不到 ffmpeg，分段換人需要 ffmpeg 切段與合併（請安裝並加入 PATH）。")
    return path


def _run_ffmpeg(args: List[str]) -> None:
    import subprocess
    proc = subprocess.run([_ffmpeg_path(), "-v", "error", "-y", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg 失敗：{proc.stderr.strip()[-400:]}")


def _video_duration(path: Path) -> float:
    cap = cv2.VideoCapture(str(path))
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT)
    fps = cap.get(cv2.CAP_PROP_FPS) or 0
    cap.release()
    if frames <= 0 or fps <= 0:
        raise RuntimeError(f"無法讀取影片長度：{path.name}")
    return frames / fps


def _frame_at(video: Path, seconds: float, out_path: Path) -> None:
    """Save the frame shown at `seconds` (the segment's cut point, not the generated tail)."""
    cap = cv2.VideoCapture(str(video))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, min(total - 1, round(seconds * fps) - 1)))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError(f"無法擷取接續畫面：{video.name}")
    cv2.imwrite(str(out_path), frame)


def plan_segments(duration: float) -> List[tuple]:
    count = max(1, int(-(-duration // LONG_SWAP_MAX_SEGMENT)))
    length = duration / count
    return [(i * length, length) for i in range(count)]


def _long_swap_worker(req: LongSwapRequest, images: List[str], source: Path, segments: List[tuple]):
    global current_state
    run_id = f"long_{int(time.time())}_{uuid.uuid4().hex[:4]}"
    work = UPLOADS_DIR / run_id
    work.mkdir(parents=True, exist_ok=True)
    session = f"h3-{run_id}".replace("_", "-")
    seed = req.seed if req.seed is not None else int(time.time()) % 1000000
    audios = list(req.reference_audios or [])
    run = current_state.get("run")
    outputs: List[Path] = []
    transport = _backend(req.backend)

    current_state.update({
        "is_running": True, "task": "long_swap", "status": "starting", "stage": 1, "error": None,
        "session": session, "segment": 0, "segment_count": len(segments), "jobs": [],
        "stage_label": f"準備 {BACKEND_LABELS[transport.name]} GPU",
        "log_tail": [f"[*] 長片分段換人：{len(segments)} 段，每段約 {segments[0][1]:.1f} 秒"],
    })
    try:
        transport.start(session, req.gpu, req.high_mem)
        continuity: Optional[Path] = None
        for index, (start, length) in enumerate(segments):
            if not current_state["is_running"]:
                raise RuntimeError("任務已取消。")
            current_state["segment"] = index + 1
            current_state["status"] = "running"
            clip = work / f"source_{index + 1:02d}.mp4"
            _run_ffmpeg(["-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(source),
                         "-c:v", "libx264", "-crf", "18", "-c:a", "aac", str(clip)])

            refs = list(images)
            prompt = req.prompt
            if continuity is not None:
                refs.append(str(continuity))
                prompt += LONG_SWAP_CONTINUITY.format(n=len(refs))
            job_id = f"{run_id}_seg{index + 1:02d}"
            manifest = {"jobs": [{
                "id": job_id,
                "title": f"{req.title} {index + 1}/{len(segments)}",
                "mode": "reference",
                "reference_images": refs,
                "reference_audios": audios,
                "reference_videos": [str(clip)],
                "character_swap": True,
                "aspect": "portrait" if req.aspect == "portrait" else "landscape",
                "text_encoder": req.text_encoder or "heretic",
                "resolution": "full" if transport.name == "colab" or req.resolution == "full" else "draft",
                "fast_steps": 2 if transport.name == "spark" and req.resolution == "draft_fast" else None,
                "prompt": prompt,
                "idea": req.idea or None,
                # 生成長度會向上對齊；要求整數秒向上取整，合併時再裁回原片段長度以保持時間軸同步
                "duration_seconds": max(4, int(-(-length // 1))),
                "seed": seed,
                "output_name": f"{job_id}.mp4",
            }]}
            manifest_path = BASE_DIR / f".manifest_{job_id}.json"
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            try:
                result = runner.run_batch(
                    manifest_path, session=session, gpu=req.gpu, high_mem=req.high_mem,
                    stop_on_complete=False, progress_path=PROGRESS_FILE, output_dir=OUTPUTS_DIR,
                    exec_timeout=req.timeout, transport=transport,
                )
            finally:
                manifest_path.unlink(missing_ok=True)
            job = next((j for j in result.get("jobs", []) if j.get("status") == "completed"), None)
            if not job:
                raise RuntimeError(result.get("error") or f"第 {index + 1} 段生成失敗。")
            output = Path(job["output"])
            meta = {**job, **_job_settings(manifest["jobs"][0])}
            (OUTPUTS_DIR / f"{output.stem}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            outputs.append(output)
            current_state["log_tail"].append(f"[*] 第 {index + 1}/{len(segments)} 段完成")
            if index + 1 < len(segments):
                continuity = work / f"continuity_{index + 1:02d}.png"
                _frame_at(output, length, continuity)

        current_state["status"] = "merging"
        final = OUTPUTS_DIR / f"{run_id}_full.mp4"
        inputs: List[str] = []
        chains = []
        for i, (path, (_, length)) in enumerate(zip(outputs, segments)):
            inputs += ["-i", str(path)]
            chains.append(f"[{i}:v]trim=0:{length:.3f},setpts=PTS-STARTPTS[v{i}];"
                          f"[{i}:a]atrim=0:{length:.3f},asetpts=PTS-STARTPTS[a{i}]")
        joined = "".join(f"[v{i}][a{i}]" for i in range(len(outputs)))
        graph = ";".join(chains) + f";{joined}concat=n={len(outputs)}:v=1:a=1[v][a]"
        _run_ffmpeg([*inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
                     "-c:v", "libx264", "-crf", "18", "-c:a", "aac", str(final)])
        meta = {"id": run_id, "title": req.title, "status": "completed", "output": str(final),
                "segments": [str(p) for p in outputs], "seed": seed, "finished_at": runner.now_iso(),
                "idea": req.idea or None, "prompt": req.prompt, "character_swap": True, "aspect": req.aspect,
                "text_encoder": req.text_encoder or "heretic",
                "reference_images": [Path(p).name for p in images], "source_video": source.name}
        (OUTPUTS_DIR / f"{final.stem}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        current_state["jobs"] = [meta]
        current_state["status"] = "completed"
        current_state["log_tail"].append(f"[*] 已合併 {len(outputs)} 段：{final.name}")
    except Exception as exc:
        if current_state.get("run") == run:
            if current_state["status"] not in ("cancelled", "stopped"):
                current_state["status"] = "failed"
                current_state["error"] = str(exc)
            current_state["log_tail"].append(f"錯誤：{exc}")
    finally:
        try:
            transport.stop(session)
        except Exception:
            transport.emergency_stop(session)
        if current_state.get("run") == run:
            current_state["is_running"] = False
        shutil.rmtree(work, ignore_errors=True)


@app.post("/api/generate_long_swap")
def start_long_swap(req: LongSwapRequest):
    """Character-swap a source video longer than one H3 clip by chaining short segments."""
    global active_generation_thread
    with generation_lock:
        if current_state["is_running"]:
            raise HTTPException(status_code=400, detail="另一個影片生成任務正在進行中。")
        _backend(req.backend)
        if cv2 is None:
            raise HTTPException(status_code=500, detail="OpenCV (cv2) is not installed.")
        try:
            _ffmpeg_path()
        except RuntimeError as exc:
            raise HTTPException(status_code=500, detail=str(exc))
        if not (1 <= len(req.reference_images) <= 8):
            raise HTTPException(status_code=400, detail="需要 1 到 8 張參照圖片（保留一格給接續畫面）。")

        images = []
        for img in req.reference_images:
            p = Path(img)
            if not p.is_absolute():
                p = UPLOADS_DIR / p.name
            if not p.is_file():
                raise HTTPException(status_code=400, detail=f"找不到參照圖片：{img}")
            images.append(str(p))
        source = Path(req.source_video)
        if not source.is_absolute():
            source = UPLOADS_DIR / source.name
        if not source.is_file():
            raise HTTPException(status_code=400, detail=f"找不到原片：{req.source_video}")
        if len(req.reference_audios or []) > 3:
            raise HTTPException(status_code=400, detail="最多 3 段音訊。")
        resolved_audios = []
        for aud in req.reference_audios or []:
            ap = Path(aud)
            if not ap.is_absolute():
                ap = UPLOADS_DIR / ap.name
            if not ap.is_file():
                raise HTTPException(status_code=400, detail=f"找不到音訊：{aud}")
            resolved_audios.append(str(ap))
        req.reference_audios = resolved_audios

        duration = _video_duration(source)
        if duration < 4:
            raise HTTPException(status_code=400, detail="原片至少要 4 秒。")
        segments = plan_segments(duration)

        _begin_run("long_swap", req.backend or "spark")
        active_generation_thread = threading.Thread(
            target=_long_swap_worker, args=(req, images, source, segments), daemon=True,
        )
        active_generation_thread.start()
        return {"ok": True, "segments": len(segments), "segment_seconds": round(segments[0][1], 2),
                "message": f"已排入 {len(segments)} 段換人任務"}


@app.post("/api/cancel")
def cancel_generation():
    """Immediately abort current task and terminate remote Colab VM."""
    global current_state
    session = current_state.get("session")
    if not session and PROGRESS_FILE.is_file():
        try:
            p = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
            session = p.get("session")
        except Exception:
            pass

    current_state["is_running"] = False
    current_state["status"] = "cancelled"
    current_state["stage"] = 0
    label = BACKEND_LABELS.get(current_state.get("backend") or "colab")
    current_state["stage_label"] = f"任務已手動取消，{label} 已釋放"
    current_state["log_tail"].append(f"[*] 🛑 手動取消任務，正在強制釋放 {label}...")

    if session:
        _active_backend().emergency_stop(session)

    return {"ok": True, "message": f"任務已中止並釋放 {label}。"}


@app.get("/api/status")
def get_status():
    """Poll live progress, stage, logs and outputs."""
    progress = {}
    if PROGRESS_FILE.is_file():
        try:
            progress = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass

    status_str = progress.get("status") or current_state["status"]
    # 手動停止／取消後，進度檔仍停在中斷前的狀態；以使用者的操作為準
    manually_stopped = current_state["status"] in ("stopped", "cancelled")
    if manually_stopped:
        status_str = current_state["status"]
    long_swap = current_state.get("task") in ("long_swap", "shotswap")
    if long_swap:
        # 每段 run_batch 都會把進度檔寫成 completed；整體結果以長片 worker 的狀態為準
        if not current_state["is_running"] or current_state["status"] in ("starting", "merging"):
            status_str = current_state["status"]
        elif status_str in ("completed", "failed", "partial"):
            status_str = "running"

    # Compute stages 1-5
    backend_label = BACKEND_LABELS.get(current_state.get("backend") or "colab")
    stage = current_state["stage"]
    stage_label = current_state["stage_label"]
    progress_percent = 0

    if status_str == "starting":
        stage = 1
        stage_label = f"1/5 準備 {backend_label} GPU"
        progress_percent = 20
    elif status_str == "uploading":
        stage = 2
        stage_label = f"2/5 上傳多模態素材至 {backend_label}"
        progress_percent = 40
    elif status_str in ("running", "generating"):
        stage = 3
        stage_label = f"3/5 MiniMax H3 取樣推論中（{backend_label}）"
        progress_percent = 75
    elif status_str == "downloading":
        stage = 4
        stage_label = "4/5 下載高畫質 MP4 成果"
        progress_percent = 90
    elif status_str == "completed":
        stage = 5
        stage_label = f"5/5 完成！{backend_label} 已釋放"
        progress_percent = 100
    elif status_str == "failed":
        stage = 0
        stage_label = "任務失敗"
        progress_percent = 100
    elif status_str == "merging":
        stage = 4
        stage_label = "4/5 合併各段影片"
        progress_percent = 95
    elif status_str in ("cancelled", "stopped"):
        stage = 0
        stage_label = current_state["stage_label"]

    jobs = progress.get("jobs", [])
    log_tail = progress.get("log_tail", current_state["log_tail"])
    if manually_stopped and not long_swap:
        log_tail = (log_tail + current_state["log_tail"][-2:])[-30:]
    if long_swap:
        if current_state["is_running"] and current_state.get("segment"):
            stage_label = f"第 {current_state['segment']}/{current_state['segment_count']} 段 · {stage_label}"
        jobs = current_state["jobs"]
        log_tail = (current_state["log_tail"] + progress.get("log_tail", [])[-15:])[-30:]

    return {
        "ok": True,
        "is_running": current_state["is_running"],
        "status": status_str,
        "stage": stage,
        "stage_label": stage_label,
        "progress_percent": progress_percent,
        "session": progress.get("session") or current_state["session"],
        "gpu": progress.get("gpu"),
        "backend": current_state.get("backend") or "colab",
        "jobs": jobs,
        "log_tail": log_tail,
        "updated_at": progress.get("updated_at") or current_state["updated_at"],
        "error": current_state["error"] or progress.get("error"),
    }


@app.post("/api/stop")
def stop_generation():
    """Stop active Colab session immediately to prevent extra billing."""
    global current_state
    session = current_state.get("session")
    if PROGRESS_FILE.is_file():
        try:
            data = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
            session = session or data.get("session")
        except Exception:
            pass

    transport = _active_backend()
    if session:
        try:
            transport.stop(session)
        except Exception as e:
            transport.emergency_stop(session)

    current_state["is_running"] = False
    current_state["status"] = "stopped"
    current_state["stage_label"] = "已手動停止"
    current_state["log_tail"].append(f"[*] 已發送停止信號，{BACKEND_LABELS[transport.name]} 已釋放。")
    return {"ok": True, "message": "Session stopped."}


@app.get("/api/history")
def get_history():
    """Retrieve all previously generated videos."""
    videos = []
    for mp4 in sorted(OUTPUTS_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
        meta_file = mp4.with_suffix(".json")
        meta = {}
        if meta_file.is_file():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        videos.append({
            "filename": mp4.name,
            "url": f"/outputs/{mp4.name}",
            "size_mb": round(mp4.stat().st_size / (1024 * 1024), 2),
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mp4.stat().st_mtime)),
            "metadata": meta,
        })
    return {"ok": True, "videos": videos}


# 鏡頭分段換人 v2（/shotswap 頁面與 /api/shotswap/*）；舊的長片分段換人保留為快速模式
# `python app.py` 會先以 __main__ 跑一次，再由 uvicorn 以 "app" 匯入一次；只在後者註冊，
# 否則會有兩個排隊器各自拿不同的 generation_lock，可能同時佔用 Spark。
if __name__ != "__main__":
    import shotswap  # noqa: E402

    shotswap.register(app, sys.modules[__name__])


if __name__ == "__main__":
    import uvicorn
    print("\n" + "=" * 60)
    print("[*] MiniMax H3 Colab Studio 2.0 launching at: http://localhost:7860")
    print("=" * 60 + "\n")
    uvicorn.run("app:app", host="0.0.0.0", port=7860, reload=False)
