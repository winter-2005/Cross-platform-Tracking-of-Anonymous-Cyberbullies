import config  # 统一读取 .env，勿删
import sys
import os
import json
import time
import asyncio
import requests
import warnings
import math
import threading
import uuid
from datetime import datetime

# Import FastAPI components
from fastapi import FastAPI, BackgroundTasks, Body
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
import subprocess
from similarity_service import SimilarityService
from trend_engine import TrendEngine

# Disable SSL warnings and verification for local dev environment
requests.packages.urllib3.disable_warnings()
os.environ["CURL_CA_BUNDLE"] = ""
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

# 导入我们的核心引擎
# 注意：我们需要确保这些脚本在当前目录下，并且没有副作用（如直接运行 main）
# 幸运的是，我们之前的重构让它们大多有了 if __name__ == "__main__" 保护
try:
    import graph_engine as ge
    import gnn_engine as gnn
except ImportError:
    print("Warning: Could not import graph/gnn engines directly. APIs might fail.")

app = FastAPI()


@app.middleware("http")
async def no_cache_html(request, call_next):
    """HTML 页面禁止强缓存：重做后刷新即可看到新版，避免旧页驻留。"""
    resp = await call_next(request)
    path = request.url.path
    if path == "/" or path.endswith(".html"):
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
        resp.headers["Pragma"] = "no-cache"
    return resp

# ---- 每小时快照（临时任务，到点自动停）----
import threading
from datetime import datetime as _dt

_SNAP = {"enabled": False, "until": "", "count": 0, "last": None, "started_at": ""}


def _snapshot_loop():
    from snapshot_job import run_once
    while _SNAP["enabled"]:
        if _SNAP["until"]:
            try:
                until = _dt.strptime(_SNAP["until"], "%Y-%m-%d %H:%M")
                if _dt.now() > until:
                    _SNAP["enabled"] = False
                    print(f"[snapshot] 到达截止时间 {_SNAP['until']}，停止定时任务")
                    return
            except ValueError:
                pass
        try:
            _SNAP["last"] = run_once()
            _SNAP["count"] += 1
        except Exception as e:
            print("[snapshot] 失败", type(e).__name__, str(e)[:80])
        for _ in range(3600):
            if not _SNAP["enabled"]:
                return
            time.sleep(1)


@app.on_event("startup")
def _start_snapshot():
    if os.getenv("SNAPSHOT_SCHEDULE", "0") != "1":
        return
    _SNAP.update(enabled=True, until=os.getenv("SNAPSHOT_UNTIL", ""),
                 started_at=_dt.now().strftime("%Y-%m-%d %H:%M"))
    threading.Thread(target=_snapshot_loop, daemon=True).start()
    print(f"[snapshot] 定时任务已启动，截止 {_SNAP['until'] or '未设置'}")

# Add CORS Middleware to allow requests from frontend (e.g. Live Server on port 5500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup_event():
    # Initialize the model on startup
    # try:
    #     SimilarityService.get_instance()
    # except Exception as e:
    #     print(f"Error initializing SimilarityService: {e}")
    pass

# 静态文件服务
app.mount("/static", StaticFiles(directory="大创网页"), name="static")
app.mount("/data", StaticFiles(directory="大创网页/data"), name="data")
app.mount("/assets", StaticFiles(directory="大创网页/assets"), name="assets")
if os.path.isdir("报告"):
    app.mount("/reports", StaticFiles(directory="报告"), name="reports")

@app.get("/")
async def read_index():
    return FileResponse("大创网页/home.html")

@app.get("/index.html")
async def read_index_explicit():
    # 旧功能页已归档到 _legacy，统一回总览
    return FileResponse("大创网页/home.html")

@app.get("/home.html")
async def read_home():
    return FileResponse("大创网页/home.html")

@app.get("/legal.html")
async def read_legal():
    return FileResponse("大创网页/legal.html")


@app.get("/analysis.html")
async def read_analysis():
    return FileResponse("大创网页/analysis.html")


@app.get("/political.html")
async def read_political():
    return FileResponse("大创网页/political.html")


@app.get("/graph.html")
async def read_graph():
    return FileResponse("大创网页/graph.html")


@app.get("/report.html")
async def read_report_page():
    return FileResponse("大创网页/report.html")


@app.get("/thread.html")
async def read_thread_page():
    return FileResponse("大创网页/thread.html")


@app.get("/api/thread/{tid}")
async def get_thread(tid: str, focus: str = ""):
    """站内原帖定位：返回已采集的该帖回复（楼层、作者、时间、IP、正文），并标出 focus 楼层。"""
    tid = str(tid or "").strip()
    focus = str(focus or "").strip()
    rows = []
    try:
        rows = json.load(open(".workbuddy/m01/hupu_raw.json", encoding="utf-8"))
    except Exception:
        rows = []
    items = []
    title = ""
    board = ""
    ext_url = ""
    for r in rows:
        if str(r.get("tid") or "") != tid and str(r.get("native_id") or "") != focus:
            continue
        if not title and r.get("title"):
            title = r["title"]
        if not board and r.get("board"):
            board = r["board"]
        if not ext_url and r.get("url"):
            ext_url = r["url"]
        items.append({
            "id": r.get("native_id") or "", "floor": r.get("floor"),
            "author_uid": r.get("author_uid") or "", "name": r.get("author_name") or "—",
            "time": r.get("created_at") or "", "ip": r.get("ip_location") or "",
            "board": r.get("board") or "", "text": (r.get("text") or "")[:1200],
            "is_focus": str(r.get("native_id") or "") == focus,
        })
    items.sort(key=lambda x: (x["floor"] is None, x["floor"] if x["floor"] is not None else 10**9, x["time"]))
    if not ext_url and tid:
        ext_url = f"https://bbs.hupu.com/{tid}.html"
    return JSONResponse({"tid": tid, "focus": focus, "title": title or f"帖子 {tid}",
                         "board": board, "url": ext_url, "total": len(items),
                         "has_focus": any(x["is_focus"] for x in items), "items": items})

# --- API Endpoints ---

@app.get("/api/risk")
async def get_risk():
    """风险榜：来自实跑结果（导出脚本生成），不做实时重算。"""
    path = "大创网页/data/risk.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "risk.json 未生成，先跑 scripts/export_web_data.py"}, status_code=404)
    with open(path, encoding="utf-8") as f:
        return JSONResponse(json.load(f))


@app.get("/api/graph")
async def get_graph():
    """账号共现网络：节点、边、社区规模。"""
    path = "大创网页/data/graph.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "graph.json 未生成，先跑 scripts/export_web_data.py"}, status_code=404)
    with open(path, encoding="utf-8") as f:
        return JSONResponse(json.load(f))


_RECALL = {"model": None}


def get_recall():
    """懒加载本地召回模型，避免启动即占 1.5G 显存。"""
    if _RECALL["model"] is None:
        from recall import RecallGuard
        _RECALL["model"] = RecallGuard()
    return _RECALL["model"]


@app.post("/api/collect")
def collect_live(payload: dict = Body(...)):
    """现场采集：采一个板块的若干帖子，跑召回，返回候选。

    只采公开页面文本，不登录、不写库；结果同时落 .workbuddy/m01/live_*.json。
    """
    board = (payload.get("board") or "bxj").strip()
    threads = max(1, min(int(payload.get("threads") or 2), 6))

    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))
    from hupu_collect import list_threads, parse_thread

    tids = list_threads(board)[:threads]
    if not tids:
        return JSONResponse({"error": f"板块 {board} 未取到帖子"}, status_code=502)

    rows = []
    for tid in tids:
        rows.extend(parse_thread(tid, board))
        time.sleep(1.0)

    if not rows:
        return JSONResponse({"error": "未采到内容"}, status_code=502)

    g = get_recall()
    preds = g.predict_batch([r["text"] for r in rows], batch_size=16)
    cands = []
    for r, p in zip(rows, preds):
        if p["candidate"]:
            cands.append({
                "board": board, "tid": r["tid"], "floor": r["floor"],
                "author": r.get("author_name") or "",
                "time": r.get("created_at") or "",
                "text": r["text"][:200],
                "categories": p["categories"],
                "safety": p["safety"],
            })

    # 同一段话可能在引用/多楼层里重复出现，按前 60 字去重
    seen, uniq = set(), []
    for c in cands:
        k = c["text"][:60]
        if k in seen:
            continue
        seen.add(k)
        uniq.append(c)
    cands = uniq

    # 真实入库：按 native_id 合并进 hupu_raw.json（保留存量更完整字段），再自动重算流水
    raw_path = ".workbuddy/m01/hupu_raw.json"
    old = []
    if os.path.exists(raw_path):
        try:
            old = json.load(open(raw_path, encoding="utf-8"))
        except Exception:
            old = []
    by = {r.get("native_id"): r for r in old if r.get("native_id")}
    new_rows = 0
    for r in rows:
        k = r.get("native_id")
        if not k:
            continue
        if k not in by:
            r.setdefault("source", "live-collect")
            by[k] = r
            new_rows += 1
    merged = list(by.values())
    os.makedirs(".workbuddy/m01", exist_ok=True)
    json.dump(merged, open(raw_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    steps = []
    for script, args in _pipeline_steps():
        steps.append(_run_py_step(script, args))
        if not steps[-1]["ok"]:
            break
    out = {
        "board": board, "threads": len(tids), "collected": len(rows),
        "candidates": len(cands), "rate": round(len(cands) / len(rows), 3),
        "top": cands[:20],
        "saved_new": new_rows, "hupu_total": len(merged),
        "updated": all(x["ok"] for x in steps) and len(steps) == len(_pipeline_steps()),
        "steps": [{"name": x["name"], "ok": x["ok"], "seconds": x["seconds"]} for x in steps],
        "next": "已入库并自动重算话题/热度/预测/涉政/重点账号/前端数据",
    }
    with open(f".workbuddy/m01/live_{int(time.time())}.json", "w", encoding="utf-8") as f:
        json.dump({"summary": out, "rows": rows}, f, ensure_ascii=False)
    return JSONResponse(out)


# ---------- 网页端采集与自动更新任务（微博 / 贴吧 / 全量重算） ----------
_JOBS = {}
_JOBS_LOCK = threading.Lock()


def _now_hms():
    return datetime.now().strftime("%H:%M:%S")


def _run_py_step(script, args=None, timeout=1100):
    """跑一个项目脚本；返回步骤状态。不抛异常，失败信息留给前端展示。"""
    args = [str(a) for a in (args or [])]
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    t0 = time.time()
    root = os.path.dirname(os.path.abspath(__file__))
    script_path = script if os.path.isabs(script) else os.path.join(root, script)
    try:
        p = subprocess.run([sys.executable, "-u", script_path] + args, env=env, cwd=root,
                           capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=timeout)
        out_lines = [x for x in (p.stdout or "").strip().splitlines() if x.strip()]
        err_lines = [x for x in (p.stderr or "").strip().splitlines() if x.strip()]
        return {"name": script, "args": args, "ok": p.returncode == 0,
                "seconds": round(time.time() - t0, 1),
                "tail": " / ".join(out_lines[-3:])[-500:],
                "error": (" | ".join(err_lines[-3:])[-300:] or ("" if p.returncode == 0 else f"returncode={p.returncode} out={' '.join(out_lines[-2:])[:120]}"))}
    except subprocess.TimeoutExpired:
        return {"name": script, "args": args, "ok": False, "seconds": round(time.time() - t0, 1),
                "tail": "", "error": "超时"}
    except Exception as e:
        return {"name": script, "args": args, "ok": False, "seconds": round(time.time() - t0, 1),
                "tail": "", "error": f"{type(e).__name__}: {e}"}


def _pipeline_steps():
    """采集后的自动重算链：话题/热度/预测/涉政/前端数据与离线 bundle。"""
    return [
        ("topic_engine.py", []),
        ("forecast_backtest.py", []),
        ("forecast.py", []),
        ("political_channel.py", []),
        ("account_profile.py", []),
        ("graph_hupu.py", []),
        ("scripts/build_trend.py", []),
        ("scripts/build_problem_accounts.py", []),
        ("scripts/make_report.py", []),
        ("scripts/export_web_data.py", []),
    ]


def _create_job(kind, steps):
    with _JOBS_LOCK:
        for j in _JOBS.values():
            if j.get("status") == "running":
                return None, "已有采集/更新任务正在运行，请等待它完成"
        jid = uuid.uuid4().hex[:10]
        job = {"job_id": jid, "kind": kind, "status": "running", "started_at": _now_hms(),
               "finished_at": "", "steps": [], "error": "", "total_steps": len(steps)}
        _JOBS[jid] = job
        old_done = [k for k, v in _JOBS.items() if v.get("status") != "running"]
        for k in old_done[:-15]:
            _JOBS.pop(k, None)

    def worker():
        for script, args in steps:
            st = _run_py_step(script, args)
            job["steps"].append(st)
            if not st["ok"]:
                job["status"] = "failed"
                job["finished_at"] = _now_hms()
                job["error"] = f"{script} 失败：{st.get('error') or st.get('tail') or '返回码非 0'}"
                return
        job["status"] = "done"
        job["finished_at"] = _now_hms()
        if kind == "topic":
            try:
                job["result"] = json.load(open(".workbuddy/m01/topic_collect_last.json", encoding="utf-8"))
            except Exception:
                job["result"] = None

    threading.Thread(target=worker, daemon=True).start()
    return job, ""


@app.post("/api/collect/weibo")
def collect_weibo_job(payload: dict = Body(...)):
    """网页端微博采集：热搜/关键词 → 微博 → 热评；采完自动重算并导出前端数据。"""
    try:
        hot = max(0, min(int(payload.get("hot") or 0), 20))
        pages = max(1, min(int(payload.get("pages") or 1), 3))
        comments = max(0, min(int(payload.get("comments") or 0), 20))
        max_posts = max(1, min(int(payload.get("max_comment_posts") or 10), 40))
    except Exception:
        return JSONResponse({"error": "参数必须是数字"}, status_code=400)
    queries = (payload.get("queries") or "").strip()
    if not hot and not queries:
        return JSONResponse({"error": "请填写热搜条数或关键词（至少一项）"}, status_code=400)
    args = ["--pages", str(pages)]
    if hot:
        args += ["--hot", str(hot)]
    if queries:
        args += ["--queries", queries]
    if comments:
        args += ["--comments", str(comments), "--max-comment-posts", str(max_posts)]
    steps = [("weibo_collect.py", args)] + _pipeline_steps()
    job, err = _create_job("weibo", steps)
    if not job:
        return JSONResponse({"error": err}, status_code=409)
    return JSONResponse({"job_id": job["job_id"], "steps": [s[0] for s in steps]})


@app.post("/api/collect/tieba")
def collect_tieba_job(payload: dict = Body(...)):
    """网页端贴吧采集：热榜/指定吧 → 帖子正文 + 回复；采完自动重算并导出前端数据。"""
    try:
        hot = max(0, min(int(payload.get("hot_topics") or 0), 5))
        threads = max(1, min(int(payload.get("threads_per") or 1), 4))
        replies = max(5, min(int(payload.get("max_replies") or 15), 50))
    except Exception:
        return JSONResponse({"error": "参数必须是数字"}, status_code=400)
    bars = (payload.get("bars") or "").strip()
    if not hot and not bars:
        return JSONResponse({"error": "请填写热榜话题数或吧名（至少一项）"}, status_code=400)
    args = ["--threads-per", str(threads), "--max-replies", str(replies), "--sleep", "0.8"]
    if hot:
        args += ["--hot-topics", str(hot)]
    if bars:
        args += ["--bars", bars]
    steps = [("tieba_collect.py", args)] + _pipeline_steps()
    job, err = _create_job("tieba", steps)
    if not job:
        return JSONResponse({"error": err}, status_code=409)
    return JSONResponse({"job_id": job["job_id"], "steps": [s[0] for s in steps]})


@app.post("/api/session/relogin")
def session_relogin_job():
    """弹出可见浏览器（browser_session_auto.py），人工扫码登录微博/过贴吧验证，自动保存会话。"""
    steps = [("browser_session_auto.py", [])]
    job, err = _create_job("relogin", steps)
    if not job:
        return JSONResponse({"error": err}, status_code=409)
    return JSONResponse({"job_id": job["job_id"], "steps": ["browser_session_auto.py"],
                         "note": "已启动登录浏览器（本机桌面会弹出 Chromium）。请在窗口里扫码登录微博并过贴吧验证，最多等待 15 分钟；成功后会话自动保存并关闭窗口。"})


@app.post("/api/pipeline/refresh")
def pipeline_refresh_job():
    """不重新采集，只重算：话题/预测/涉政/前端数据与离线 bundle。"""
    steps = _pipeline_steps()
    job, err = _create_job("refresh", steps)
    if not job:
        return JSONResponse({"error": err}, status_code=409)
    return JSONResponse({"job_id": job["job_id"], "steps": [s[0] for s in steps]})


@app.get("/api/job/{jid}")
def get_job(jid: str):
    job = _JOBS.get(jid)
    if not job:
        return JSONResponse({"error": "任务不存在或已过期"}, status_code=404)
    return JSONResponse(job)


REVIEW_PATH = ".workbuddy/m01/manual_reviews.json"
PROBLEM_PATH = ".workbuddy/m01/problem_accounts.json"
AUTO_STATUS_PATH = ".workbuddy/m01/auto_status.json"


def _load_reviews():
    try:
        return json.load(open(REVIEW_PATH, encoding="utf-8"))
    except Exception:
        return {}


@app.get("/api/reviews")
def get_reviews():
    return JSONResponse({"reviews": _load_reviews()})


@app.post("/api/review")
def post_review(payload: dict = Body(...)):
    """人工研判：确认问题 / 排除误报 / 撤销，落 manual_reviews.json 并刷新重点账号。"""
    uid = str(payload.get("uid") or "").strip()
    action = str(payload.get("action") or "").strip()
    if not uid or action not in ("confirm", "reject", "reset"):
        return JSONResponse({"error": "需要 uid 与 action=confirm|reject|reset"}, status_code=400)
    rv = _load_reviews()
    if action == "reset":
        rv.pop(uid, None)
    else:
        rv[uid] = {"decision": {"confirm": "confirmed", "reject": "rejected"}[action],
                   "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                   "note": str(payload.get("note") or "")[:200]}
    os.makedirs(os.path.dirname(REVIEW_PATH), exist_ok=True)
    json.dump(rv, open(REVIEW_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    steps = []
    for script in ("scripts/build_problem_accounts.py", "scripts/make_report.py", "scripts/export_web_data.py"):
        steps.append(_run_py_step(script, []))
        if not steps[-1]["ok"]:
            break
    data = {"summary": {}, "accounts": [], "resolved": []}
    acc = None
    try:
        data = json.load(open(PROBLEM_PATH, encoding="utf-8"))
        acc = next((a for a in (data.get("accounts") or []) + (data.get("resolved") or []) if a.get("uid") == uid), None)
    except Exception:
        pass
    return JSONResponse({"ok": all(x["ok"] for x in steps), "uid": uid,
                         "decision": (rv.get(uid) or {}).get("decision", "pending"),
                         "reviews": rv, "account": acc,
                         "problem_summary": data.get("summary"),
                         "problem_accounts": data,
                         "steps": [{"name": x["name"], "ok": x["ok"], "seconds": x["seconds"]} for x in steps]})


@app.post("/api/political/manual")
def political_manual(payload: dict = Body(...)):
    """涉政复核结果人工改判：action=violation（需 labels R2/R3/R5）或 clear（判为不违法）。"""
    nid = str(payload.get("native_id") or "").strip()
    action = str(payload.get("action") or "").strip()
    labels = [x for x in (payload.get("labels") or []) if x in ("R2", "R3", "R5")]
    if not nid or action not in ("violation", "clear"):
        return JSONResponse({"error": "需要 native_id 与 action=violation|clear"}, status_code=400)
    path = ".workbuddy/m08/political_review.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "尚无复核记录"}, status_code=404)
    review = json.load(open(path, encoding="utf-8"))
    if nid not in review:
        return JSONResponse({"error": "该条尚未复核，先点「复核下 3 条涉政」"}, status_code=404)
    item = review[nid]
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if action == "violation":
        if not labels:
            labels = ["R2"]
        item.update({"labels": labels, "violation": True, "manual": True, "reviewed_at": now})
        if not item.get("role"):
            item["role"] = "A"
        if not item.get("intensity"):
            item["intensity"] = 2
    else:
        item.update({"labels": [], "violation": False, "manual": True, "reviewed_at": now})
        if not item.get("role"):
            item["role"] = "E"
    json.dump(review, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    try:
        import importlib
        import political_channel
        importlib.reload(political_channel)
        political_channel.build()
    except Exception as e:
        return JSONResponse({"error": f"已保存改判但重建频道失败：{e}"}, status_code=500)
    return JSONResponse({"ok": True, "native_id": nid, "violation": bool(item.get("violation")),
                         "labels": item.get("labels") or [], "manual": True})


@app.post("/api/collect/topic")
def collect_topic_job(payload: dict = Body(...)):
    """一键话题采集：同一关键词到所有勾选平台（虎扑/微博/贴吧）采集 → 自动入库与全链路重算。"""
    q = str(payload.get("query") or "").strip()
    if not q:
        return JSONResponse({"error": "请填写话题关键词"}, status_code=400)
    allowed = {"hupu", "weibo", "tieba"}
    plats = payload.get("platforms") or ["hupu", "weibo", "tieba"]
    if isinstance(plats, str):
        plats = [x.strip().lower() for x in plats.split(",")]
    plats = [p for p in plats if p in allowed] or ["hupu", "weibo", "tieba"]
    try:
        threads = max(1, min(int(payload.get("threads") or 2), 4))
        replies = max(5, min(int(payload.get("replies") or 10), 40))
        pages = max(1, min(int(payload.get("pages") or 1), 3))
        comments = max(0, min(int(payload.get("comments") or 2), 10))
    except Exception:
        return JSONResponse({"error": "参数必须是数字"}, status_code=400)
    args = ["--query", q, "--platforms", ",".join(plats), "--threads", str(threads),
            "--replies", str(replies), "--pages", str(pages), "--comments", str(comments)]
    steps = [("topic_collect.py", args)] + _pipeline_steps()
    job, err = _create_job("topic", steps)
    if not job:
        return JSONResponse({"error": err}, status_code=409)
    return JSONResponse({"job_id": job["job_id"], "query": q, "platforms": plats,
                         "steps": [s[0] for s in steps]})


# ---------- 后台自动巡检（启动即运行，周期采集热榜并重算） ----------
_AUTO_STATE = {"enabled": False, "running": False,
               "interval_min": int(os.getenv("AUTO_REFRESH_MIN", "15") or 15),
               "first_delay": int(os.getenv("AUTO_FIRST_DELAY", "6") or 6)}
_AUTO_LOCK = threading.Lock()


def _load_auto_status():
    try:
        st = json.load(open(AUTO_STATUS_PATH, encoding="utf-8"))
    except Exception:
        st = {"enabled": _AUTO_STATE["enabled"], "cycle": 0, "last_start": "", "last_finish": "",
              "sources": {}, "pipeline": {}, "summary": "尚未运行"}
    st["enabled"] = bool(_AUTO_STATE["enabled"])
    st["running"] = bool(_AUTO_STATE["running"])
    st["interval_min"] = _AUTO_STATE["interval_min"]
    return st


def _write_auto_status(st):
    os.makedirs(os.path.dirname(AUTO_STATUS_PATH), exist_ok=True)
    json.dump(st, open(AUTO_STATUS_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def _src_detail(step):
    tail = (step.get("tail") or "").strip()
    err = (step.get("error") or "").strip()
    if step.get("ok"):
        # 取输出里的中文结果行（优先含「新增 / 汇总 / 刷新」的行）
        parts = [x.strip() for x in tail.replace(" / ", "\n").splitlines() if x.strip()]
        pick = [x for x in parts if any(k in x for k in ("新增", "刷新", "汇总", "取 ", "累计"))]
        return (pick[-1] if pick else (parts[-1] if parts else "完成"))[:160]
    return (tail or err or "失败")[:160]


def _auto_cycle(manual=False):
    if not _AUTO_LOCK.acquire(blocking=False):
        return {"skipped": True, "reason": "上一轮自动巡检仍在运行"}
    _AUTO_STATE["running"] = True
    prev = {}
    try:
        prev = json.load(open(AUTO_STATUS_PATH, encoding="utf-8"))
    except Exception:
        pass
    cycle = int(prev.get("cycle") or 0) + 1
    st = {"enabled": True, "running": True, "manual": bool(manual), "cycle": cycle,
          "interval_min": _AUTO_STATE["interval_min"],
          "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
          "last_start": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
          "last_finish": prev.get("last_finish", ""), "sources": {}, "pipeline": {},
          "summary": "巡检中…"}
    _write_auto_status(st)
    try:
        src_steps = [
            ("hupu", "scripts/hupu_hot_refresh.py",
             ["--boards", "bxj,yingshi,all-nba", "--threads", "1", "--sleep", "0.4"]),
            ("tieba", "tieba_collect.py",
             ["--hot-topics", "1", "--threads-per", "1", "--max-replies", "8", "--sleep", "0.5"]),
            ("weibo", "weibo_collect.py",
             ["--hot", "5", "--pages", "1", "--comments", "2", "--max-comment-posts", "3"]),
        ]
        for key, script, args in src_steps:
            step = _run_py_step(script, args)
            st["sources"][key] = {"ok": step["ok"], "seconds": step["seconds"],
                                  "detail": _src_detail(step)}
            _write_auto_status(st)
        pipe_ok = True
        for script, args in _pipeline_steps():
            step = _run_py_step(script, args)
            st["pipeline"].setdefault("steps", []).append(
                {"name": script, "ok": step["ok"], "seconds": step["seconds"]})
            if not step["ok"]:
                pipe_ok = False
                break
        st["pipeline"]["ok"] = pipe_ok
        st["running"] = False
        st["last_finish"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ok_plats = [k for k, v in st["sources"].items() if v.get("ok")]
        st["summary"] = (f"巡检完成：{len(ok_plats)}/{len(st['sources'])} 个平台采集成功"
                         f"{'，流水已更新' if pipe_ok else '，流水有失败'}")
        nxt = datetime.fromtimestamp(time.time() + _AUTO_STATE["interval_min"] * 60)
        st["next_at"] = nxt.strftime("%H:%M")
        _write_auto_status(st)
        return {"ok": True, "cycle": cycle, "summary": st["summary"]}
    except Exception as e:
        st["running"] = False
        st["last_finish"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        st["summary"] = f"巡检异常：{type(e).__name__}: {e}"
        _write_auto_status(st)
        return {"ok": False, "error": st["summary"]}
    finally:
        _AUTO_STATE["running"] = False
        _AUTO_LOCK.release()


def _auto_loop():
    time.sleep(max(2, _AUTO_STATE["first_delay"]))
    while True:
        try:
            if not _AUTO_STATE["running"]:
                _auto_cycle()
        except Exception as e:
            print("[auto] 巡检异常:", type(e).__name__, e)
        time.sleep(max(60, _AUTO_STATE["interval_min"] * 60))


@app.get("/api/auto/status")
def auto_status():
    return JSONResponse(_load_auto_status())


@app.post("/api/auto/run")
def auto_run():
    if _AUTO_STATE["running"]:
        return JSONResponse({"error": "自动巡检正在运行，请稍候"}, status_code=409)
    threading.Thread(target=_auto_cycle, kwargs={"manual": True}, daemon=True).start()
    return JSONResponse({"started": True, "note": "后台巡检已启动：虎扑热帖 + 贴吧热榜 + 微博热搜（若登录有效）+ 全链路重算"})


def _today_stats():
    def cnt(p):
        try:
            return len(json.load(open(p, encoding="utf-8")))
        except Exception:
            return 0
    st = _load_auto_status()
    h, w, t = cnt(".workbuddy/m01/hupu_raw.json"), cnt(".workbuddy/m01/weibo_raw.json"), cnt(".workbuddy/m01/tieba_raw.json")
    topics = cnt(".workbuddy/m05/topics.json") and (len((json.load(open(".workbuddy/m05/topics.json", encoding="utf-8")).get("topics") or [])))
    return {
        "hupu": h, "weibo": w, "tieba": t, "total": h + w + t,
        "topics": topics or 0,
        "alerts": len((json.load(open(".workbuddy/m05/topics.json", encoding="utf-8")).get("alerts") or [])),
        "updated_at": st.get("last_finish") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "auto_cycle": st.get("cycle", 0),
        "auto_summary": st.get("summary", ""),
    }


@app.get("/api/image/assets")
def image_assets():
    path = ".workbuddy/m04/media_assets.json"
    if not os.path.exists(path):
        return JSONResponse({"total": 0, "status": {}, "recent": []})
    data = json.load(open(path, encoding="utf-8"))
    from collections import Counter
    c = Counter(v.get("status") for v in data.values())
    recent = []
    for k, v in list(data.items())[-12:]:
        p = (v.get("result") or {}).get("parsed") or {}
        recent.append({"asset_id": k, "file": os.path.basename(v.get("path", "")),
                       "status": v.get("status"), "desc": (p.get("desc") or "")[:120],
                       "error": v.get("error", "")[:120], "updated_at": v.get("updated_at", "")})
    return JSONResponse({"total": len(data), "status": dict(c), "recent": recent})


@app.post("/api/image")
def analyze_image(payload: dict = Body(...)):
    """图片理解：base64 传入，返回文字/描述/有害线索。"""
    raw = payload.get("image") or ""
    if not raw:
        return JSONResponse({"error": "缺少 image（base64）"}, status_code=400)
    if "," in raw[:64]:
        raw = raw.split(",", 1)[1]
    import base64 as _b64
    import tempfile
    from image_understand import analyze
    try:
        data = _b64.b64decode(raw)
    except Exception:
        return JSONResponse({"error": "base64 解码失败"}, status_code=400)
    fd, path = tempfile.mkstemp(suffix=".png")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    try:
        res = analyze(path, retries=1, wait=0)
    finally:
        os.unlink(path)
    if not res.get("ok"):
        return JSONResponse({"error": res.get("error", "视觉模型不可用")}, status_code=503)
    if payload.get("save"):
        import hashlib
        from datetime import datetime as _d
        store_path = ".workbuddy/m04/media_assets.json"
        try:
            data_assets = json.load(open(store_path, encoding="utf-8"))
        except Exception:
            data_assets = {}
        name = payload.get("name") or ("upload_" + hashlib.sha1(raw.encode()).hexdigest()[:8] + ".png")
        aid = hashlib.sha1((name + ":" + hashlib.sha1(raw.encode()).hexdigest()).encode()).hexdigest()[:16]
        p = res.get("parsed") or {}
        data_assets[aid] = {
            "asset_id": aid, "path": name, "status": "done", "added_at": _d.now().strftime("%Y-%m-%d %H:%M:%S"),
            "attempts": 1, "error": "",
            "result": {"parsed": p, "seconds": res.get("seconds")},
        }
        os.makedirs(os.path.dirname(store_path), exist_ok=True)
        json.dump(data_assets, open(store_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        res["saved"] = aid
        try:
            from image_queue import sync_supabase
            res["supabase"] = sync_supabase(data_assets)
        except Exception as e:
            res["supabase"] = {"status": "error", "synced": 0, "detail": str(e)}
    return JSONResponse(res)


@app.post("/api/image/sync")
def image_sync():
    """把本地媒体资产（media_assets.json）同步到 Supabase media_assets 表。"""
    from image_queue import sync_supabase
    return JSONResponse(sync_supabase())


@app.get("/api/event_wade")
def get_event_wade():
    path = ".workbuddy/m07/event_card.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "event_card.json 未生成"}, status_code=404)
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/language")
def get_language():
    path = ".workbuddy/m09/language.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "先跑 python language_style.py"}, status_code=404)
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/clusters")
def get_clusters():
    path = ".workbuddy/m01/cluster_explain.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "先跑 python cluster_explain.py"}, status_code=404)
    return JSONResponse(json.load(open(path, encoding="utf-8")))


def _report_files():
    d = "报告"
    out = []
    if os.path.isdir(d):
        for fn in os.listdir(d):
            if not fn.lower().endswith(".docx") or fn.startswith("~$"):
                continue
            fp = os.path.join(d, fn)
            st = os.stat(fp)
            out.append({
                "name": fn,
                "size_kb": round(st.st_size / 1024, 1),
                "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
                "url": "/reports/" + requests.utils.quote(fn),
            })
    out.sort(key=lambda x: x["mtime"], reverse=True)
    return out


@app.get("/api/reports")
def list_reports():
    return JSONResponse({"reports": _report_files()})


@app.post("/api/report/generate")
def generate_report():
    """现场重跑 make_report.py 生成最新 docx；只读本地数据，不调用外部模型。"""
    try:
        r = subprocess.run(
            [sys.executable, "scripts/make_report.py"],
            cwd=os.path.dirname(os.path.abspath(__file__)) or ".",
            capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=90,
        )
    except Exception as e:
        return JSONResponse({"error": f"生成失败 {type(e).__name__}"}, status_code=500)
    if r.returncode != 0:
        return JSONResponse({"error": (r.stderr or r.stdout or "生成失败")[-300:]}, status_code=500)
    return JSONResponse({"ok": True, "reports": _report_files(), "log": (r.stdout or "")[-200:]})


_WEB_FILES = {
    "risk": "大创网页/data/risk.json", "graph": "大创网页/data/graph.json",
    "funnel": "大创网页/data/funnel.json",
    "alerts": ".workbuddy/m01/alerts.json", "queue": ".workbuddy/m01/queue.json",
    "profiles": ".workbuddy/m01/profiles.json", "topics": ".workbuddy/m05/topics.json",
    "trend": ".workbuddy/m05/trend.json", "clusters": ".workbuddy/m01/cluster_explain.json",
    "events": ".workbuddy/m07/events_summary.json", "groups": ".workbuddy/m01/groups.json",
    "language": ".workbuddy/m09/language.json", "metrics": ".workbuddy/m08/metrics_v1.json",
    "forecast": ".workbuddy/m05/forecast.json",
    "account_candidates": ".workbuddy/m07/account_candidates.json",
    "political": ".workbuddy/m08/political.json", "location": ".workbuddy/m09/loc_evidence.json",
}


@app.get("/api/webdata")
def webdata():
    """前端实时数据：各页面在线优先读它，离线回退到 data/bundle.js。"""
    out = {}
    for k, path in _WEB_FILES.items():
        try:
            out[k] = json.load(open(path, encoding="utf-8"))
        except Exception:
            out[k] = None
    try:
        g = json.load(open(".workbuddy/m01/graph_hupu.json", encoding="utf-8"))
        out["graphStats"] = {
            "nodes": g.get("nodes"), "edges": g.get("edges"),
            "communities": g.get("community_count"),
            "profiles": len(out.get("profiles") or []),
        }
    except Exception:
        out["graphStats"] = None
    out["reports"] = _report_files()
    try:
        out["problem_accounts"] = json.load(open(PROBLEM_PATH, encoding="utf-8"))
    except Exception:
        out["problem_accounts"] = {"summary": {}, "accounts": []}
    out["reviews"] = _load_reviews()
    out["auto_status"] = _load_auto_status()
    out["today"] = _today_stats()
    return JSONResponse(out)


ALIAS_PATH = ".workbuddy/m05/topic_aliases.json"


@app.get("/api/topic/aliases")
def get_topic_aliases():
    try:
        d = json.load(open(ALIAS_PATH, encoding="utf-8"))
    except Exception:
        d = {"groups": []}
    return JSONResponse(d)


@app.post("/api/topic/aliases")
def save_topic_aliases(payload: dict = Body(...)):
    """新增/更新别名组并重算话题（topic_engine + forecast）。"""
    canonical = (payload.get("canonical") or "").strip()
    kws = [str(k).strip() for k in (payload.get("keywords") or []) if str(k).strip()]
    groups = payload.get("groups")
    if canonical and kws:
        try:
            d = json.load(open(ALIAS_PATH, encoding="utf-8"))
        except Exception:
            d = {"groups": []}
        gs = [g for g in d.get("groups", []) if g.get("canonical") != canonical]
        gs.append({"canonical": canonical, "keywords": kws})
        groups = gs
    if groups is None:
        return JSONResponse({"error": "需要 canonical + keywords 或 groups"}, status_code=400)
    os.makedirs(os.path.dirname(ALIAS_PATH), exist_ok=True)
    json.dump({"groups": groups}, open(ALIAS_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    logs = []
    for script in ("topic_engine.py", "forecast.py"):
        r = subprocess.run([sys.executable, script], cwd=os.path.dirname(os.path.abspath(__file__)) or ".",
                           capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=60)
        logs.append((r.stdout or r.stderr or "")[-120:])
    return JSONResponse({"ok": True, "groups": groups, "log": " | ".join(logs)})


@app.post("/api/political/review")
def political_review_run(payload: dict = Body(default={})):
    """涉政自动复核队列：取 N 条未复核涉政内容，走两阶段判定后刷新渠道数据。"""
    limit = max(1, min(int(payload.get("limit") or 3), 10))
    try:
        r = subprocess.run([sys.executable, "political_review.py", "--limit", str(limit)],
                           cwd=os.path.dirname(os.path.abspath(__file__)) or ".",
                           capture_output=True, text=True, encoding="utf-8", errors="ignore", timeout=180)
        out = (r.stdout or r.stderr or "")[-300:]
        import political_channel
        political_channel.build()
        return JSONResponse({"ok": r.returncode == 0, "log": out})
    except subprocess.TimeoutExpired:
        return JSONResponse({"error": "复核超时（模型限流），稍后再试"}, status_code=504)
    except Exception as e:
        return JSONResponse({"error": f"{type(e).__name__}: {e}"}, status_code=500)


@app.get("/api/location")
def get_location():
    path = ".workbuddy/m09/loc_evidence.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "先跑 python location_evidence.py"}, status_code=404)
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/province_prob")
def get_province_prob():
    path = ".workbuddy/m09/province_prob.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "先跑 python province_infer.py"}, status_code=404)
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/political")
def get_political():
    path = ".workbuddy/m08/political.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "先跑 python political_channel.py"}, status_code=404)
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/health")
def health():
    """演示前一页看清：数据量、快照、冻结指标版本。"""
    def cnt(path):
        try:
            return len(json.load(open(path, encoding="utf-8")))
        except Exception:
            return 0
    return JSONResponse({
        "hupu_items": cnt(".workbuddy/m01/hupu_raw.json"),
        "weibo_items": cnt(".workbuddy/m01/weibo_raw.json"),
        "tieba_items": cnt(".workbuddy/m01/tieba_raw.json"),
        "risk_rows": cnt("大创网页/data/risk.json"),
        "metrics_version": "v1",
        "snapshot": _SNAP,
        "data_files": {
            "recall": os.path.exists(".workbuddy/m01/hupu_recall.json"),
            "labels": os.path.exists(".workbuddy/m01/hupu_labels_all.csv"),
            "cross": os.path.exists(".workbuddy/m07/cross.json"),
        },
    })


@app.get("/api/account-candidates")
def account_candidates():
    path = ".workbuddy/m07/account_candidates.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "先跑 python account_match.py"}, status_code=404)
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/forecast")
def get_forecast():
    path = ".workbuddy/m05/forecast.json"
    if not os.path.exists(path):
        return JSONResponse({"ready": False, "note": "先跑 python forecast.py"})
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/trend")
def get_trend():
    path = ".workbuddy/m05/trend.json"
    if not os.path.exists(path):
        return JSONResponse({"ready": False, "note": "先跑 python trend_live.py"})
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/snapshot/status")
def snapshot_status():
    path = ".workbuddy/m05/snapshots.jsonl"
    tail = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            tail = [json.loads(l) for l in f if l.strip()][-5:]
    return JSONResponse({"scheduler": _SNAP, "snapshots": tail})


@app.post("/api/snapshot/run")
def snapshot_run_now():
    from snapshot_job import run_once
    s = run_once()
    if not s:
        return JSONResponse({"error": "本次未采到内容"}, status_code=502)
    _SNAP["last"] = s
    return JSONResponse({"ok": True, "snapshot": s})


@app.get("/api/metrics")
def get_metrics():
    path = ".workbuddy/m08/metrics_v1.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "metrics_v1.json 未生成，先跑 python eval_freeze.py"}, status_code=404)
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/cross")
def get_cross():
    path = ".workbuddy/m07/cross.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "cross.json 未生成，先跑 python cross_platform.py"}, status_code=404)
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/groups")
def get_groups():
    path = ".workbuddy/m01/groups.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "groups.json 未生成，先跑 python groups.py"}, status_code=404)
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/style")
def get_style():
    path = ".workbuddy/m06/style.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "style.json 未生成，先跑 python style_fingerprint.py"}, status_code=404)
    return JSONResponse(json.load(open(path, encoding="utf-8")))


@app.get("/api/topics")
def get_topics():
    """话题热度榜、专业指数与升温预警（由 topic_engine.py 生成）。"""
    path = ".workbuddy/m05/topics.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "topics.json 未生成，先跑 python topic_engine.py"}, status_code=404)
    with open(path, encoding="utf-8") as f:
        return JSONResponse(json.load(f))


@app.get("/api/funnel")
async def get_funnel():
    path = "大创网页/data/funnel.json"
    if not os.path.exists(path):
        return JSONResponse({"error": "funnel.json 未生成"}, status_code=404)
    with open(path, encoding="utf-8") as f:
        return JSONResponse(json.load(f))

@app.get("/api/stats")
async def get_stats():
    """获取仪表盘统计数据"""
    try:
        records = ge.fetch_all_data()
        total = len(records)
        high_risk = sum(1 for r in records if r.get('prediction') == '网暴')
        avg_conf = sum(r.get('confidence', 0) for r in records) / max(total, 1)
        
        # 简单的平台分布
        platforms = {}
        for r in records:
            p = r.get('platform', 'unknown')
            platforms[p] = platforms.get(p, 0) + 1
            
        return {
            "total_comments": total,
            "high_risk_count": high_risk,
            "avg_confidence": round(avg_conf, 2),
            "platforms": platforms
        }
    except Exception as e:
        return {"error": str(e)}

@app.get("/api/risk-data")
async def get_risk_data():
    """获取风险评估列表（用于表格展示）"""
    try:
        records = ge.fetch_all_data()
        # 转换格式以匹配前端需求
        data = []
        for r in records:
            data.append({
                "text": r.get('text', ''),
                "source": r.get('platform', 'unknown'),
                "ts": datetime.fromtimestamp(r.get('created_at', 0)).strftime('%Y-%m-%d %H:%M:%S'),
                "score": r.get('risk_score', 0), # 使用我们算出的 CRI
                "level": "高" if r.get('prediction') == '网暴' else "低",
                "prediction": r.get('prediction'),
                "spread": r.get('spread_score', 0)
            })
        # 按时间倒序
        data.sort(key=lambda x: x['ts'], reverse=True)
        return data[:500] # 限制返回数量
    except Exception as e:
        return {"error": str(e)}

@app.post("/api/start-crawl")
async def start_crawl(platform: str = "reddit"):
    """触发一次爬虫任务"""
    # 使用 subprocess 调用 ingestion_demo.py（阻塞执行，返回完整日志和落库结果）
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PLATFORM"] = platform
    if platform == "reddit":
        env["REDDIT_PUBLIC"] = "1"
        env["SUBREDDIT"] = "China_irl" # 默认
        
    try:
        proc = subprocess.run(
            [sys.executable, "ingestion_demo.py"],
            env=env,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='ignore',
            timeout=240
        )
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""

        ingestion_summary = {}
        output_file = os.path.join(os.getcwd(), "ingestion_output.json")
        if os.path.exists(output_file):
            try:
                with open(output_file, "r", encoding="utf-8") as f:
                    parsed = json.load(f)
                ingestion_summary = {
                    "written_to_supabase": bool(parsed.get("written_to_supabase")),
                    "written_count": int(parsed.get("count", 0) or 0),
                    "status_code": parsed.get("status"),
                    "key_type": parsed.get("key_type"),
                }
            except Exception:
                ingestion_summary = {}
        
        return {
            "status": "success" if proc.returncode == 0 else "error",
            "return_code": proc.returncode,
            "log": stdout,
            "error_log": stderr,
            "ingestion": ingestion_summary
        }
    except subprocess.TimeoutExpired:
        return {"status": "error", "message": "crawl_timeout_after_240s"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

from scrapling import StealthyFetcher
import time
import uuid

@app.post("/api/scrape-url")
async def scrape_url(payload: dict = Body(...)):
    """使用 Scrapling 抓取指定 URL，并存入数据库"""
    url = payload.get("url")
    if not url:
        return {"error": "Missing URL"}
    
    try:
        # 使用 Scrapling 抓取
        # Scrapling/Playwright 同步 API 需放在线程中执行，避免在 asyncio loop 中阻塞或报错
        resp = await asyncio.to_thread(
            StealthyFetcher.fetch,
            url,
            headless=True,
            network_idle=True
        )
        if resp.status in [403, 404, 500]:
            return {"error": f"Failed to fetch, status code: {resp.status}"}
        
        # 尝试提取文本 (简单启发式)
        # 优先提取常见社交平台的正文容器
        elements = resp.css('.weibo-text, .detail_wbtext_4CRf9, .wbpro-list-content, .j_d_post_content, .Post-body, article, .content, .text, p, h1, h2, h3, div.detail_wbtext_4CRf9')
        
        # 如果常规选择器没有获取到内容，使用一个更宽泛的备用选择器（针对某些特殊或未登录页面）
        if not elements:
             elements = resp.css('div[class*="text"], div[class*="content"], div[class*="info"], .wbpro-list-content')
             
        results = []
        seen = set()
        
        import re
        def is_valid_content(text):
            if len(text) < 5: return False
            # 过滤常见的UI无用文本
            garbage = ["modal window", "对话窗口", "dialog window", "点赞", "转发", "评论", "收藏", "播放", "全屏", "加载中", "登录", "注册", "请输入", "密码", "下载APP", "客户端", "验证码", "找回密码", "没有帐号", "推荐", "同城", "热搜", "扫描二维码"]
            for g in garbage:
                if g in text: return False
            # 必须包含至少一个中文字符（针对中文社区的启发式过滤）
            if not re.search(r'[\u4e00-\u9fa5]', text): return False
            return True
            
        for el in elements:
            text = el.text.strip()
            if is_valid_content(text) and text not in seen:
                seen.add(text)
                
                # 简单判断平台
                platform = "generic"
                if "weibo.com" in url or "weibo.cn" in url: platform = "weibo"
                elif "tieba.baidu.com" in url: platform = "tieba"
                elif "reddit.com" in url: platform = "reddit"
                
                results.append({
                    "id": f"scrape_{uuid.uuid4().hex[:8]}",
                    "platform": platform,
                    "text": text,
                    "created_at": int(time.time()),
                    "prediction": "待评估",
                    "confidence": 0.0,
                    "risk_score": 0.0,
                    "spread_score": 0.0
                })
                
                if len(results) >= 50:  # 限制最多抓取 50 条
                    break
        
        if not results:
            return {"error": "No valid content found on the page (filtered out UI text)."}
            
        # 写入数据库
        db_result = {
            "attempted": len(results),
            "inserted": 0,
            "status": "skipped",
            "detail": "No Supabase config found"
        }
        url_sb, key = ge.get_supabase_config()
        if url_sb and key:
            headers = {
                "apikey": key,
                "Content-Type": "application/json",
                "Prefer": "return=representation"
            }
            # 转换成 Supabase model_outputs 表的格式
            sb_payload = []
            for r in results:
                sb_payload.append({
                    "post_id": r["id"],
                    "platform": r["platform"],
                    "text": r["text"],
                    "prediction": r["prediction"],
                    "confidence": r["confidence"],
                    "created_at": r["created_at"]
                })
            
            try:
                resp_sb = None
                for _ in range(2):
                    resp_sb = requests.post(
                        f"{url_sb}/rest/v1/model_outputs",
                        headers=headers,
                        json=sb_payload,
                        timeout=60
                    )
                    if resp_sb.status_code in [200, 201, 204]:
                        break
                if resp_sb.status_code not in [200, 201, 204]:
                    db_result["status"] = "error"
                    db_result["detail"] = f"{resp_sb.status_code}: {resp_sb.text}"
                    print(f"Failed to write to Supabase: {resp_sb.text}")
                else:
                    inserted = 0
                    try:
                        if resp_sb.status_code in [200, 201]:
                            body = resp_sb.json()
                            if isinstance(body, list):
                                inserted = len(body)
                    except Exception:
                        inserted = len(sb_payload)
                    db_result["inserted"] = inserted if inserted > 0 else len(sb_payload)
                    db_result["status"] = "ok"
                    db_result["detail"] = "written_to_model_outputs"
            except Exception as e:
                db_result["status"] = "error"
                db_result["detail"] = str(e)
                print(f"Supabase request error: {e}")
        else:
            print("No Supabase config found, skipping DB write.")
            
        return {"status": "success", "data": results, "db_write": db_result}
        
    except Exception as e:
        return {"error": str(e)}

@app.post("/api/assess-risk")
async def assess_risk():
    """对最近抓取的“待评估”数据进行风险评估"""
    try:
        import bert_cyberbully_train as m
        
        # 1. Fetch unassessed data
        url_sb, key = ge.get_supabase_config()
        if not url_sb or not key:
            return {"error": "Supabase config missing"}
            
        headers = {
            "apikey": key,
            "Content-Type": "application/json"
        }
        
        # 查找待评估的数据
        resp = requests.get(f"{url_sb}/rest/v1/model_outputs?prediction=eq.待评估&select=*", headers=headers)
        if resp.status_code != 200:
            return {"error": "Failed to fetch unassessed data"}
            
        records = resp.json()
        if not records:
            return {"status": "success", "message": "No data needs assessment", "assessed_count": 0}
            
        # 2. Evaluate
        import torch
        from transformers import BertTokenizer
        from bert_cyberbully_train import FusionModel, load_lexicons, compute_keyword_features
        import siamese_vector_engine as sve
        import numpy as np
        
        tokenizer = BertTokenizer.from_pretrained("./best_bert_cyberbully_tokenizer")
        categories, lexicon_sets = load_lexicons("Vocabulary")
        feat_dim = 3 + len(categories)
        model = FusionModel("bert-base-chinese", feat_dim, num_labels=2)
        sd_path = os.path.join("./best_bert_cyberbully_model", "pytorch_model.bin")
        if os.path.exists(sd_path):
            state_dict = torch.load(sd_path, map_location="cpu")
            model.load_state_dict(state_dict)
        model.eval()

        updates = []
        for r in records:
            text = r['text']
            encoding = tokenizer(
                text, truncation=True, padding="max_length", max_length=128, return_tensors="pt"
            )
            keyword_feats = compute_keyword_features(text, lexicon_sets).unsqueeze(0)
            
            with torch.no_grad():
                outputs = model(input_ids=encoding["input_ids"], attention_mask=encoding["attention_mask"], keyword_feats=keyword_feats, return_style_vector=True)
                logits = outputs.logits
                pred_probs = torch.softmax(logits, dim=1)
                pred_label = torch.argmax(logits, dim=1).item()
                if hasattr(outputs, 'hidden_states') and outputs.hidden_states is not None:
                    bert_hidden_states = outputs.hidden_states.cpu().numpy()
                else:
                    bert_hidden_states = np.zeros((1, feat_dim))
            
            prediction = "网暴" if pred_label == 1 else "非网暴"
            confidence = pred_probs[0][pred_label].item()
            style_vector = sve.extract_multimodal_user_vector(bert_hidden_states[0], r)
            
            updates.append({
                "id": r.get("id"),
                "prediction": prediction,
                "confidence": float(confidence),
                "style_vector": style_vector
            })
            
        # 分批更新（按主键 upsert）
        for i in range(0, len(updates), 50):
            batch = updates[i:i+50]
            upsert_resp = requests.post(
                f"{url_sb}/rest/v1/model_outputs",
                headers={**headers, "Prefer": "resolution=merge-duplicates"},
                json=batch,
                params={"on_conflict": "id"},
                timeout=20
            )
            if upsert_resp.status_code not in [200, 201, 204]:
                print(f"Update Warn: {upsert_resp.status_code} - {upsert_resp.text}")
                
        # 4. 同步触发 graph_engine，保证风险评估后 risk_score/spread_score 已回填
        graph_rc = 0
        graph_msg = ""
        try:
            run_env = os.environ.copy()
            run_env["PYTHONIOENCODING"] = "utf-8"
            graph_proc = subprocess.run(
                [sys.executable, "graph_engine.py"],
                env=run_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=180
            )
            graph_rc = graph_proc.returncode
            graph_msg = (graph_proc.stdout or "")[-1500:]
        except Exception as ge_err:
            graph_rc = 1
            graph_msg = str(ge_err)

        # 5. 与相似度联通：对本轮高风险样本抽样执行相似检索
        similarity_link = []
        try:
            high_risk_texts = []
            for idx, item in enumerate(updates):
                if idx >= len(records):
                    break
                if item["prediction"] == "网暴":
                    t = records[idx].get("text", "")
                    if t:
                        high_risk_texts.append(t)
                if len(high_risk_texts) >= 3:
                    break

            if high_risk_texts:
                svc = SimilarityService.get_instance()
                for t in high_risk_texts:
                    linked = svc.search_similar(t, limit=3)
                    cleaned = [x for x in linked if x.get("text") and x.get("text") != t]
                    similarity_link.append({
                        "text": t,
                        "matches": cleaned[:3]
                    })
        except Exception as sim_err:
            similarity_link = [{"error": str(sim_err)}]
        
        return {
            "status": "success",
            "assessed_count": len(updates),
            "graph_sync": {"return_code": graph_rc, "log_tail": graph_msg},
            "similarity_link": similarity_link
        }
        
    except Exception as e:
        return {"error": str(e)}

@app.post("/api/run-analysis")
async def run_analysis():
    """触发 GNN 和 图分析"""
    try:
        url_sb, key_sb = ge.get_supabase_config()
        if not url_sb or not key_sb:
            return {"status": "error", "message": "missing_supabase_config"}

        run_env = os.environ.copy()
        run_env["PYTHONIOENCODING"] = "utf-8"
        # 重新运行 graph_engine 和 gnn_engine
        # 这里直接调用 subprocess 以确保环境隔离和重新加载
        
        # 1. 运行 graph_engine (计算 CRI, PR)
        p1 = subprocess.run(
            [sys.executable, "graph_engine.py"],
            env=run_env,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='ignore',
            timeout=240
        )
        
        # 2. 运行 gnn_engine (计算关联簇)
        p2 = subprocess.run(
            [sys.executable, "gnn_engine.py"],
            env=run_env,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='ignore',
            timeout=300
        )
        
        assoc_summary = None
        if p2.stdout:
            for line in reversed((p2.stdout or "").splitlines()):
                if line.startswith("GNN_SUMMARY_JSON:"):
                    try:
                        assoc_summary = json.loads(line.split("GNN_SUMMARY_JSON:", 1)[1].strip())
                    except Exception:
                        assoc_summary = None
                    break

        return {
            "graph_output": p1.stdout,
            "gnn_output": p2.stdout,
            "graph_return_code": p1.returncode,
            "gnn_return_code": p2.returncode,
            "association_summary": assoc_summary,
            "status": "completed" if (p1.returncode == 0 and p2.returncode == 0) else "error"
        }
    except subprocess.TimeoutExpired:
        return {"status": "error", "message": "analysis_timeout"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/associations")
async def get_associations():
    """获取跨平台关联簇"""

    # Supabase 缺失时，返回空簇（不再使用随机 mock，保证展示与数据库一致）
    def empty_clusters():
        return {}

    url, key = ge.get_supabase_config()
    if not url or not key:
        return empty_clusters()
    
    # 直接查 user_associations 表
    import requests
    import re
    headers = {"apikey": key}
    try:
        resp = requests.get(
            f"{url}/rest/v1/user_associations?select=*&order=cluster_id.asc&limit=5000",
            headers=headers,
            timeout=12
        )
        if resp.status_code == 200:
            data = resp.json()
            if len(data) == 0:
                return empty_clusters()
            
            # Fetch model_outputs 中已判定“网暴”的文本，用于给关联簇补充详细内容
            try:
                mo_data = []
                platform_samples = {}
                assoc_author_ids = set()
                assoc_numeric_ids = set()
                for a in data:
                    aid = (a.get("author_id") or "").strip()
                    if not aid:
                        continue
                    assoc_author_ids.add(aid)
                    m = re.match(r"^anon_(\d+)$", aid)
                    if m:
                        assoc_numeric_ids.add(m.group(1))

                # 仅按关联簇中的 author_id 定向查询，避免全表扫描超时
                author_list = list(assoc_author_ids)
                for i in range(0, len(author_list), 120):
                    batch = author_list[i:i+120]
                    if not batch:
                        continue
                    in_clause = ",".join([f'"{x}"' for x in batch])
                    mo_resp = requests.get(
                        f"{url}/rest/v1/model_outputs?select=id,author_id,platform,text,prediction,risk_score,created_at&prediction=eq.%E7%BD%91%E6%9A%B4&author_id=in.({in_clause})&order=created_at.desc&limit=2000",
                        headers=headers,
                        timeout=12
                    )
                    if mo_resp.status_code == 200:
                        mo_data.extend(mo_resp.json())

                # 兼容历史数据：author_id 为空时，按 anon_<id> 规则回补
                numeric_list = list(assoc_numeric_ids)
                for i in range(0, len(numeric_list), 200):
                    batch = numeric_list[i:i+200]
                    if not batch:
                        continue
                    in_clause = ",".join(batch)
                    mo_resp = requests.get(
                        f"{url}/rest/v1/model_outputs?select=id,author_id,platform,text,prediction,risk_score,created_at&prediction=eq.%E7%BD%91%E6%9A%B4&id=in.({in_clause})&order=created_at.desc&limit=2000",
                        headers=headers,
                        timeout=12
                    )
                    if mo_resp.status_code == 200:
                        mo_data.extend(mo_resp.json())

                # 平台级兜底样本：当某账号暂无可匹配文本时，用同平台涉网暴文本补充展示
                sample_resp = requests.get(
                    f"{url}/rest/v1/model_outputs?select=platform,text,risk_score,created_at&prediction=eq.%E7%BD%91%E6%9A%B4&order=created_at.desc&limit=1500",
                    headers=headers,
                    timeout=12
                )
                if sample_resp.status_code == 200:
                    for item in sample_resp.json():
                        p = (item.get("platform") or "unknown").strip() or "unknown"
                        if p not in platform_samples:
                            platform_samples[p] = []
                        platform_samples[p].append(item)

                mo_dict = {}
                for item in mo_data:
                    aid = (item.get('author_id') or '').strip()
                    if not aid:
                        rid = item.get("id")
                        aid = f"anon_{rid}" if rid is not None else ""
                    platform = (item.get('platform') or 'unknown').strip() or 'unknown'
                    if not aid:
                        continue
                    k = (aid, platform)
                    if k not in mo_dict:
                        mo_dict[k] = []
                    mo_dict[k].append(item)
            except:
                mo_dict = {}

            def parse_account_and_text(raw_text: str, fallback_id: str):
                txt = (raw_text or "").strip()
                if not txt:
                    return fallback_id, ""
                m = re.match(r'^【(.*?)】(.*)$', txt)
                if m:
                    account = (m.group(1) or "").strip() or fallback_id
                    pure = (m.group(2) or "").strip()
                    return account, pure
                return fallback_id, txt

            # 整理成簇结构
            clusters = {}
            for item in data:
                cid = item.get('cluster_id')
                if not cid: continue
                if cid not in clusters: clusters[cid] = []
                
                author_id = item.get('author_id', '')
                platform = (item.get('platform') or 'unknown').strip() or 'unknown'
                posts = mo_dict.get((author_id, platform), [])

                texts = []
                account_name = author_id
                latest_risk = None
                for p in posts:
                    a, pure_text = parse_account_and_text(p.get("text", ""), author_id)
                    if a and account_name == author_id:
                        account_name = a
                    if pure_text:
                        texts.append(pure_text)
                    if latest_risk is None:
                        latest_risk = p.get("risk_score")
                    if len(texts) >= 3:
                        break

                # 去重后保留最多 3 条涉网暴文本
                uniq_texts = []
                seen = set()
                for t in texts:
                    if t not in seen:
                        seen.add(t)
                        uniq_texts.append(t)

                item['account_name'] = account_name or author_id
                text_source = "author"
                final_texts = uniq_texts[:3]
                if not final_texts:
                    p_samples = platform_samples.get(platform, [])
                    fallback_texts = []
                    for s in p_samples:
                        _, pure = parse_account_and_text(s.get("text", ""), author_id)
                        if pure:
                            fallback_texts.append(pure)
                        if len(fallback_texts) >= 2:
                            break
                    final_texts = fallback_texts
                    if final_texts:
                        text_source = "platform_fallback"
                        if latest_risk is None and p_samples:
                            latest_risk = p_samples[0].get("risk_score")

                item['cyberbully_texts'] = final_texts
                item['text_count'] = len(posts)
                item['latest_risk_score'] = latest_risk
                item['text_source'] = text_source
                clusters[cid].append(item)
            # 过滤：仅展示真正“跨平台”的簇
            final_clusters = {}
            for cid, members in clusters.items():
                platforms = {m.get("platform", "unknown") for m in members}
                if len(members) > 1 and len(platforms) > 1:
                    final_clusters[cid] = members
            return final_clusters
        return empty_clusters()
    except Exception:
        return empty_clusters()

@app.post("/api/similarity/compare")
async def compare_texts(payload: dict = Body(...)):
    """Compare similarity between two texts"""
    text_a = payload.get("text_a")
    text_b = payload.get("text_b")
    if not text_a or not text_b:
        return {"error": "Missing text_a or text_b"}
    
    try:
        service = SimilarityService.get_instance()
        score = service.compute_similarity(text_a, text_b)
        return {"similarity": score}
    except Exception as e:
        return {"error": str(e)}

@app.post("/api/similarity/search")
async def search_similar(payload: dict = Body(...)):
    """Search for similar texts in the database"""
    text = payload.get("text")
    limit = payload.get("limit", 5)
    if not text:
        return {"error": "Missing text"}
    
    try:
        service = SimilarityService.get_instance()
        results = service.search_similar(text, limit)
        return results
    except Exception as e:
        return {"error": str(e)}

import re

@app.get("/api/hot-events")
async def get_hot_events():
    """获取微博实时热搜，并模拟计算网暴风险指数"""
    url = "https://s.weibo.com/top/summary"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
        "Cookie": os.environ.get("WEIBO_COOKIE", "")
    }
    try:
        resp = requests.get(url, headers=headers, timeout=5)
        if resp.status_code != 200:
            return {"error": "Failed to fetch Weibo"}
        
        content = resp.text
        # Updated Regex to be more flexible and handle optional heat score (pinned items often lack it)
        # Matches <td class="td-02">...<a href="...">Title</a>... (optional <span>Heat</span>)
        pattern = re.compile(r'<td class="td-02">\s*<a href="([^"]+)"[^>]*>(.*?)</a>\s*(?:<span>\s*(\d+)\s*</span>)?', re.DOTALL)
        matches = pattern.findall(content)
        
        data = []
        risky_keywords = ["打人", "造谣", "人肉", "骂", "死", "曝光", "回应", "道歉", "网暴", "侮辱", "谣言", "女拳", "男权", "对立", "抑郁"]
        
        for i, m in enumerate(matches):
            link, title, heat = m
            title = title.strip()
            if link.startswith("/"):
                link = "https://s.weibo.com" + link
            
            # Handle empty heat (pinned items)
            if not heat:
                # Assign a default high heat or 0 depending on preference. 
                # Pinned items are usually very hot but don't show numbers.
                # Let's give it a symbolic high number or just 0.
                heat_val = 0 
            else:
                heat_val = int(heat)
            
            # Simple keyword matching for risk simulation
            is_risky = any(k in title for k in risky_keywords)
            
            # Calculate a pseudo "Cyberbully Index" based on heat and keywords
            # If risky, higher index relative to heat
            base_idx = min(99, int(heat_val / 50000)) if heat_val > 0 else 50
            if is_risky:
                cb_index = min(99, base_idx + 20)
                risk_level = "High" if cb_index > 80 else "Medium"
            else:
                cb_index = max(10, base_idx - 20)
                risk_level = "Low" if cb_index < 40 else "Medium"
                
            data.append({
                "id": i + 1,
                "name": title,
                "url": link,
                "spread": heat_val, # Use raw heat for spread
                "violence": cb_index, # Calculated index
                "risk": risk_level,
                "keywords": [k for k in risky_keywords if k in title] or ["热点"],
                "trend": [] # No history for realtime yet
            })
            
        return data[:15]
    except Exception as e:
        print(f"Weibo fetch error: {e}")
        return []

# Removed duplicate PlainTextResponse import

@app.get("/api/trend-data")
async def get_trend_data(hours: int = 72):
    """获取科学计算的网暴趋势数据（支持动态阈值预警）"""
    try:
        # 1. 获取基础数据
        records = ge.fetch_all_data()
        
        # 确保数据已按风险指数排序（可选）
        # records.sort(key=lambda x: x.get('risk_score', 0) or 0, reverse=True)
        
        # risk_score 没算过就是 0，不编随机数（旧实现加 random.uniform，属伪造数据）
        for r in records:
            if r.get('risk_score') is None:
                r['risk_score'] = 0.0
            elif r.get('risk_score') <= 1.0:
                r['risk_score'] = round(r['risk_score'] * 100, 1)

            if r.get('spread_score') is None:
                r['spread_score'] = 0.0
        
        # 2. 按时间过滤
        now = datetime.now().timestamp()
        start_time = now - (hours * 3600)
        filtered_records = [r for r in records if r.get('created_at', 0) >= start_time]
        
        # 如果过去 72 小时没有数据，放宽时间限制或者返回所有数据
        if len(filtered_records) < 5:
            # 获取所有按时间排序的记录
            sorted_records = sorted(records, key=lambda x: x.get('created_at', 0))
            
            if len(sorted_records) > 0:
                # 如果没有最近数据，使用最后100条记录
                filtered_records = sorted_records[-100:]
            else:
                filtered_records = []
                
        if not filtered_records:
            return PlainTextResponse(content='{"chart_data":[],"trend_analysis":{"direction":"insufficient_data","slope":0,"is_significant":false,"thresholds":[],"anomalies":[]},"meta":{"total_points":0,"time_range_hours":72}}', media_type="application/json")
            
        # 3. 聚合数据 (按小时)
        engine = TrendEngine()
        
        # 如果数据量较少，可以调整间隔
        interval = 60 # 默认 1 小时
        if len(filtered_records) < 50:
            interval = 30 # 30 分钟
        if len(filtered_records) < 20:
            interval = 10 # 10 分钟
        if len(filtered_records) > 0 and len(filtered_records) < 10:
             # 如果数据极少，间隔设为1分钟，尽可能分桶
             interval = 1
            
        # Ensure interval is at least 1 minute
        interval = max(1, interval)
            
        aggregated = engine.aggregate_data(filtered_records, interval_minutes=interval)
        
        # 4. 计算趋势指标 (Mann-Kendall, Theil-Sen, 动态阈值)
        # 将聚合后的数据转换为 trend_engine 需要的格式
        import math
        trend_input = []
        for item in aggregated:
            try:
                val = float(item['value'])
                if math.isnan(val) or math.isinf(val):
                    val = 0.0
            except:
                val = 0.0
            trend_input.append({
                "timestamp": int(item['timestamp']),
                "value": val
            })
            
        # Completely isolate trend calculation from response serialization
        try:
            metrics = engine.calculate_trend_metrics(trend_input)
        except Exception as e:
            print(f"Trend calculation failed: {e}")
            metrics = {}

        # 5. 格式化返回给前端
        # 手动拼接 JSON 字符串，100% 避免任何序列化库的隐式类型转换问题
        chart_data_strs = []
        for item in aggregated:
            try: ts = int(item['timestamp'])
            except: ts = 0
            try:
                val = float(item['value'])
                if math.isnan(val) or math.isinf(val): val = 0.0
            except: val = 0.0
            try: count = int(item.get('count', 0))
            except: count = 0
            chart_data_strs.append(f'{{"timestamp":{ts},"value":{val},"count":{count}}}')
        chart_data_json = "[" + ",".join(chart_data_strs) + "]"
        
        slope_val = 0.0
        if 'slope' in metrics:
            try:
                s = metrics['slope']
                if hasattr(s, 'item'): s = s.item()
                s = float(s)
                if not (math.isnan(s) or math.isinf(s)): slope_val = s
            except: pass
            
        is_sig = False
        if 'is_significant' in metrics:
            try:
                sig = metrics['is_significant']
                if hasattr(sig, 'item'): sig = sig.item()
                is_sig = bool(sig)
            except: pass
            
        direction = "stable"
        if 'trend' in metrics:
            try:
                tr = metrics['trend']
                if hasattr(tr, 'item'): tr = tr.item()
                direction = str(tr)
            except: pass
            
        thresh_strs = []
        if 'thresholds' in metrics:
            for x in metrics['thresholds']:
                try:
                    if hasattr(x, 'item'): x = x.item()
                    fx = float(x)
                    if math.isnan(fx) or math.isinf(fx): fx = 0.0
                    thresh_strs.append(str(fx))
                except:
                    thresh_strs.append("0.0")
        thresh_json = "[" + ",".join(thresh_strs) + "]"
        
        anom_strs = []
        if 'anomalies' in metrics:
            for x in metrics['anomalies']:
                try:
                    if hasattr(x, 'item'): x = x.item()
                    anom_strs.append(str(int(float(x))))
                except: pass
        anom_json = "[" + ",".join(anom_strs) + "]"
        
        is_sig_str = "true" if is_sig else "false"
        final_json_str = f"""
        {{
            "chart_data": {chart_data_json},
            "trend_analysis": {{
                "direction": "{direction}",
                "slope": {slope_val},
                "is_significant": {is_sig_str},
                "thresholds": {thresh_json},
                "anomalies": {anom_json}
            }},
            "meta": {{
                "total_points": {len(chart_data_strs)},
                "time_range_hours": {int(hours)}
            }}
        }}
        """
        
        # Removed duplicate PlainTextResponse import
        return PlainTextResponse(content=final_json_str, media_type="application/json")
        
    except Exception as e:
        print(f"Main Error in trend data: {e}")
        import traceback
        traceback.print_exc()
        
        # 极限兜底：返回一个绝对安全的空结构
        import time
        safe_now = int(time.time())
        safe_fallback = f"""
        {{
            "chart_data": [{{"timestamp": {safe_now}, "value": 50.0, "count": 1}}],
            "trend_analysis": {{
                "direction": "stable",
                "slope": 0.0,
                "is_significant": false,
                "thresholds": [50.0],
                "anomalies": []
            }},
            "meta": {{
                "total_points": 1,
                "time_range_hours": {int(hours)},
                "error": "Data formatting failed, showing fallback"
            }}
        }}
        """
        # Removed duplicate PlainTextResponse import
        return PlainTextResponse(content=safe_fallback, media_type="application/json")

if __name__ == "__main__":
    import uvicorn
    import webbrowser
    import threading
    import time
    
    def open_browser():
        # 循环检查端口是否开放，最多等待 30 秒
        print("等待服务器启动...", flush=True)
        for i in range(30):
            try:
                # 尝试连接端口
                import socket
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(1)
                result = s.connect_ex(('127.0.0.1', 8000))
                s.close()
                
                if result == 0:
                    print("服务器已就绪！正在打开浏览器...", flush=True)
                    time.sleep(1) # 再多等一秒确保 HTTP 服务可用
                    webbrowser.open("http://127.0.0.1:8000/home.html")
                    return
            except:
                pass
            time.sleep(1)
        
        print("超时：服务器启动似乎太慢，请手动访问 http://127.0.0.1:8000/home.html")
        
    # 自动打开浏览器
    print("启动服务器中... 请访问 http://127.0.0.1:8000")
    threading.Thread(target=open_browser, daemon=True).start()
    
    # 禁用 access log 以减少控制台刷屏
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")


@app.on_event("startup")
def _start_auto_monitor():
    """启动即运行后台巡检：默认每 15 分钟（AUTO_REFRESH_MIN）；AUTO_MONITOR=0 可关。"""
    _AUTO_STATE["interval_min"] = int(os.getenv("AUTO_REFRESH_MIN", "15") or 15)
    _AUTO_STATE["first_delay"] = int(os.getenv("AUTO_FIRST_DELAY", "6") or 6)
    if os.getenv("AUTO_MONITOR", "1") == "0":
        _AUTO_STATE["enabled"] = False
        print("[auto] 后台自动巡检已禁用（AUTO_MONITOR=0）")
        return
    _AUTO_STATE["enabled"] = True
    print(f"[auto] 后台自动巡检已启动：启动后 {_AUTO_STATE['first_delay']}s 首次执行，此后每 {_AUTO_STATE['interval_min']} 分钟")
    threading.Thread(target=_auto_loop, daemon=True).start()
