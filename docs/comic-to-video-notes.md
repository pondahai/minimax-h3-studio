# 漫畫轉影片：踩坑與試驗紀錄（歷史參考）

> 每集照做的步驟在 [comic-to-video-runbook.md](comic-to-video-runbook.md)。本檔是各步驟的來由、試驗經過與踩坑表，平常不用從頭讀；查某一步「為什麼這樣做」時再翻。

首次實作：2026-10-29，社子文教基金會「科學天地／自然小探險隊」《蝴蝶生命循環》（7 格）→ 約 119 秒草稿影片
程式與素材：[`projects/comic-video/`](../projects/comic-video/)（共用腳本）、[`butterfly/`](../projects/comic-video/butterfly/)（這篇的分鏡、prompt、設定）

第二篇：2026-10-29，《密度是什麼？一樣大，不一定一樣重！》（7 格）→ 11 段約 130 秒，[`density/`](../projects/comic-video/density/)（進行中）

第三篇：2026-10-29～30，《彩虹為什麼會出現？》（7 格）→ 10 段 120 秒，[`rainbow/`](../projects/comic-video/rainbow/)（2026-10-30 驗收）；這篇開始試讓 8002 寫分鏡、加了分鏡檢查程式

第四篇：2026-10-30，《聲音是怎麼傳播的？》（7 格）→ 12 段 144 秒，[`sound/`](../projects/comic-video/sound/)（2026-10-30 驗收）；8002 逐格初稿＋人工修、角色立繪參考、保留 H3 原生音效（`sfx.sh`）、台詞對齊 H3 嘴型（`lipsync_measure.py`）

第七篇：2026-10-31，《飛機是怎麼飛的？》（8 格）→ A 版（實景主持＋卡通）、B 版（全卡通）兩支，共用 10 段，[`airplane/`](../projects/comic-video/airplane/)（進行中）

第五篇：2026-10-30，《為什麼會有四季？》（7 格，網站 header＋panel-01～06）→ 12 段 144 秒，[`seasons/`](../projects/comic-video/seasons/)（2026-10-30 驗收）；8002 初稿第一次附每格人工備註（`panel_notes`）、用選定首幀擴寫

## 成品

| 檔案 | 內容 |
|---|---|
| `butterfly_draft.mp4` | 原版（無字幕）：672×384、10 段、TTS 配音＋配樂 |
| `butterfly_sub.mp4` | 壓字幕版（另外輸出，原版不動） |
| `butterfly.srt` | 繁體中文字幕檔 |

### 不進 git 的檔案（各篇的 `.gitignore`，以《蝴蝶》為例）

| 檔案 | 內容 | 存放位置 |
|---|---|---|
| `butterfly_draft.mp4`、`butterfly_sub.mp4`、`butterfly_share.mp4` | 成片（原版、壓字幕版、分享用瘦身版：壓字幕版以 CRF 27、AAC 96k、faststart 重新編碼，8.3 MB） | 本機 `projects/comic-video/butterfly/`、Spark `~/h3-bench/butterfly/` |
| `*.wav`（`audio/`、`audio/candidates/`） | 台詞配音、角色參考音、候選音 | 本機；配音另有一份在 Spark `~/h3-bench/butterfly/audio/` |
| `music/` | H3 配樂候選與選定的 `bgm.wav` | 本機、Spark |
| `frames/` | Qwen-Image 首幀候選 | 本機；選定的在 Spark `~/h3-bench/butterfly/frames/` |
| `contact_sheet.png` | 每 6 秒一格的總覽圖 | 本機 |
| `video/`、`mixed/` | 各段原始影片、配好音的各段 | Spark：`out/`（各段，含 `out/archive/` 舊版）、`mixed/` |
| 漫畫原圖 | 來源分格圖（版權屬原作者） | 本機暫存資料夾，`config.json` 的 `panel_dir` |

進 git 的是可重現成品的部分：共用腳本，以及各篇的 `config.json`、分鏡、prompt、`audio/lines.json`（台詞與排定時間）、字幕檔。Spark 上的完整工作目錄是 `~/h3-bench/butterfly/`（含各段的 `run/<段>/bench.log`）。

## 機器與服務

在另一台 Spark 從零建置：見 [spark-deployment-guide.md](spark-deployment-guide.md)。

| 服務 | 位置 | 用途 |
|---|---|---|
| vLLM `qwen3.8-nvfp4`（SuperQwen3.8-27B abliterated NVFP4，`Jiunsong/SuperQwen3.8-27b-abliterated-NVFP4-DGX-Spark`，無審查，多模態） | Spark `100.89.149.50:8006` | **2026-11-04 起工作流唯一 LLM**：分鏡草稿、首幀 prompt、擴寫、外觀、對嘴檢查（`comic.llm()`；平常可停著，第一次呼叫自動 `docker start`） |
| llama.cpp（多模態） | Spark `100.89.149.50:8002` | 2026-11-04 前的工作流 LLM；`LLM_PORT=8002` 可改回。下文歷史紀錄裡的「8002」指它 |
| VoxCPM2 TTS | Spark `:8792`（`~/dgx-voxcpm-eval/chinese_tts_server.py`，平常不跑；8006 冷啟動或 pipeline 互斥會把它停掉） | 角色配音。啟動：`ssh -n … 'cd ~/dgx-voxcpm-eval && . .venv/bin/activate && setsid -f python chinese_tts_server.py > tts.log 2>&1 < /dev/null'`（用 `setsid nohup … &` 有時 ssh 掛住不回來，`setsid -f` 自己 fork、0.4 秒返回）。`tts.py` 呼叫前檢查埠，沒開會自動用這個指令啟動並等就緒（第六集曾靜靜卡 600 秒逾時） |
| Qwen-Image 2.1 ComfyUI | Spark `:8188`（container `qwen-image-comfyui`，按需） | 生成首幀。沒開時要叫醒 `comfy_ondemand.py`：它只聽 `127.0.0.1:8190`，必須 `ssh … "curl -X POST http://127.0.0.1:8190/ensure"`（從本機打或用 GET 都不行），回 `{"ok": true}` 後 8188 就可用；`qwen_frame.py` 開頭會自動做這一步 |
| MiniMax H3 | Spark `~/h3-bench`（docker image `h3-bench`） | 生成影片／配樂 |
| Breeze ASR（**預設**，按需） | Spark `~/breeze-asr-hub`（whisper.cpp CUDA＋`ggml-breeze-asr-26.bin`），由 `asr_spark.sh` 啟動 | 核對 TTS 有沒有唸對 |
| Breeze ASR（備援，常駐） | Xavier `100.108.74.45:8013`，SSH 帳號 `nvidia` | Spark 資源檢查不通過時自動改用 |

### 環境與工具清單（2026-10-30 盤點）

| 位置 | 工具 | 狀態／用途 |
|---|---|---|
| Spark 主機 | ffmpeg 6.1.1（apt，原本就有） | 抽音軌、合成、字幕、`sfx.sh` 響度 |
| Spark 主機 | python3（系統版，**沒有 numpy／torch**） | `mux.py`、`subs.py`、`run_series.sh` 讀 config；要 numpy 的腳本改在容器跑 |
| Spark docker | `h3-bench` | H3 影片／配樂 |
| Spark docker | `qwen-image-comfyui` 容器 | Qwen-Image 首幀（用時 `docker start`，用完 `docker stop`） |
| Spark docker | `nvcr.io/nvidia/pytorch:25.11-py3` | `demucs-sfx` 的基底（沒有 torchaudio） |
| Spark docker | `demucs-sfx`（2026-10-30 新增，19.6 GB，`Dockerfile.sfx`） | `sfx.sh` 去人聲、`lipsync_measure.py` 量開口；內含 demucs 4.0.1 與 htdemucs 權重 |
| Spark docker | `seed-vc`（2026-10-31 新增，`~/seed-vc-docker`，底為 nvcr pytorch 25.11） | 零樣本聲音轉換備案，尚未實測 |
| Spark 快取 | `~/.cache/torch/hub`（81 MB，htdemucs 權重） | 手動試跑時下載；映像檔裡已另有一份，可刪 |
| Spark 殘留 | `~/.cache/demucs-pip`（7.9 MB）、`comic-video/sound/sfx/stub/` | 第一次試裝的殘留，root 擁有，要 `sudo rm` 才能刪；不影響流程 |
| Spark venv | `~/dgx-voxcpm-eval/.venv` | VoxCPM2 TTS |
| Spark 主機 | `~/breeze-asr-hub`（whisper-cli CUDA，Breeze-25/26 模型） | `asr_spark.sh` 按需轉寫，不常駐 |
| Jetson | Breeze ASR（常駐 :8013） | 配音核對備援 |
| Spark 腳本 | `pipeline.sh`（2026-10-30 新增） | 離線排隊：H3＋配樂＋sfx／對嘴／mux 一次跑完 |
| Spark 腳本 | `align_dtw.py`（2026-10-31 新增） | TTS 逐音節 DTW 對齊 H3 原聲，寫 `sfx/align.json` |
| 本機 Windows | Python 3.12＋Pillow | `draft_storyboard.py`、`check_*.py`、`expand.py`、`tts.py`、`asr_check.py`、`qwen_frame.py`、`review.py`、切圖 |
| 本機 Windows | **沒有 ffmpeg** | 影音處理一律在 Spark 做，成品用 scp 拉回 |

新增工具時要更新這張表。

**記憶體互斥**：TTS、Qwen-Image、H3 三者一次只開一個；跑 H3 時 Spark 上只留 8002（停掉 `qwen3.8-nvfp4`、`qwen-image-comfyui`）；工作流改用 8006 後仍照這個規則，H3 跑完再由腳本自動啟動 8006。實測 H3 跑時系統用量約 71 GB／121 GB，沒有用到 swap。

`qwen-gradio-ui` 前端**豁免不停**：它本身很輕（記憶體主要靠 ComfyUI），停掉 `qwen-image-comfyui` 後前端連不到後端，但頁面還能開；`pipeline.sh` 會在停 ComfyUI 前後呼叫前端的 `/busy_status`（通用忙碌旗標，不只給 H3 用）設/清狀態，畫面上顯示「H3 正在運作，請稍等」而不是連線錯誤；`story-film-studio` 送出圖請求前也會查同一個端點排隊等待。細節見 [dgx-spark-ops/notes/h3-qwen-coexistence-plan.md](https://github.com/pondahai/dgx-spark-ops/blob/master/notes/h3-qwen-coexistence-plan.md)。

## 流程（定案版）

### 1. 取材
- 從來源頁抓分格原圖（本例 `https://shezi.org.tw/assets/images/panels/butterfly-2026/panel-0X.png`），先完整讀一遍劇情、角色、台詞
- 漫畫版權屬原作者，原圖不放進 repo
- **未上架的漫畫（2026-10-31 起，日食、月食、冰水杯、影子四篇）**：來源是一張 7 格完整原圖的 zip，不是官網逐格圖。zip 檔名是 Big5 編碼、沒標 UTF-8，直接 `unzip` 會亂碼，要用 Python 照 cp437→Big5 轉回檔名再解壓。完整原圖用「每列／每欄淺色像素比例」找格線，切成 `panel-01`～`07` 放 `panel_dir`，切完拼一張總覽圖檢查有沒有切到鄰格。附逐頁圖的（影子篇 8 張直式）直接改名當格
- 預處理產出：各篇資料夾＋`config.json` 骨架（角色、風格、聲音沿用前一篇，`panel_cast` 看圖填好、`panel_notes` 留空待討論）＋`README.md`（每格內容、原圖科學錯誤、安全句、要決定的事）

### 2. 分鏡（人工）→ `storyboard.md`
- 單段 ≤ 12 秒；一個連續動作超過 12 秒就拆段，用「前段末幀 → 後段首幀」續接（標 ⟶續）
- 每段寫成秒級時間軸表：秒數區間｜畫面動作｜鏡頭｜聲音（台詞）
- 續接段的前一段最後一秒要寫明末幀構圖
- 台詞以中文約 4 字／秒估算，排進對應時段；童聲語速較慢，要多留空間
- 先定角色外觀表，全片一致；同系列沿用前一篇的角色外觀與參考音（`ref_<角色>.wav`），只有新角色才做候選
- 原漫畫若有科學錯誤要在分鏡稿註明並改正（例：《密度》第 4 格石頭標「密度比水小」，應為比水大）
- **畫面不要出現任何文字**（招牌、圖示標籤、標語）：H3 會畫成亂碼。標語改用字幕呈現
- **續接只用在同一景別、動作連續的段落**：續接段的首幀就是前段末幀，H3 只會延續那格畫面，不會從 prompt 補出場景。前段末幀要交代得出下一段的場景，不要停在特寫上
- **續接段要從特寫拉遠到角色時，加 Qwen-Image 尾幀（首尾幀）**，否則 H3 會自己畫角色、外觀走樣（《密度》S10 小明小美變大）；見下方「尾幀」
- **景別大幅切換（特寫↔全景）就開新段**，用 Qwen-Image 做自己的首幀，剪接上是一個「切」。反例：《密度》S07 停在軟木塞入水特寫，S08 續接後大水槽變成小杯子
- **時段不能太滿也不能太空**：約每 3–5 秒一個主要事件
  - 太滿，H3 會跳過：《密度》S08 4 秒內三樣東西依序沉底，結果一樣都沒拍到 → 改成「同時放手、一起下沉」一個事件
  - 太空，H3 會自己加戲（亂移鏡頭、換場景）：《密度》S01 3–7 秒只寫掂量海綿，鏡頭自己往下帶到空桌、切掉人物的頭（推測）
- 每個時段都要有看得見的變化（角色動作、道具變化或鏡頭運動）；安靜時段寫具體小動作（陽光閃爍、阿柴搖尾、鏡頭慢推），不要只寫「固定」
- 時間軸寫成因果順序（放手→下沉→觸底→驚訝），讓每一秒都有東西可畫
- **每一列都要有動作，包括第一列**：《彩虹》S05 第一列只寫「小明站著望向彩虹」，8002 就寫成 "his posture still"，被檢查程式抓到
- **寫明畫面裡有誰**：角色少於該格原圖時，在分鏡列裡寫「（畫面只有小明）」「（畫面沒有人物）」，否則 8002 會照圖把其他角色加進來
- **說台詞的時段寫成口型＋肢體動作**：配音用 TTS（各段音色一致），畫面讓說話的角色嘴巴開合、配手勢表情，大致對上 TTS 台詞的時段；旁白時段角色不開口（2026-10-29 起，《密度》S08 開始套用）
- **畫面上有角色的段，台詞全給那個角色講，旁白只留給沒有角色的段**（2026-10-30《電池》使用者回饋）：畫面只有小宇，卻一下小宇、一下大人旁白，聽起來像同一個人換聲音。寫 panel_notes 時就要把解說句分給畫面上的角色；兒童角色每秒 3.5 字以內，句子要縮短。《電池》第一版是做完 H3 才發現，使用者選擇只換配音、不重跑 H3（舊影片在原旁白時段角色嘴巴閉著）；所以這條要在寫 panel_notes 時就決定

#### 試驗：8002 直接寫分鏡（`python draft_storyboard.py <篇目>` → `storyboard_8002.md`）
目標是讓 8002 逐步接手人工分鏡、人只在旁檢查。《彩虹》第一次試（2026-10-29，7 格一次送、規則摘自本節，約 22 秒）：**格式正確，內容還不能用**
- 每段都標續接（7 段全部 ⟶續），景別、場景整個換掉也標，違反續接規則
- 把只在第 7 格出現的林博士塞進 S02–S07，還編了漫畫沒有的情節（阿柴舔水珠、叼來瀑布照片、用透鏡模擬完整彩虹）
- 台詞過密：S01 4 秒塞 25 字；第 4 格的科學重點（下半部被地平線擋住）沒講出來
- 每段最後一列都空著（—）；沒寫「畫面只有某某」；沒有加「不要直視太陽」的安全提醒
- 做對的：阿柴的台詞有改給別人；文字標籤、說明框都改成口述或實景
- 判斷：目前仍由人寫分鏡

**分鏡檢查程式** `python check_storyboard.py <篇目> [分鏡檔]`（人寫的、8002 寫的都要跑）：段長 ≤12 秒、時間軸首尾相接、每列 2–6 秒、台詞語速（童聲 3.5、其他 4 字／秒）、每列有動作、阿柴不說話、說話者是已知角色、畫面不放字（文字、標示、箭頭、虛線、示意圖、筆記、「」…）、續接段要同一格且前段寫了末幀、和前一段重複、原圖沒有的角色、角色比原圖少時有沒有寫「畫面只有…」。
- 原圖每格有誰寫在 config 的 `panel_cast`（人看圖填，以後可試讓 8002 填）
- 人寫的《彩虹》分鏡也被抓出 S06、S08、S10 台詞太密、S07 一列 7 秒；S04、S08、S10 加了原圖沒有的角色是刻意的（警告，確認後保留）

**逐格送（第二、三次試）**：`draft_storyboard.py` 改成一次一格，附該格角色與前面段落標題；每格寫完跑檢查程式，沒過就把問題清單回饋給 8002 重寫，最多 2 輪，仍沒過的列在檔尾「未解決」。每輪原始輸出存 `storyboard_8002_rounds.md`
- 逐格後不再亂加林博士、每段都標格數，明顯比整篇送好
- 第二次（提示寫「1–2 段」）：每格都拆兩段續接、加戲湊長度，14 段 168 秒 → 提示改成「預設一格一段，唸不完才拆」
- 第三次：10 段 120 秒，和人寫的一樣長；S01、S07、S08 可直接用。仍有問題：S04 整段照抄 S03（已加重複檢查）、S06 重述 S05、S02 擬人化太陽、S07 用玻璃杯且沒有「不要直視太陽」、S10 林博士拿寫著字的筆記本
- 回饋常常沒用：時間軸寫成 0–4、5–8、9–12，回饋兩輪原封不動，要在 system prompt 直接舉正反例才改；「畫面有字」類問題回饋後也很少修好
- 檢查程式抓不到的：科學是否正確、安全提醒、玻璃杯、加戲、台詞是不是圖上原文。這些仍要人看
- 判斷：8002 已能出可用的初稿（約 1.5 分鐘），人改初稿比從頭寫快；分鏡改為「8002 逐格初稿 → 檢查程式 → 人工修」還差安全與科學把關，下一篇再試

**《聲音》（2026-10-30，第四次，`sound/storyboard_8002_review.md`）**：同一支腳本，10 段 120 秒；人只審科學、安全、加戲
- 檢查程式重寫 2 輪後仍有 25 項沒過，**多數是回饋了也沒改**（「畫面有字」、黑板寫字、`「` 引號、動作太少），和《彩虹》觀察一致
- 科學：照抄原作有瑕疵的比喻（傳球）還畫成球飛過空中，和「空氣不會跑遠」矛盾；一格有三個情境時擠成一段、漏掉主旨（固體最快…）；說話者和聽者顛倒 → **原作比喻要人先判斷對錯，8002 不會質疑原圖**
- 安全：規則 10 寫了仍沒加「打孔請大人協助」，因為它乾脆跳過打孔步驟 → 安全提醒要明列在該格的提示裡，不能只靠通則
- 加戲：路人角色換成主角、阿柴說「汪」、結尾自編角色入場；「預設一格一段」讓資訊多的格（第 4 格三情境）被壓縮
- 能接手：分格對應、段落結構、從圖抓台詞原文、段數控制。不能接手：科學判斷、比喻改寫、安全提醒、續接判斷、畫面不放字
- 判斷：仍是「8002 初稿 → 人工修」，人工修改量比《彩虹》第三次大；下一步可試在 `draft_storyboard.py` 加每格的人工備註（科學更正、安全句、該格段數）一起送

**《四季》（2026-10-30，第五次，`seasons/storyboard_8002_review.md`）：加每格人工備註**
- config 加 `panel_notes`（`{"格號": "備註"}`），`draft_storyboard.py` 把該格備註附在使用者訊息後，system prompt 規則 11：備註優先於通則（含段數）。`panel_cast` 可以是空陣列，會送「沒有角色（畫面沒有人物）」
- 備註寫什麼：這格拆幾段、每段場景與誰在畫面、原作要改的地方（擬人化不畫臉、阿柴台詞改給誰、比喻怎麼拍）、要講出的科學補充、安全句原文、「不續接」
- 網站若有帶對白的 header 圖，當第 1 格（本機改名 `panel-01`，其餘往後推）；footer 只有標語就當 `tagline`
- 結果：段數和備註完全一樣；沒有加戲、加角色；安全句、科學補充全都照寫；沒有一段要整段重寫（《聲音》有 4 段）→ **人工修改量明顯變少**
- 仍然不行：語速（回饋兩輪仍超速，被迫縮短時把主旨切掉）、續接（備註寫「不續接」仍標了 3 段）、純風景列不加動作
- 一格拆多段時，`panel_cast` 是整格角色，「角色比原圖少」會誤報在沒有那個角色的段落，要人看
- 判斷：分鏡改為「人寫備註 → 8002 逐格初稿 → 檢查程式 → 人工修（多為機械修改）」；人的工作從寫分鏡變成看圖寫備註

**《電池＋燈泡》（2026-10-30，第六次，`battery/storyboard_8002_review.md`）**：9 格（header、panel-01～04、recap、formula、analogy、footer 都當格）→ 12 段
- 主角不是系列角色（擬人化電池、燈泡、電荷小朋友＋主持人小宇）：config 加 `children`（童聲語速 3.5 字／秒的角色），`check_storyboard.py`、`draft_storyboard.py` 改讀這欄，沒有就照舊用小明、小美
- footer 有小提醒（科學更正＋要加的安全句）時，當最後一格（改名 `panel-09`），不只當 `tagline`
- 段數、場景、角色、安全句都照備註；沒有加戲。違規續接 2 處（同《四季》）
- **備註的台詞要先算好語速**：這篇每段知識點多，備註台詞超量，8002 壓語速時直接刪掉科學重點（S11「導線裡本來就有電荷」、S08 四句變成看不懂的縮寫），人工修改量比《四季》多。寫備註時按 4 字／秒（童聲 3.5）算，12 秒旁白最多約 45 字，寫不下就在備註多拆一段

**《飛機》（2026-10-31，第七次，`airplane/storyboard_8002_review.md`）：同一篇做兩個版本**
- 兩個造型方案（實景主持＋卡通、全卡通）的原理段都是卡通角色在講，可以共用；只有主持人段分版本。共用段的台詞一律給卡通角色，兩版才都能用
- 段號：共用段 `S02`…，版本段 `S01`（A）／`S01B`（B）；config 的 `panel_shots`（`{"格號": ["S01", "S01B", "S02"]}`）指定每格的段號，`draft_storyboard.py` 照這個命名，`check_storyboard.py` 接受 `S01B` 這種段號
- 備註逐列寫好台詞（含秒數），語速事先算過：段數、台詞全照做，沒有因壓語速刪掉科學重點，人工修改 36 處多為機械修改（見審查檔）
- `panel_cast` 若填兩版聯集，版本段會誤報「角色比原圖少」，8002 也會被要求一直重寫；誤報的段落要人看
- 8002 不會質疑實驗的物理：備註寫「吹氣讓紙條飄起」，它自己補了「放開嘴，紙條保持飄起」→ 實驗段要人看每一列的物理結果

**日食、月食、冰水杯、影子（2026-10-31，第八次，四篇一起）**：備註逐列寫台詞＋安全句＋物理要求，同一支腳本
- 段數、場景、角色、安全句大多照做；**改寫過的科學台詞會被 8002 再縮短而失真**（月食本影「太陽光幾乎完全被擋住」被縮成「光全被擋住」，和紅月亮的解釋矛盾；影子第 5 頁原因句只剩「光散得越開」）→ 科學更正句要人逐字對回備註
- 仍會自己加續接（四篇共 6 處，含「末幀」寫成下一段的場景）、角色在畫面上卻給旁白台詞（日食 S01、冰水杯 S01 還自編一句旁白）
- 備註寫「室內書房」，影子 S03、S05 仍寫成「戶外木桌」；冰水杯 S03 把說話的小明拍成「畫面只有杯子」→ 說話的角色要在畫面裡
- 一格多頁的直式原圖（影子）分鏡標題寫「第 N 頁」時檢查程式無法對照原圖，一律寫「第 N 格」

### 3. 擴寫（8002）→ `python expand.py <篇目>` → `prompts/SXX.txt`
- 風格、角色外觀、不放字規則寫在 `config.json`（`style`、`characters`、`no_text_rule`），system prompt 其餘部分全篇共用
- **`style`／`style_en` 只寫畫風、色調、光線，不寫場景道具**：《彩虹》把「戶外木桌」寫進 `style_en`，8002 就把木桌塞進微距水滴、山坡、草地噴水等每一段。場景寫在各段分鏡裡（《密度》每段都在木桌旁，所以當時沒出事）
- **8002 收到的是「人工分鏡文字＋整格原圖」**，不會自己切圖，也不是看圖編劇情：分鏡由人讀過原圖後手寫，圖只供參考外觀與畫風
- 網站原圖本來就是一格一張（`panel-01`…`panel-07`），一格對應一段時直接送原圖，不用切
- **一格拆成兩段以上時，再把那一格切成各段對應的部分**（`panel-0Xa.png`、`panel-0Xb.png`，放在 `panel_dir`，不進 repo），`config.json` 的 `panels` 指向切好的檔名；只送整格會讓 8002 把屬於另一段的角色、道具畫進來（《彩虹》S09 只演第 6 格後半，卻照整格加了小美和阿柴）。切完要看一次，確定沒帶到相鄰區塊的角色
- **《四季》起：全部獨立段都有選定首幀時，擴寫改送該段首幀而不是原圖**（選定的 `frames/SXX.png` 複製到 `panel_dir` 叫 `frame-SXX.png`，`panels` 指過去）：原圖的擬人化地球、太陽有臉，送原圖 8002 會照寫；首幀裡角色、場景本來就和分鏡一致，也不用切塊。12 段擴寫後 `check_prompts.py` 只有 S07 第一列寫 "static wide shot" 要人工改
- 每段送「分鏡表＋對應漫畫分格圖」；system prompt 規定：
  - 逐條保留時間區段，不得合併、刪改、重排
  - 圖片只參考外觀、配色、畫風；忽略圖中文字；不准加分鏡表沒有的角色或情節
  - 有角色台詞的時段寫口型（嘴巴開合像在說話）＋表情手勢，旁白時段角色不開口；不寫台詞內容、驚呼、喊叫；結尾加「音訊：無對白、無人聲，只有自然環境音與輕快的兒童配樂」（原生音軌合成時整條靜音）。《蝴蝶》與《密度》S08 以外各段是舊規則（不寫任何發聲動作）擴寫的
  - 每個時段至少一個看得見的變化，不要讓畫面靜止
- **擴寫後必查**（8002 會自由發揮）：`python check_prompts.py <篇目> [段...]` 自動做 1–5，6 人工看
  1. 時間軸和分鏡一致
  2. 有沒有多出來的角色（看圖版特別容易照圖把角色塞進特寫；整行角色外觀清單也會被抓出來，要刪掉沒出場的）
  3. 「」引號裡的畫面文字
  4. 動作密度：時段描述太短（少於 15 字）、或寫了「固定／停留」卻沒有動作
  5. 有角色台詞的時段有沒有寫口型
  6. 前後段外觀是否連續（例如毛毛蟲顏色、蛹的顏色）
  7. 人工看道具有沒有被換掉（《彩虹》分鏡寫塑膠杯，8002 寫成 glass；程式抓不到）
- 有問題直接人工改 prompt 檔
- 路人角色要寫外觀（《聲音》S04 分鏡寫「路人小朋友」，8002 寫成 "faceless children"）；道具名稱要對（紅色大鼓被寫成 snare drum）

### 4. 配音（TTS）→ `python tts.py <篇目>`
1. 啟動 TTS：`cd ~/dgx-voxcpm-eval && source .venv/bin/activate && nohup python chinese_tts_server.py &`
2. **角色聲音人工挑選**：每個角色用不同的音色描述生成 3–4 個候選，給使用者挑完才繼續（不能自動選定）。使用者偏好台灣口音：描述裡寫「台灣華語口音」「台灣國語腔調」等（《密度》林博士選「六十多歲的台灣男教授，標準台灣華語口音，沉穩親切，語速慢」）
   - 台灣腔的參考音，ASR 容易聽錯（質量→資料），要人工試聽判斷，不能只看 ASR
3. 選定的音檔存成 `audio/ref_<角色>.wav`
4. 每句台詞用參考音克隆。**用 prompt 模式**（`clone_mode=prompt`＋`prompt_text`＝參考音的逐字稿）；reference 模式在短句、並列詞上容易唸出非中文
5. **ASR 核對**：`python asr_check.py <篇目>` 逐句轉寫，和原文比對。
   - 預設在 Spark 按需跑（2026-10-30 起）：整批 tar 經 ssh 送 `~/h3-bench/comic-video/asr_spark.sh`，whisper-cli 一次載入模型、轉完就結束。啟動前檢查：H3 容器在跑、已有 whisper-cli、可用記憶體 < 8 GB（`ASR_MIN_FREE_GB`）任一成立就不跑，自動改用 Xavier :8013；TTS／ComfyUI 開著只提示
   - 實測（《電池》48 句，同一顆 Breeze-26，模型 md5 相同）：Spark 59 秒、Xavier 576 秒，結果 46/48 逐字相同，其餘只差空格與同音字；`asr_check.py` 整批 51 句含傳輸 18.5 秒
   - `ASR_HOST=xavier` 強制用 Xavier
   - 改了 `asr_spark.sh` 要 scp 到 Spark 的 `~/h3-bench/comic-video/`
   - 壞句每句重配 3 個版本，ASR 篩過後給使用者挑
6. 判讀 ASR：
   - **漏字也算壞句**：S05「長大後，牠找到…」ASR 只轉出「他找到…」，前三個字其實唸成了日文，第一次核對時被當成 ASR 誤差放過
   - ASR 會認錯同音字（卵→段落、蛹→勇），這種代表發音正確；轉成不同音的字（蛹→有）才是可疑
   - 最後一律以人工試聽為準
7. **送 TTS 前一律轉簡體**（`config.json` 的 `t2s: true`，`tts.py` 用 OpenCC t2s；《蝴蝶》為 false 以保留當時做法）：VoxCPM2 對繁體字常唸錯，例如《密度》S08「硬幣、湯匙」繁體送三次都唸成怪音，換同音字、改說法也沒用，轉簡體「汤匙」一次就對。原稿、字幕、`lines.json` 保留繁體
8. **多音字唸錯**（例：「變乾」的乾唸成乾坤的 qián）：VoxCPM2 不支援拼音標註，只能在送給 TTS 的文字裡換成同音、沒有歧義的字（乾→甘），字幕和 `lines.json` 保留正確的字；或改說法（變乾→乾燥）
9. 台詞錯字（例：「一隻小小的卵」→「一顆」）要同步改 `storyboard.md`、`lines.json`，再重配那句
9.5 **ASR 一直聽成不雅或歧義詞的術語，直接改台詞避開**（《飛機》2026-10-31）：「放下襟翼」6 版都被轉成「精液」，送 TTS 時換同音字「金翼」再配 3 版仍一樣，分不出是 ASR 還是真的唸錯，兒童片不冒險 → 改成「機翼後面往下彎」，畫面照拍襟翼放下
10. 關閉 TTS 再進下一步

### 5. 首幀（Qwen-Image）→ `python qwen_frame.py <篇目> <名稱> 3 <參考圖...>`
- 《蝴蝶》只在需要重做的段落用（S10）；《密度》起改為**所有獨立段都先做首幀**：道具、圖解多的漫畫用 t2va 容易亂，也順便解決獨立段畫風不一致
- 續接段仍用前段末幀；首幀構圖要和該段 0 秒的分鏡一致（例：分鏡寫「走進畫面」，首幀卻已站好，就改分鏡與 prompt）
- **角色參考圖會被整張照抄**：《彩虹》用《密度》S01 首幀（小明舉海綿和石頭）當角色參考，6 段裡有 5 段的 seed2 原樣畫出海綿和石頭，S10 用《密度》S11 當參考，seed2 也照抄木桌和道具。挑 seed 時先排除照抄的；角色參考最好用道具少、只有角色的畫面（可以先做一張角色立繪）
- **角色立繪**（《聲音》起）：先做 `frame_prompts/chars.txt`（純色草地背景、全員並排全身、手上沒道具）→ `frames/chars.png`，之後各段的角色參考都用它。用前一篇的場景首幀當參考做立繪時，3 個 seed 有 1 個整張照抄原場景（《彩虹》S01 的彩虹天空），另 2 個是乾淨立繪但畫風較扁平；挑有完整服裝細節（林博士綠領帶）的那張
  - 立繪本身也會被照抄：12 段裡有 6 段至少一個 seed 把整排立繪角色貼進來（純色背景、多出林博士、兩隻阿柴）。**只有路人、沒有系列角色的段落（《聲音》S04）不要給立繪**，只給原圖，並寫明「沒有戴帽子、沒有背包、沒有狗、沒有老人」
- **《四季》起**：立繪只畫這篇會出場的角色（只有小明、小美），用前一篇的 `chars.png` 當參考，3 個 seed 都乾淨；照抄立繪的段落從《聲音》的 6/12 降到 3/12（S01、S03、S05 各一個 seed，多出另一個角色）
- **《電池》起：每個角色一張獨立立繪**（`frame_prompts/char_<角色>.txt` → `frames/char_<角色>.png`），各段首幀只給該段出場角色的立繪，避免整排立繪被照抄、多出角色。先試的全員一張 `chars` 有兩個問題：人類小孩被畫成和擬人化電池一樣的細線腳（要寫明「正常比例的人類小孩、長褲、運動鞋」）；一張 seed 在電池上畫了「+」號
  - **角色立繪一律用純白素色背景**（沒有地面、草地、天空）：草地背景的立繪會被照抄到首幀的地面，室內桌面、地板變成泥土加草叢紋理，prompt 寫「不要照抄背景」「木頭桌面」也擋不住。用草地版立繪當參考重畫白底版時，seed1 仍帶草叢（qwen_frame.py 的 seed1 特別容易照抄參考圖），選 seed2、seed3
  - **首幀 prompt 不寫有名角色的名字，只寫外觀（2026-11-02《現代西遊》第二集）**：prompt 寫「悟空」「八戒」時，即使附了立繪，Qwen-Image 仍會照《西遊記》原著畫出豬頭人、猴子，或在原角色旁多畫一個（第一集 S06 3 輪 6 張、第二集首批 39 張中 4 段全滅）；加一句「八戒不是豬頭人」也沒用。改成「棕髮男孩（…）、胖男孩（…）、眼鏡男孩（…）」並寫「畫面裡剛好只有這三個小孩，沒有其他人物」、不寫「豬」「猴子」等字後，4 段 16 張全乾淨。原創角色名（小美、阿柴）沒有既定形象，不受影響
    - 白底立繪的副作用：室內段桌面、地板都正常了，但**戶外／卡通段的背景也跟著變成一片白**（草地世界消失，seed2 還有雜訊點）。卡通段的 prompt 要把場景寫具體（草地、天空、遠山），或卡通段沿用場景版參考；《電池》卡通段沿用草地版立繪做的首幀，室內段用白底版
  - 首幀結果（12 段，草地版立繪）：沒有一張多出角色（《聲音》6/12、《四季》3/12）；但實景室內段（S01、S04、S08、S12）seed1 都把立繪的草地紋理照抄成泥土地板 → 室內段 prompt 要寫明「木地板／木頭桌面」，並排除這類 seed
- **原圖有擬人化星球（有臉）時，太空、風景段不給任何參考圖**，只靠文字 prompt＋「寫實的地球與太陽，沒有臉」：7 段 21 張只有 1 張太陽隱約像有五官；`qwen_frame.py` 參考圖可以是零張
- 首幀常把「還沒開始的動作」畫成已完成（《四季》S08 寫手電筒還沒開，3 張都已亮著）：改分鏡 0 秒去配合首幀，比重做快
- 挑 seed 時特別看時間軸衝突：動作的結果不能已經在首幀出現（木塊已浮在水裡、油層已倒好）
- 每段一個 prompt：`frame_prompts/<名稱>.txt`，輸出 `frames/<名稱>_seedN.png`；參考圖＝原漫畫分格＋前一篇影片抽出的角色畫面
- 參考圖：原漫畫分格＋影片中已生成的角色畫面（讓畫風和角色對齊影片）
- 直接輸出 16:9（1344×768），negative prompt 排除文字；生成 3 個 seed 給使用者挑
- 開 `qwen-image-comfyui` → 生成 → 關閉

- **《飛機》：角色立繪的參考圖從原圖裁**（刊頭的卡通飛機、第 3 格角落的貓頭鷹），裁的時候避開對話框和說明文字；只有 120 px 大的貓頭鷹當參考，3 個 seed 也都畫對了
- 「機長站在飛飛的機翼上」這種角色在另一個角色身上的構圖，3 個 seed 有 2 個畫成機長站在另一架完整的飛飛前面（像兩架飛機）→ 挑只有機翼的那張
- 實驗段首幀要選「還沒開始」的樣子：吹紙條 3 張有 2 張紙條已經橫著（像在吹）

- **系列角色白底立繪（2026-10-31，日食／月食／冰水杯／影子共用）**：從《聲音》`chars.png` 逐一裁出小明、小美、阿柴、林博士當參考，各做一張白底立繪，3 個 seed 都乾淨（選 seed2），存在 `solar_eclipse/frames/char_<角色>.png`，其他三篇的首幀直接引用這四張
- 四篇 41 段一次批次跑（`frame_refs.json` 記每段要給的立繪，太空段給空陣列）：3 段要重做
  - 冰水杯 S06 露珠特寫沒給參考圖，3 張都多畫了地球和月亮（前面連跑多段太空畫面）→ prompt 寫明「沒有地球、沒有月亮、沒有太陽」後就乾淨
  - 影子 S07 紙板 3 張都平放在桌上 → 寫「直直地立著、像一面小牆、不是平放」
  - 月食 S08 日環食 3 張都在白天天空畫進地球 → 直接改用《日食》S05 的候選（分鏡本來就要求兩篇一致）
  - 首幀的「動作前」狀態仍常畫成已完成（月食 S04 已遮一半），挑 seed 時排除
- Windows 上用 bash `while read` 讀 Windows Python 的輸出會帶 `\r`，參考圖路徑全錯、qwen_frame.py 整批 OSError 卻 exit 0 → 批次腳本一律用 Python 寫

### 5.5 分鏡審查（使用者）→ `python review.py <篇目>` → `review.html`
- 建議 seed 與理由寫在 `review.json`；首幀完成後產出審查頁：每段首幀候選（標建議 seed 與理由）＋時間軸、鏡頭、台詞；續接段註明接前段末幀
- 使用者審查、選定首幀後才開始跑 H3

### 6. 影片生成（H3）→ `bash run_series.sh <篇目>`／`bash run_jobs.sh <篇目> ...`
- 草稿等級：672×384、INT8；每段 12 秒約 5.5 分鐘（含載入，Turbo 8 步時期的數字）。Flex 實測（第六集）每段生成約 4 分鐘
- 段間冷卻由 `wait_cool.sh` 決定：GPU 降到 `COOL_TEMP` 以下就接下一段，最短 10 秒、最長 90 秒。2026-11-05 起預設 58°C（原 55°C 時 GPU 常卡在 55–56°C，每段等 85–90 秒；改 58°C 後約 50 秒，每段省約 40 秒）。每段 `run_series.sh` 都重新 source，改了 Spark 上的檔案下一段就生效
- **2026-11-01 起 `bench.py` 預設用 Pika H3 Flex LoRA（6 步，`lcm`＋官方 ManualSigmas）**，FL2VA 與 Ref2VA 都是；A/B 實測畫質較好，FL2VA 快約 17%、Ref2VA 慢約 27%。`-e H3_FLEX=0` 切回 Turbo。來源、設定與實驗紀錄見 [projects/flex-test/README.md](../projects/flex-test/README.md)。11/01 之前做好的各篇都是 Turbo 生成，重跑舊段會變成 Flex，接縫處留意畫風差異
- 獨立段用 t2va（`H3_T2VA=1`）；續接段用 ffmpeg 取前段末幀當 `H3_INPUT_IMAGE`
- 段落表在 `config.json` 的 `shots`：`[段, 秒數, 首幀來源]`，首幀來源 `-`＝t2va、圖檔路徑（如 `frames/S01.png`，選定的 seed 複製改名）＝用該圖、段名＝續接該段末幀
- 從 Windows 傳到 Spark 的 `.sh` 要先轉成 LF 換行，否則 bash 會報 `$'
'` 指令找不到；`comic-video/.gitattributes` 已固定 `.sh` 為 LF，啟動前仍先 `bash -n` 檢查語法
- Spark 上的目錄比照 repo：`~/h3-bench/comic-video/`（共用腳本；H3 推論腳本在 `~/h3-bench/bench.py`，來源 repo `spark/bench.py`）、`~/h3-bench/comic-video/<篇目>/`。《密度》已搬到新位置（第一批 11 段是重整前用舊腳本跑的）；《蝴蝶》還在 `~/h3-bench/butterfly/`
- 重跑某段：把舊檔移到 `out/archive/<段>_v1.mp4`、`run/<段>_v1/`，更新 prompt／首幀／`config.json` 後 `bash run_series.sh <篇目> <段>`（其他已存在的段會跳過）
- `run_series.sh`：整批依序跑，已有的段會跳過；失敗就停（exit 1）。環境變數 `ONLY=S05` 只跑那一段
- **離線排隊（《電池》起）**：`pipeline.sh <篇目>` 在 Spark 上一次跑完 H3 與後處理，本機可以關機。素材（config、storyboard、prompts、`frames/SXX.png`、`audio/` 台詞與 `lines.json`）先 tar 經 ssh 傳上去，再 `setsid nohup bash pipeline.sh <篇目> > <篇目>/pipeline.log 2>&1 < /dev/null &`（一定要 `< /dev/null`，否則 ssh 掛住不回來）
  - 流程：互斥檢查（停 Qwen／TTS，H3 或 Demucs 在跑就 ABORT）→ music1（`asr_spark.sh` 檢查人聲，自動設成 `bgm.wav`）→ 各段 `ONLY=SXX run_series.sh`，失敗重試 1 次、仍失敗就跳過（失敗的 run 目錄改名 `SXX_fail1`）→ `out/` 複製到 `video/` → `sfx.sh` → `lipsync_measure.py` → `align_dtw.py` → `mux.py` 出 `mixed/` 試聽版；不做全片、字幕、分享版
  - 進度看 `<篇目>/pipeline.status`（每階段一行，最後一行 `DONE` 或 `ABORT`）；細節在 `series.log`、`post.log`
  - 跑完（DONE、ABORT、被暫停都算，EXIT trap）自動還原開跑前停掉的 8006 與 TTS，8002 若沒在跑也順手拉起來；ComfyUI 按需不還原。不推播；使用者回來後由 Claude 讀 status 接續
  - **8006 冷啟動拆解（2026-11-06）**：約 5 分鐘＝讀主模型權重 118–136 秒＋MTP 草稿頭 21–24 秒＋編譯（讀快取）約 11 秒＋**FlashInfer fp4_gemm 自動調校 107 秒**＋多模態預熱 11 秒。這版 vLLM 把調校結果的硬碟快取寫死關掉（`vllm/model_executor/warmup/kernel_warmup.py` 的 `_FLASHINFER_USE_PERSISTENT_CACHE = False`），每次重開都重調
    - 已在 container 裡改成 `True`（原檔 `kernel_warmup.py.orig`），快取存在 `/root/.cache/vllm/flashinfer_autotune_cache/…/autotune_configs.json`。實測調校 107 秒 → 0.45 秒、引擎初始化 130 → 24 秒，整體約 5 分 → 3 分 40 秒，推論正常
    - 改的是 container 內的檔案：`docker start／restart` 保留；**重建 container 或換 image 要再改一次**（`sed -i 's/^_FLASHINFER_USE_PERSISTENT_CACHE = False/_FLASHINFER_USE_PERSISTENT_CACHE = True/'`）。vLLM 自己標註這個快取還是實驗功能
    - 剩下最大的是讀權重（19 GB 約 2 分多鐘），尚未處理
  - 8006 的 container 是 `unless-stopped`：開機會自己起來，但被 `docker stop` 後就一直停著，所以要靠上面的還原（2026-11-06 前沒有還原，跑完 8006／TTS 都停著；同時發現 8002 在 11-05 15:15 被不明原因正常結束，已手動拉起）
- 在 Spark 上排隊等前一批跑完：`pgrep -f`／`pkill -f` 會比對到自己所在的 `bash -c` 或 ssh 指令（字串裡就有那個關鍵字），等待迴圈永遠不結束、或把自己的 ssh 砍掉。關鍵字寫成 `"[r]un_series.sh rainbow"` 這種形式避開；本機監看用 `timeout` 包住每次 ssh，長時間工作一律在 Spark 上 `setsid nohup … &` 啟動
- `run_jobs.sh`：單獨重跑指定段或其他工作，格式 `名稱 prompt檔 seed 秒數 首幀|-`
- **背景啟動的輸出重導只能寫一次**：`setsid nohup bash x.sh > log 2>&1 < /dev/null > /dev/null 2>&1 &` 後面的 `> /dev/null` 會蓋掉前面的 log，log 永遠是空的，等「工作結束」字樣的監看就永遠不結束（第六集配樂重做時發生）。完成與否改看 `out/` 有沒有成品
- **中途暫停**：在 Spark 上放一支 `until grep -q "SXX 完成" series.log; do sleep 3; done; pkill -f "bash pipeline.sh <篇目>"; pkill -f "run_series.sh <篇目>"` 的背景腳本，會在該段完成後的冷卻空檔停下，不會中斷 H3；續跑時重開 `pipeline.sh`，已有的段跳過
- 每段完成後抽幾格檢查（接縫、文字、角色外觀）

### 7. 配樂（H3）
- Spark 沒有音樂模型，用 H3 生成「無人物的靜態畫面＋純配樂」，只取音軌
- **prompt 一定要用官方格式**（見下方「H3 prompt 格式」）：`[Shot 1]` 寫空景、`overall_soundscape` 只寫風聲鳥鳴、`non_diegetic_music` 寫樂器、節奏、力度。範例 `density/prompts/music_official.txt`
  - 《密度》先用中文自由格式（結尾「純音樂，無對白、無人聲」）跑 seed 1、2，兩首都混進說話聲；改官方格式後同一個 seed 1 就乾淨。《蝴蝶》當時 3 首也有 1 首混人聲，原因相同
- 跑 1 首、ASR 檢查（轉不出文字，只回 `<|7.55|>` 之類的時間戳＝乾淨）→ 給使用者聽；有人聲再換 seed。選定的存成 `music/bgm.wav`
- **官方格式仍是抽卡**（第六集）：seed 1 混類日語人聲（ASR 只標「(日語)」沒擋下）、seed 2 誦經，seed 3、4 乾淨。2026-11-06 起 `pipeline.sh` 的配樂步驟：
  1. `non_diegetic_music` 自動補一句「Strictly instrumental … no vocals, no singing, no humming, no chanting, no choir, no speech.」（另存 `prompts/music_run.txt`，原檔不動）
  2. 每個 seed 生成後用 Demucs（`demucs-sfx` 映像檔）拆出人聲軌**只做偵測**：人聲軌 RMS／伴奏 RMS > 0.1，或人聲軌 ASR 去掉括號內容後還有中文 → 換下一個 seed（`MUSIC_TRIES`，預設 4）。第一個乾淨的原始配樂設成 `bgm.wav`
     - 實測第六集：music1 8.35、music2 5.78（有人聲）；music3 0.003、music4 0.011（乾淨），自動選中 music3，和使用者試聽結果一致
     - **不要用 Demucs 去人聲後的伴奏當配樂**：第六集試過，人聲段落的伴奏受損嚴重，使用者否決
  3. ASR 判斷先去掉括號內容（whisper 對純音樂常幻聽成「(日語)」「(臺北 新加坡)」「(我愛你)」這類括號短語），括號外有中文才算人聲
  - 每多一個 seed 多約 5 分鐘；仍要使用者試聽一次

### 8. 合成 → `python3 mux.py <篇目>`
- 先把 H3 成品 `out/SXX.mp4` 複製到 `video/`（mux 只讀 `video/`；《四季》忘了這步，ffmpeg 報 Error opening input）。還沒選配樂時 mux 照樣產出無配樂版，可直接拿 `mixed/SXX.mp4` 給使用者試聽
- H3 原生音軌**不直接用**（它會照 `<d>` 唸台詞、自己編說話聲）
- **實驗音效（《聲音》起）**：TTS 做不出鼓聲、敲桌、撥橡皮筋。H3 原生音軌裡的音效是和畫面一起生成的，時間點本來就對齊，所以用 Demucs 去掉人聲後保留：
  1. H3 全部跑完後，Spark 上 `bash sfx.sh <篇目> [段...]`：照 `shots` 抽原生音軌 → `demucs-sfx` 映像檔跑 `sfx_sep.py` → `sfx/SXX_novocals.wav`；已有的段跳過，H3 在跑時會拒絕啟動。12 段約 1 分鐘
     - 映像檔只要建一次：`docker build -t demucs-sfx -f Dockerfile.sfx .`（約 20 GB，含 htdemucs 權重）
     - 最後列出每段音效響度，低於 −45 LUFS 標「可能沒生成音效」。《聲音》被標的 7 段都是對話／旁白段，本來就沒有實驗音效；實驗段（敲鼓 −11.5、敲桌 −22、橡皮筋 −36）都有
     - Demucs 分離有隨機位移，重跑結果不會逐位元相同，響度一樣
  2. `mux.py` 偵測到 `sfx/SXX_novocals.wav` 就用它當底（`SFX_VOLUME` 0.6），沒有就照舊靜音
- **對嘴（《聲音》起）**：H3 角色的嘴型跟著 H3 自己唸的台詞走，常比分鏡起秒晚 1–2.7 秒開口（前面有動作的句子最晚），唸得也比 TTS 快；TTS 放在起秒就會「聲音先到、嘴巴後動」
  1. `sfx.sh` 跑完後：`docker run --rm -u $(id -u):$(id -g) -v $PWD:/c -w /c --entrypoint python demucs-sfx lipsync_measure.py <篇目>` → 從 `sfx/SXX_vocals.wav` 找出每句角色台詞的 H3 開口／閉口，印對照表並寫 `sfx/lipsync.json`（旁白不列）
  2. `mux.py` 讀到 `lipsync.json` 就把角色台詞起點移到 H3 開口（差 < 0.3 秒不動），並以 H3 那句的長度為目標加速（上限照舊 1.35，段尾 1.5）；講不完的尾巴在閉嘴後講完
  - 《聲音》16 句對齊後，段尾兩句（S06_08、S08_08）用到 1.5 倍上限，要聽是不是太趕
  - 先挑幾段疊回影片給使用者試聽再全片套用；《聲音》使用者直接試聽，沒跑 ASR
  3. **逐音節對齊（《飛機》起）**：只對頭尾，句子中間節奏仍錯開。`align_dtw.py <篇目> [段...]`（demucs-sfx 容器，`pipeline.sh` 自動跑）把 TTS 和 H3 那句人聲各抽 MFCC（各自 CMVN）跑 DTW，每 0.25 秒一個錨點寫 `sfx/align.json`；`mux.py`／`subs.py` 讀到就照錨點逐段 atempo（每段變速比限 0.6–1.8），取代整句加速
  - **H3 預設講很快**（《飛機》S05 機長一句 1.4–1.6 秒，TTS 要 2.2 秒），對齊後 TTS 被壓到上限、聽起來很趕 → `expand.py` 有角色台詞時自動加 `SLOW` 句（像耐心老師慢慢講、逗號停頓、每句佔滿時段）並寫 `says slowly`；S05 重跑後每句變 2.8–3.2 秒，連 ASR 都聽對「機翼」
  - H3 原聲（`sfx/SXX_vocals.wav`）的 ASR 幾乎就是台詞，可以拿來檢查 H3 有沒有照台詞唸
  - 《飛機》只有機長的段（S05 S06B S09 S12B S14B）加慢重跑並用 DTW；其他段 H3 沒重跑，`align.json` 只留這 5 段（快版 H3 用 DTW 會把 TTS 壓得更快）
  - 試過零樣本聲音轉換（Seed-VC，H3 原聲換成角色音色，嘴型天生對準），映像 `seed-vc` 已建在 Spark，因 DTW＋慢慢講已夠用，沒有實測
  4. **TTS 當時間軸錨點（2026-11-17 實測，使用者選定最好）**：上面 1–3 都是「H3 照自己唸的聲音生嘴型，事後把 TTS 拉過去」，根本上對不準。FL2VA（首幀生影片）沒有參考音輸入（`ref_audios` 只接在 Ref2VA），但 `H3_GUIDES` 兩種模式都能用：每句 TTS 一個音訊錨點，`frame`＝起秒×24。journey07 S01 三版比較（同 seed，測試檔 `journey07/voice_test/run.sh`）：
     - A 首幀＋三句 TTS 錨在 0／120／216 幀，prompt 不改：說話時段落在錨點位置，ASR 三句全對，**使用者試聽最好**
     - B Ref2VA（參考圖生影片）＋角色參考音 `<Audio 1–3>`＋S01.png 當第 0 幀圖錨點：首幀有保住（和原圖差異與 FL2VA 相當），但節奏是 H3 自己排的
     - C 現行成品（DTW 拉伸）：當對照
     - 加測 S07（4 句快速換人）、S13（續接末幀、短句有空檔）、S15（續接、單句後留白 5 秒）、S18（1 秒才開口）：時段都落在錨點、ASR 全對；S15 留白處 H3 自己加了笑聲，使用者可接受
     - **已改進正式流程**：`run_series.sh` 依 `comic.anchor_plan`（原速、前句沒講完就順延）產生錨點並寫 `run/<段>/anchors.json`；`mux.py`／`subs.py` 讀到就原速放回同一時間；`pipeline.sh` 不再跑 `align_dtw.py`（`lipsync_measure.py` 留著給 `speaker_check.py`）。config `"audio_anchor": false` 可關掉
  - Demucs 裝法的坑：pip 不加 `--no-deps` 會重抓幾 GB 的 torch；4.1 版要 `sphn`，ARM 沒有 wheel；4.0.1 要 torchaudio，容器沒有 → 自己寫腳本呼叫 `apply_model`，給 openunmix 一個空的 torchaudio 模組
- 每句台詞先量響度、統一到 −20 LUFS（`LINE_LUFS`）再混音，避免某個角色偏小聲
- 台詞放在分鏡起秒；前句沒講完就順延，講不完用 atempo 加速（一般上限 1.35，段尾最後一句上限 1.5）
- 時段太緊的句子，優先在 `lines.json` 把起秒提前到沒有人說話的空檔，而不是硬加速
- 配樂以 1.5 秒交叉淡化循環到片長，音量 0.22，頭淡入 1 秒、尾淡出 3 秒

### 8.5 同一篇兩個版本（《飛機》起）
- config 的 `cuts`：`{"A": [段...], "B": [段...]}`；`shots` 放兩版的聯集（共用段只跑一次 H3），`pipeline.sh` 照 `shots` 跑全部段落
- 環境變數 `CUT=A`：`comic.load()` 只留那一版的段落並照 `cuts` 排序，`cfg["id"]` 變成 `airplane_A`，所以 `CUT=A python3 mux.py airplane`、`CUT=A python3 subs.py airplane` 輸出 `airplane_A_draft.mp4`、`airplane_A.srt`、`airplane_A_sub.mp4`；逐段處理的 H3、sfx、lipsync 不受影響
- `pipeline.sh` 不設 `CUT` 時會把 18 段全部串成一支 `airplane_draft.mp4`，只是試聽用
- 《飛機》結果：使用者採用 **B 版（全卡通）**。B 版的實驗段原本讓貓頭鷹機長自己做，驗收時改成「小宇示範、機長在旁說明」——卡通角色主持，但動手做實驗的要是小朋友（同年齡的人示範比較能同理、照著做）
- 下一篇若只做一版：預設全卡通主持＋小朋友角色示範實驗；兩版成本約多 4 段 H3，只在主持方式真的拿不定時才做

### 9. 字幕 → `python3 subs.py <篇目>`
- 依合成時實際排定的時間產生繁體中文 SRT；角色台詞標名字，旁白不標
- 片尾標語放畫面上方（`{\an8}`）
- 字型 Noto Sans CJK TC；壓字幕版另存 `butterfly_sub.mp4`，原版保留

## H3 prompt 格式（官方，2026-10-29 查證）

來源：專案內的官方 Colab notebook（`assets/MiniMax_H3_Turbo_Colab.ipynb`）與 MiniMax 官方〈[Video Prompt Writing Guide](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md)〉。Studio 前端（`scripts/runner.py`）一直照這個格式寫，所以不會出現胡言亂語。

```
For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.   ← 有首幀時才加（t2va 沒有）

integrated_multimodal_description: [Shot 1] …畫面、動作、說話者、台詞…
[Shot 2] At 00:04.000, the camera cuts to …

overall_soundscape: 1–4 句英文，環境音、動作聲、非語言人聲；不寫台詞

non_diegetic_music: 1–3 句英文，樂器、速度、節奏、力度；不寫抽象情緒；沒有配樂填 N/A
```

- **時間戳只寫在切鏡處（2026-11-06 再查證官方指南）**：`[Shot 1]` 不寫時間戳，之後 `[Shot N] At 00:0X.000, the shot cuts to …`；官方沒有「同一鏡頭內第 X 秒」的寫法。Studio T2VA 實測：散文寫「at the four-second mark / by the eight-second mark」，H3 在第 2 秒就爆炸、第 8 秒的第二次爆炸整個沒演；改成每個指定秒數各一個 `[Shot N] At …` 後照時間演出。`expand.py` 因此改為分鏡表每列一個 `[Shot N]`（`the shot cuts to the next moment of the same scene: …`），舊寫法（全塞在 `[Shot 1]` 逐句 `At 00:0X.000`）保留為 `prompt_format: official_inline`；有尾幀的段改用官方首尾幀開頭句 `How the reference pictures align with the target video — …`。**新寫法尚未用 H3 實跑漫畫段落驗證，第一次用時先跑一段看有沒有真的硬切**
- Ref2VA（全參考模式）另有官方指南 `VIDEO_PROMPT_WRITING_GUIDE_ref_en.md`：六段 `subject_definitions／summary／retention_analysis／detailed_description／overall_soundscape／non_diegetic_music`，主體用 `<Subject N>`；Studio 導演分鏡與 story-film-studio 都是這個格式
- 英文書寫；台詞保留原文放在 `<d>[Chinese] …</d>`，說話者編號 `(S1)` 寫在標籤外
- 只有 H3 要英文：Qwen-Image 首幀／尾幀 prompt 用中文就很準（《蝴蝶》《密度》全部中文），出錯多半是描述不夠具體（例：「浮在水面」要寫成「一半露出水面」），不是語言問題
- **只有 `<d>` 裡的內容會被唸出來**；不說話的角色不給說話者編號。官方沒有「無人聲」的寫法，寫了也沒用
- 旁白：`says in an off-screen voiceover`，並寫明畫面角色嘴巴閉著
- 台詞跨切鏡用 `<scenetrans>`，影片結束時話沒講完用 `<cutoff>`
- 《蝴蝶》全片、《密度》第一批都用中文自由格式，是 H3 編出非中文說話聲、配樂混人聲的主因
- **`expand.py` 已改為輸出官方格式**（config `prompt_format: official`，《蝴蝶》保留 `legacy`）：
  - LLM（8002）只回 JSON：`intro`、每列一句英文畫面描述 `ranges`、`final_frame`、`soundscape`；時間戳 `At 00:0X.000,`、`<d>[Chinese] 台詞</d>`、旁白 `A narrator says in an off-screen voiceover, … The on-screen characters' lips remain closed.`、首幀開頭句都由程式組，避免 LLM 抄錯
  - 8002 偶爾回不合法的 JSON（《彩虹》S05、S06），舊版 `expand.py` 會整批中斷、後面的段落留著舊檔：已改用 llama.cpp `response_format: json_object` 限制輸出，失敗自動重試 3 次。批次跑完要看 `prompts/` 的修改時間，確定每段都更新了
  - 讓 8002 直接寫整段官方格式時，會把中文風格句、`小明＝…` 定義原樣貼進去、把規則文字照抄、多加時間戳，所以改成程式組裝
  - 角色一律用 config 的英文名（`names_en`，如 Xiao Ming），說話者標籤也用同一個名字；中英混用 H3 可能對不上誰在說話
  - **角色第一次出現時補外觀（config `looks_en`，2026-11-03《現代西遊》第二集）**：只寫英文名時，H3 不知道哪個名字對應畫面上哪個人，會讓最顯眼的角色開口（第二集 S01 悟淨的台詞變成悟空嘴動）。`looks.py` 讓 8002 看定裝圖寫外觀短語，`expand.py` 在每段每個角色第一次出現時加在名字後面；8002 第一次漏寫悟淨的眼鏡，提示詞改成先從頭到腳逐項檢查（頭臉配件、上衣顏色、背包顏色）才寫齊
  - **台詞時段其他角色要寫閉嘴（2026-11-03）**：同一句裡其他角色有生動反應（八戒 *leans forward eagerly*），H3 會讓他一起開口（第二集 S01 悟淨的台詞變八戒動嘴）。8002 的規則已加上「其他角色 listens quietly with mouth closed」，但它不一定照寫，所以 `expand.py` 組 prompt 時，在每句台詞後面固定補「Only X is speaking; Y, Z keep their mouths closed.」
  - **對嘴檢查 `speaker_check.py`（2026-11-03）**：mux 後跑 `python speaker_check.py <篇目> <Spark 的 sfx/lipsync.json>`，8002 看每句開口時段的 4 格（原尺寸 2×2），判斷誰在開口並對照分鏡說話者，只把不一致的句子剪給人聽。用第二集 S01 驗證：新版三句都對，兩個舊版的錯都抓到（但它說的錯誤對象不一定準）。背影、鸚鵡的嘴容易誤判；`lipsync.json` 沒有的句子不會檢查
  - **H3 沒生成人聲的台詞改移語音（2026-11-03）**：H3 有時畫了嘴在動卻沒生成人聲，`lipsync_measure` 量不到開口時段，台詞只能貼在分鏡時段開頭。`mouth_spans.py` 讓 8002 在分鏡時段每 0.25 秒看說話者嘴巴開不開，找出開口時段，寫進 config `lipsync_manual`，`mux.py` 照這個時段放台詞（只加速不放慢），不用重跑 H3。背對鏡頭的句子 8002 多半回答 hidden，算出來的時段不可信，維持原位
  - **重跑段落後 `sfx.sh` 要重做底音（2026-11-03）**：`sfx.sh` 原本只要 `sfx/SXX_novocals.wav` 存在就跳過，重跑的新影片會墊上舊影片的音效和 Demucs 沒去乾淨的人聲殘留，時間對不上，聽起來像別人的聲音疊在說話角色身上（第二集 S01 八戒那句）。已改成 novocals 比 `out/SXX.mp4` 舊就重做
  - config 需要 `style_en`、`characters_en`、`names_en`、`no_text_rule_en`
- 驗證（《密度》S06，2026-10-29）：H3 原聲把三句台詞**一字不差唸成中文**（ASR 逐字相符），小明說話時張嘴、旁白時段閉嘴。合成時仍靜音原聲換 TTS，嘴型跟著真正的台詞時段走

## 這次踩到的坑

| 問題 | 原因 | 解法 |
|---|---|---|
| 影片裡有聽不懂的說話聲、配樂混人聲 | prompt 不是官方格式（中文自由段落），H3 自己猜音軌 | 合成時靜音原生音軌；配樂、影片段落都改官方格式後解決 |
| 結尾畫面出現亂碼字 | prompt 要求畫循環圖示，H3 自己加字 | 拿掉圖示，Qwen-Image 重做無文字首幀後重跑 |
| 小男孩聲音不像小孩 | 自動選的音色描述不準 | 改成候選人工挑選 |
| 4 句旁白混進日文／怪音（S04_09、S05_00、S09_00、S09_08） | reference 克隆在短句、並列詞上不穩 | 改 prompt 模式克隆＋ASR 篩選；把「長大後」改成「長大以後」也較穩 |
| ASR 核對漏掉一句壞句 | 只看錯字，沒注意漏字 | 漏字一律當壞句 |
| 繁體「湯匙」唸成怪音（《密度》） | VoxCPM2 對繁體字不熟 | 送 TTS 前一律 OpenCC 轉簡體 |
| 「變乾」唸成 qián | 多音字判斷錯誤，TTS 無拼音標註 | 送 TTS 時以同音字「甘」替換 |
| 看圖擴寫加入多餘角色 | 8002 照圖把角色塞進特寫 | 擴寫後程式檢查角色名稱，人工刪除 |
| 物體先浮後沉（《密度》S08 軟木塞、積木） | 首幀裡浮物畫成懸在水中，H3 照物理讓它沉 | 加尾幀鎖住結果，尾幀 prompt 寫「一半露出水面」 |
| 特寫拉遠後角色變大、髮色改變（《密度》S10） | 續接特寫末幀裡沒有角色，H3 自己畫 | 首尾幀：前段末幀＋Qwen 尾幀（中景含角色） |
| 角色中途入鏡後外觀走樣（《彩虹》S02 小美變黑髮） | 首幀沒有角色，8 秒後才入鏡，H3 自己畫 | 首幀沒有、後面才入鏡的角色，一律加 Qwen 尾幀（同《密度》S10）；角色參考用只裁出該角色的圖 |
| 續接段場景變成室內（《彩虹》S07） | 切塊的第 5 格右半部背景是室內牆面，8002 照圖寫成 "sunlit room"；分鏡沒寫場景 | 續接段每列也要寫場景；切塊後看背景是否和分鏡場景一致 |
| 一鏡到底用 Ref2VA（參考圖生影片）接續，段首第 2 幀硬跳回原始首幀構圖（《會議室》S04） | 參考圖是整張場景首幀，構圖也被當成目標；攝影機已移開時和第 0 幀錨點衝突（推測，未做對照） | 有運鏡時先用 FL2VA 接續（沒有跳，但外觀會慢慢漂移）；定機位才用整張首幀當參考圖 |
| 有配音錨點的段落，環境聲幾乎靜音（約 −75 dB） | H3 照錨點音檔生聲音，句子以外沒有補環境聲，prompt 寫了雨聲也一樣 | 環境聲另用 T2VA（文生影片）生一段空景，取聲音循環後混入（`adshoot/run_rain.sh`、`mix.sh`） |
| 近景首幀用「人物裁圖＋全景」當參考，seed 1 四張全部整張照抄全景（《會議室》） | 全景參考圖被當成要畫的畫面 | 直接看 seed 2、3；要省時間就只給人物裁圖（未測） |
| 剪接到近景時，坐在旁邊的人和桌上的東西消失（《會議室》，使用者抓到） | 近景首幀 prompt 寫「只有這一個人」，沒核對全景座位 | 從全景首幀裁 16:9 實際取景，叫 Qwen 照同一構圖重畫清晰（`adshoot/fix_frames.py`）；檢查時逐顆對全景座位，不只比臉和衣服 |
| 有配音錨點時，原始音檔偏小聲的角色，H3 輸出更小（助理比別人低約 15 dB） | 推測 H3 照錨點音量生聲音，小聲的更小 | 成品不用 H3 的聲音，把原始 TTS 調平後放回錨點秒數（`mux.py` 本來就這樣做） |
| 太陽畫在彩虹前方（《彩虹》S05） | prompt 沒寫太陽位置，H3 自己加太陽 | 光學題材的 prompt 寫明光源位置（太陽在背後、不出現在前方天空）；第一次只加這句仍失敗，因為分鏡 8–12 秒寫「抬手遮陽」，H3 為了遮陽在前方畫太陽 → 動作也不能暗示光源方向 |
| 每段都出現木桌（《彩虹》S03、S05、S09） | 場景道具寫進 config 的 `style_en`，變成全片共用 | 風格欄只寫畫風；場景寫在各段分鏡 |
| 照整格原圖加進多餘角色（《彩虹》S09） | 兩段共用一格，8002 看到整格 | 原圖依段切塊，分鏡寫明「畫面只有某某」 |
| 林博士聲音小聲聽不清楚 | 各角色 TTS 響度差到 14 dB（林博士 −28.6 LUFS） | mux.py 每句統一 −20 LUFS |
| 四篇 music1 配樂全都唱出「寶貝寶貝」（自然小探險隊第二批） | music1 對同一支配樂 prompt 固定出人聲 | 同系列直接沿用已驗收的配樂（`seasons/music/bgm.wav`）；`pipeline.sh` 會覆寫 `bgm.wav`，每次重跑後要複製回來再跑 `mux.py` |
| 林博士變成陌生人（《影子》S04–S07） | 首幀刻意不畫林博士，他中途入鏡由 H3 自己畫 | 後段會出現的角色一律畫進首幀（加 `char_lin` 參考圖），不要排除 |
| 混音後掉台詞（《月食》S11 重疊、《影子》S08 最後一句被推出片尾） | DTW 對齊錯位 | 混音版逐段跑 ASR；壞段刪掉 `align.json` 該段或手改 `lipsync.json` 起訖秒再 `mux.py` |
| 一段裡要呈現兩種狀態（《月食》S05 偏食＋半影月食），後半變紅 | 一張首幀只能定一種狀態，H3 自己演變 | 拆成兩段（S05A／S05B），各有首幀 |
| 日環食畫成小黑點、日偏食像月牙、月偏食缺口鋸齒 | prompt 描述不夠具體 | 日環食寫「黑色月球幾乎和太陽一樣大，停在正中央，只露出外圈細亮環」，不寫 corona；月偏食寫「影子邊緣是平滑的大圓弧」 |
| 漫畫格順序調換後，8006 分鏡同一事件寫兩次、漏掉另一格（第六集紙飛機寫兩次、沿途風景不見） | `draft_storyboard.py` 依 `panel_notes` 的格號送原圖 `panel-NN.png`，notes 換了內容但原圖沒換，8006 照原圖又寫一次 | 調換格序時，連 `panel_dir` 的原圖檔名一起對調，或手修分鏡；分鏡交出前核對每格都有出現 |
| 台詞被截斷成「…第五枚印章「科學印」（`<d>` 少了後半句） | 台詞裡有巢狀引號，`expand.py`／`tts.py` 的正則以第一個 `」` 結尾 | 台詞內層一律用『』（『科學印』）；`storyboard.md` 與 `lines.json` 一起改 |
| 只有地圖的段落畫出月台和列車（第六集 S19） | 首幀 prompt 開頭固定帶 config 的 `style`，裡面寫了高鐵站場景 | 無人物的地圖／空景段，首幀 prompt 不帶 style 句、不給參考圖，寫「整個畫面被地圖填滿、看不到背景」 |
| 「台南站大廳」四段都畫成月台（第六集） | `style` 寫了「高鐵站月台」，Qwen-Image 被它帶走 | 使用者接受月台；要室內大廳得從 `style` 拿掉月台字樣再重跑 |
| 每列一個 `[Shot N]` 時每列都硬切（第七集 S01 5 秒切到背影） | 官方 `[Shot N]` 就是切鏡 | `prompt_format: official_mixed`：一場戲換視角才開 `[Shot N]`，同視角用 `At 00:0X.000, within the same continuous shot` |
| mixed 下 H3 仍自己切（第七集 S01、S04、S07） | 分鏡鏡頭欄寫「近景／中近景」或動作是「轉頭望向遠處」，H3 當成換鏡 | 同一場戲鏡頭欄統一寫「中景」，要特寫才寫特寫；動作寫成原地完成 |
| 鸚鵡的台詞變成悟空動嘴（第六集、第七集 S16） | 說話的鸚鵡停在悟空肩上，H3 分不清 | prompt 寫鸚鵡說話時先飛離肩膀、悟空全程閉嘴；更好是首幀就讓鸚鵡站在別處 |
| 生首幀時 TTS 還開著，立繪一張 436 秒（關掉後 169 秒） | 記憶體被搶 | `qwen_frame.py` 開跑前自動關 TTS |
| 「101」TTS 唸成一百零一 | 數字讀法 | config `pronounce` 加 `101→一零一`（字幕保留 101） |
| 獨立段畫風不一致（部分偏 3D） | t2va 段落沒有共用參考 | 尚未解決：可改為每段都用 Qwen-Image 首幀 |
| HyperFlow 14B（社群壓縮版）宣稱快 2.5 倍，在 Spark 上只快 17%（190–200 秒 vs 31B＋Flex 230–240 秒，12 秒草稿），盲選 31B 贏 4:2（2026-11-18，owl01v2 S01–S03） | 2.5 倍是 16G 顯卡跑 31B 原版塞不進顯存時比出來的；Spark 是 121G 統一記憶體，31B 本來就沒有這個瓶頸。另外 14B 改過模型結構，31B 用的 Flex／Turbo／換人 LoRA 都不能用 | 預設維持 31B＋Flex。`H3_DIFFUSION=hyperflow` 留著需要時用，只支援 FL2VA（首幀生影片），不能搭換人。詳見 [hyperflow-ab-plan.md](hyperflow-ab-plan.md) |

## 時間參考（本例）

| 步驟 | 耗時 |
|---|---|
| 8002 擴寫 10 段 | 約 3 分鐘 |
| TTS 25 句＋5 個參考音 | 約 3 分鐘 |
| ASR 25 句 | Xavier 約 6 分鐘；Spark 按需約 15 秒 |
| H3 10 段（672×384） | 約 55 分鐘 |
| Qwen-Image 首幀 3 張（turbo int8） | 約 1 分鐘（《密度》7 段×3 張約 10 分鐘，首張含載入約 1 分鐘） |
| 合成＋壓字幕 | 約 2 分鐘 |

## 尾幀（官方說明，2026-10-29 查證）

H3 官方支援三種圖片錨定：首幀（I2VA）、尾幀（L2VA）、首尾幀（FL2VA，兩張圖）。
- 尾幀寫法：`<Picture 1> (from [Shot N]) aligns with the S.SS-second mark of the target video.`（S.SS＝片長，取兩位小數）
- 首尾幀：Picture 1 用首幀句，Picture 2 用上面的尾幀句；官方建議單一 [Shot]，讓模型連續內插。
- 不支援片中任意秒數的關鍵幀。
- 用途：續接段的「特寫拉遠」要角色入鏡時，可用「前段末幀＋Qwen 尾幀」鎖住角色外觀；物理結果（浮/沉）也能用尾幀鎖定。
- 實作：放 `<篇目>/frames/SXX_end.png`、config `last_frames` 列入該段 → expand.py 加尾幀句、run_series.sh 傳 `H3_LAST_FRAME`（Spark bench.py 接到 MiniMaxH3ImageToVideo 的 last_frame）。
- 尾幀用 Qwen-Image 做，參考圖放該段首幀（或前段末幀＋角色圖）；浮在水面的物體要寫「一半露出水面」，否則 Qwen 會畫成懸在水中，H3 就會讓它沉下去（密度 S08）。

## 單鏡運鏡與分身特效（2026-11-02，工作室開場片實驗）

非漫畫篇目：以參考照風格合成「我在工作室」開場片（快轉分身 → 坐下寫字 → 推近 → 抬頭看鏡頭），素材在 Spark `~/h3-bench/intro/`。學到的事：

- **段與段之間一律尾幀接首幀**：下一段首幀要從上一段影片擷取（`ffmpeg -sseof -0.05 ... -frames:v 1`），不要另外用 Qwen 生一張「差不多」的圖，構圖／姿勢／光線一不同就是跳接。用 Qwen 圖當下一段首幀、再用推近＋溶接掩飾，使用者仍看得出來。
- **首尾幀景別差太大，H3 會在片中自己跳切**：全景首幀＋特寫尾幀（8 秒）在第 3 秒硬切；全景首幀＋中景尾幀（5 秒）也在 2.4 秒一幀跳到中景。`select=gt(scene,0.2)` 抓得到大跳，小一級景別的跳要看逐幀圖（fps=6 拼圖）。推近要一段只推一級景別，或不給尾幀讓它自由推。
- **尾幀前會靜止**：H3 快到尾幀時人物停住約 1–1.5 秒；剪接點要用 `freezedetect=n=0.002:d=0.15` 找靜止段、切在靜止前，否則看起來是「停頓一下再跳」。下一段開頭也常有約 0.3 秒靜止，一起剪掉。
- **不要在草稿上數位推近**：672×384 全景裡臉只有約 15–20 像素，模型逐幀猜五官，再 crop 放大就變形。要特寫就讓 H3 在 1376×768 用特寫首／尾幀原生生成（`H3_RESOLUTION=full`，studio/bench.py；8 秒約 13 分鐘，草稿約 2.5 分鐘）。
- **Ref2VA 不能和首尾幀同時用**（bench.py 的 `H3_INFERENCE_MODE` 二選一）；要鎖臉就讓首尾幀本身是大臉。
- **快轉分身做法**：同一張空場首幀＋同一張坐下尾幀＋固定鏡頭，換動作描述與 seed 生成多支（本例 4 支，都在約 9 秒坐下）；背景完全對齊，所以可直接疊。平均混合（`mix`）每人只剩 1/N 透明度太淡；人物比背景暗時用 `blend=all_mode=darken` 逐支疊，人全部是實體，最後一起坐下自然合一。再 `tmix` 拖影＋`setpts=PTS/3` 快轉。缺點：整體略變暗、合一瞬間有約 0.4 秒疊影；要更乾淨需做空場底板＋逐支人物遮罩。
- **Qwen 改圖（7860 `/send_to_comfy`）**：image1＝底圖（editor background），`/add_single_ref` 加的圖依序成為 image2…；同一個 gradio_client Client 才共用參考圖狀態。改圖會沿用底圖尺寸（1120×637 底圖→1344×768），不照 aspect 選項。要求「鏡頭拉遠」從特寫圖改常常失敗，從全景圖改「鏡頭推近成中景」比較成功。
- Qwen ComfyUI（8188）和 H3 記憶體互斥：7860 送出失敗（Connection refused）通常是 `qwen-image-comfyui` 被停掉，`docker start` 即可；跑 H3 前再 `docker stop`。

## 真人多人對話戲（2026-12-22，《會議室》實驗）

四個人、八句對白、45 秒，672×384 草稿，Flex。腳本在 `projects/comic-video/adshoot/`（目前只在本機，未進 git）。多半只跑一個 seed，當線索看。

| 做法 | 俗名 | 結果 |
|---|---|---|
| FL2VA 接四段 | 首幀生影片，一鏡到底 | 沒有跳鏡；越後面越走樣（導演頭髮變灰白、筆電畫面變空白、杯子和窗戶改變） |
| Ref2VA 接四段 | 參考圖生影片，一鏡到底 | 人物場景穩定；34 秒硬跳回開頭構圖 |
| Ref2VA 六顆剪接 | 全景＋四近景＋全景 | 鏡頭內沒有跳鏡，人和衣服一致 |

- **多人對話優先用剪接**：每顆都從乾淨首幀開始，走樣不會累積。真的要一鏡到底，先用 FL2VA，並接受外觀漂移
- **近景首幀從全景裁**：定案全景 → 裁 16:9 實際取景 → Qwen 照同一構圖重畫清晰（`fix_frames.py`）。旁人、桌上物會留在原位；prompt 另外寫明旁邊是誰、整顆都在畫面裡
- **檢查近景要逐顆對全景座位**，不能只比臉和衣服（第一版導演從攝影師旁邊消失，是使用者抓到的）
- **省鏡頭數**：一句放畫外音、拍聽的人；或讓旁邊的人在同一顆裡開口（攝影師近景，導演在後面插話，H3 做得到）
- **H3 自己配音**：prompt 寫每個人的年齡、音色、台灣口音，不給音訊錨點，8 句 ASR 內容都對。每顆分開生成，同一個人的音色可能不一致；口音與一致性待使用者試聽，還不能定為預設
- **用選定配音**：TTS 當錨點，成品放回調平後的原始 TTS
- **雨聲**：兩種配音方式寫在 prompt 裡都幾乎聽不到（約 −55～−75 dB），另生一段空景取聲音混入；台詞 −18 LUFS、雨聲 −36 LUFS
- **畫面指定中文字**：Qwen 小字會寫錯筆畫（三個 seed 的「攝」都壞），用真字型貼回首幀（`fix_title.py`）；草稿影片裡仍會糊，1376×768 未測
- **8006**：分鏡起稿會搬錯、重複台詞；動作英譯寫過「閉著嘴說話」、提到畫面外的人。用程式檢查後重寫（`cut_prompts.py`），台詞一律由程式逐字帶入

下次的順序：定全景 → 從全景裁近景首幀 → 逐顆對座位 → H3 自己配音跑一版草稿給使用者聽，再決定要不要換配音。

## 日文版（2026-11-02，《凝結》）

- 計畫與各篇進度見 `docs/japanese-version-plan.md`；目錄 `<篇目>_ja/`，Spark 上 `video`、`music` 用 symlink 指回中文版，`sfx/` 只連 `*_novocals.wav`（`lipsync.json`、`align.json` 是對中文台詞量的，不能沿用）
- **ASR 不能用 Breeze**：Breeze 會把日文直接翻成中文。config 設 `"lang": "ja"`，`asr_check.py` 會改用 Spark 上的 `ggml-large-v3-turbo.bin`（`asr_spark.sh` 的 `ASR_MODEL_FILE`）；Spark 不能跑時直接停，不退回 Xavier
- 日文 ASR 判讀：同音異字（梅雨＝露）代表字音對；多出音節（水油蒸気）或不同音（超温、女王）是壞句
- **Whisper 驗不出讀音錯**：它照文意寫字，は 唸成 ha、常温 唸成 ちょうおん 都照樣寫對（《凝結》S04_04、S05_05 都這樣漏掉）。`lang: ja` 時 `asr_check.py` 會接著跑 `phoneme_check.py`：Spark 上 `facebook/wav2vec2-xlsr-53-espeak-cv-ft` 聽實際音素，和 `pronounce` 全假名逐音比對，標出 j↔ch、z↔s、w↔h 對調與整句相似度 < 0.6 的句子。k/t 被聽成 g/d 是正常的清音濁化，不算。標出的句子再人工試聽
- Windows 上跑 `tts.py`／`asr_check.py` 要設 `PYTHONIOENCODING=utf-8`，否則片假名檔名印出時 cp950 報錯中斷
