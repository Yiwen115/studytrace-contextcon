# ContextCon｜StudyTrace 設計與 Demo 規劃

更新：2026-12-21。截止：**2027-01-18（週一）15:59 台灣時間**
（官方寫 2027-01-17 23:59 PT，換算台灣 +16 小時）。建議 01-17 前送出，不要壓線。

## 官方評分標準與對策

| 項目 | 權重 | StudyTrace 怎麼拿分 |
|---|---:|---|
| Use of Meko | 30% | conversations、memory、learning、knowledge、artifacts、decision tracing 全部用到（見 README 對照表）；private → shared 晉升流程要入鏡 |
| Impact & usefulness | 25% | 真實問題：AI 家教每堂課失憶、重複失敗提示；學習型應用也對清大學科所推甄有故事 |
| Technical execution | 20% | 可跑 Demo＋測試＋零依賴；Meko 模式與離線模式同一套程式 |
| Innovation | 15% | 共享的不是聊天紀錄，是「哪種教法修好哪種迷思概念」的教學證據，經同意才匿名晉升 |
| Presentation | 10% | 5 分鐘內影片照下方腳本；README 已是英文投稿版 |

獎項：冠軍 US$4,000、亞軍 2,500、季軍 1,500、Best use of shared memory 1,000、
People's choice 1,000。主攻 **Best use of shared memory**＋前三名，不拚人氣獎。
主題選 **07 Show Your Work（auditability，開放領域）**，學習應用合法入題；
同時秀 token 節省數字，沾 08 的光但不改主題。

## 作品設計（已寫好程式）

三個 Agent 共用一個 Meko datapack：

1. **Diagnostic Agent**：從錯誤答案判斷迷思概念（相關≠因果），寫入記憶。
2. **Tutor Agent**：教之前先 `context_search` 查「這位學生什麼教法失敗過」
   ＋「社群匿名模式」，避開失敗提示，換教法。
3. **Planner Agent**：依記錄的結果更新精熟度、排間隔複習。

隱私治理（評審會看）：私人記憶不外流；只有經學生同意、去識別化的
「概念＋教法＋結果」模式才能 `memory_promote` 到共享記憶。
每一步都有 decision trace：查了什麼、決定什麼、為什麼、拒絕了哪個替代方案。

檔案：`app/studytrace.py`（三 Agent＋記憶層）、`app/meko_client.py`（MCP client）、
`app/server.py`＋`app/index.html`（Demo UI）、`app/seed_knowledge.py`（教材上傳）、
`data/curriculum.md`（知識庫種子）、`tests/`（3 個測試）。

## Li 要註冊／準備的帳號（照順序做）

### 1. HackerEarth（報名與繳交平台）
1. 到官方頁 https://www.hackerearth.com/lp/challenges/contextcon 按 Register。
2. 用常用 Gmail 註冊／登入 HackerEarth，驗證信箱。
3. 報名表官方要求：Name、Email、Company、LinkedIn profile、GitHub profile。
   - Company：學生可填學校名稱（或 Student＋學校），不要亂填公司。
   - 沒有 LinkedIn／GitHub 就先各註冊一個，GitHub 之後要放公開 repo。
4. 隊伍 1–4 人，個人參賽即可（team of 1）。
5. 報名完成後截圖或告訴 Muse，Muse 再核對繳交欄位。

### 2. Meko（作品必須用的共享記憶層，免費）
1. 到 Meko Cloud 註冊免費帳號（同一個 Gmail 即可）：https://cloud.mekodata.ai
2. 登入後建立一個 datapack，命名例如 `studytrace-contextcon`，複製它的 ID。
3. Settings → API Keys → Generate API key，命名 `studytrace`。
   **Key 只顯示一次**，先存進自己的密碼管理器，不要貼到聊天室、不要 commit。
4. 把 datapack ID 告訴 Muse（ID 不是密碼）；API key 只放在自己電腦的
   環境變數或 `.env`（已 gitignore）。若要 Muse 在這邊實測 Meko 模式，
   再用安全輸入方式提供，不要直接貼在對話裡。
5. 免費額度注意：conversation turns 1,000、memory adds 10,000、
   各類搜尋各 1,000（終身額度）。Demo 用量很小，夠用；不要寫無限迴圈狂打。

### 3. GitHub（繳交要公開 repo）
1. 建 public repo，例如 `studytrace-contextcon`。
2. 把本資料夾推上去（確認 `.env`、`data/memory.json` 沒被 commit）。
3. README 已寫好安裝與 Meko 設定說明。

## Demo 影片腳本（<5 分鐘，英文旁白或英文字幕）

| 時間 | 畫面 | 講什麼 |
|---|---|---|
| 0:00–0:30 | 標題＋問題 | AI tutors forget; they repeat failed hints; teachers can't audit why. |
| 0:30–1:20 | Session 1（Mia） | 診斷迷思概念→類比教法→失敗→寫入 Meko 記憶（秀 datapack 畫面） |
| 1:20–2:20 | Session 2（Mia） | Tutor 查到失敗紀錄，換視覺反例，成功；精熟度與複習日更新 |
| 2:20–3:10 | Promote＋Leo | 同意後匿名晉升；新學生第一天就跳過失敗教法 |
| 3:10–4:00 | Decision trace＋token 數字 | 逐條回答 why；歷史全塞 vs 只送檢索切片的 token 對比 |
| 4:00–4:40 | 架構圖＋結尾 | 三 Agent、一 datapack、Meko 功能對照；下一步教師儀表板 |

錄影前檢查：backend 徽章要顯示「Meko Cloud datapack」（不是 local），
Meko portal 裡要看得到 memories／conversations／artifact，證明真的有接。

## 時程（到截止前）

- 12-21～12-28：Li 註冊 HackerEarth＋Meko＋GitHub；Muse 用真 datapack 實測
  （context_search 回傳格式、memory_promote、knowledge 上傳、artifact）。
- 12-29～01-05：依實測修正 client；補第二個概念或教師檢視頁（有餘力才做）。
- 01-06～01-11：錄 Demo 影片、推 GitHub、寫 HackerEarth 投稿文案。
- 01-12～01-16：完整彩排繳交欄位（影片連結、repo、文件），01-17 前送出。
- 作品完成待繳交時，聊天室改名「待繳交｜ContextCon」；Li 說交完了改
  「已繳交｜ContextCon」。

## 風險與備案

- Meko API 回傳格式與文件略有出入：client 已做容錯解析；實測後微調。
- 免費額度或服務中斷：離線模式可完整 Demo，但影片與投稿必須證明 Meko 模式跑過，
  所以註冊要早，不要拖到 1 月。
- 不要用付費 LLM API（Li 的條件：不產生費用）；目前 Agent 是規則式＋記憶驅動，
  零費用，且 decision trace 更可稽核，這正是主題 07 要的。
