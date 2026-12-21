"""M12 验收自检：从零启动服务 → 六页在线巡检 → 报告生成 → 断网（file://）主线渲染。

不调用任何外部大模型，不采集平台数据；全程自动化，输出 PASS/FAIL 与耗时。
用法：python acceptance_check.py [--keep]
结果写入 .workbuddy/m12/acceptance.json
"""

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

OUT = ".workbuddy/m12/acceptance.json"

ONLINE_CHECKS = {
    "home.html": ("#topic-rows tr", "#fc-rows tr", "#alerts .alert"),
    "analysis.html": ("#tbody tr",),
    "graph.html": ("#c-rows tr", "#loc-rows tr"),
    "political.html": ("#src-rows tr",),
    "report.html": ("#reps .rep",),
    "legal.html": ("#catalog .item",),
}
OFFLINE_CHECKS = {
    "home.html": ("#topic-rows tr",),
    "analysis.html": ("#tbody tr",),
    "graph.html": ("#c-rows tr",),
    "political.html": ("#src-rows tr",),
    "report.html": ("#reps .rep",),
}


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def wait_url(url, timeout=90):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def counts(pg, keys):
    return {k: pg.eval_on_selector_all(k, "e=>e.length") for k in keys}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--port", type=int, default=0)
    args = ap.parse_args()

    port = args.port or free_port()
    base = f"http://127.0.0.1:{port}"
    result = {"started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "port": port, "steps": {}}
    ok_all = True

    # 1) 从零启动
    t0 = time.time()
    env = dict(os.environ)
    env["SNAPSHOT_SCHEDULE"] = "0"
    env["AUTO_MONITOR"] = "0"   # 验收只测本地展示与接口，避免后台巡检并发改写数据
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend_api:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=os.path.dirname(os.path.abspath(__file__)),
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        ready = wait_url(base + "/api/health", timeout=90)
        t_ready = round(time.time() - t0, 1)
        print(f"[1] 启动到就绪: {'PASS' if ready else 'FAIL'}  {t_ready}s")
        result["steps"]["startup"] = {"ok": ready, "seconds": t_ready}
        ok_all &= ready
        if not ready:
            raise RuntimeError("服务未就绪")

        # 2) 在线六页巡检
        from playwright.sync_api import sync_playwright
        t1 = time.time()
        online = {}
        with sync_playwright() as p:
            b = p.chromium.launch()
            for page, keys in ONLINE_CHECKS.items():
                pg = b.new_page(viewport={"width": 1440, "height": 900})
                errs = []
                pg.on("pageerror", lambda e: errs.append(str(e)))
                pg.goto(f"{base}/{page}", wait_until="networkidle")
                pg.wait_for_timeout(700)
                c = counts(pg, keys)
                ok = all(v > 0 for v in c.values()) and not errs
                online[page] = {"ok": ok, "counts": c, "errors": errs[:1]}
                print(f"    {page:<15} {'PASS' if ok else 'FAIL'}  {c}  err={len(errs)}")
                ok_all &= ok
                pg.close()
            b.close()
        t_pages = round(time.time() - t1, 1)
        result["steps"]["online_pages"] = {"ok": all(v["ok"] for v in online.values()),
                                           "seconds": t_pages, "pages": online}
        print(f"[2] 在线六页巡检: {t_pages}s")

        # 3) 一键重新生成报告
        t2 = time.time()
        req = urllib.request.Request(base + "/api/report/generate", method="POST")
        with urllib.request.urlopen(req, timeout=90) as r:
            rep = json.loads(r.read().decode("utf-8"))
        t_rep = round(time.time() - t2, 2)
        rep_ok = bool(rep.get("ok")) and len(rep.get("reports") or []) > 0
        print(f"[3] 重新生成报告: {'PASS' if rep_ok else 'FAIL'}  {t_rep}s  共 {len(rep.get('reports') or [])} 份")
        result["steps"]["report"] = {"ok": rep_ok, "seconds": t_rep, "reports": len(rep.get("reports") or [])}
        ok_all &= rep_ok

        # 4) 关键接口自检
        api_ok = []
        for path in ("/api/webdata", "/api/topics", "/api/forecast", "/api/political",
                     "/api/location", "/api/clusters", "/api/reports", "/api/image/assets"):
            try:
                with urllib.request.urlopen(base + path, timeout=10) as r:
                    api_ok.append((path, r.status == 200))
            except Exception:
                api_ok.append((path, False))
        api_pass = all(v for _, v in api_ok)
        print(f"[4] 接口 8 项: {'PASS' if api_pass else 'FAIL'}  " +
              " ".join(p.replace('/api/', '') for p, v in api_ok if not v) or "全部 200")
        result["steps"]["apis"] = {"ok": api_pass, "items": api_ok}
        ok_all &= api_pass

        # 5) 断网（file://）主线渲染
        t3 = time.time()
        offline = {}
        with sync_playwright() as p:
            b = p.chromium.launch()
            for page, keys in OFFLINE_CHECKS.items():
                ctx = b.new_context(viewport={"width": 1440, "height": 900}, offline=True)
                pg = ctx.new_page()
                errs = []
                pg.on("pageerror", lambda e: errs.append(str(e)))
                url = "file:///" + os.path.abspath(os.path.join("大创网页", page)).replace("\\", "/")
                pg.goto(url, wait_until="load")
                pg.wait_for_timeout(1200)
                c = counts(pg, keys)
                ok = all(v > 0 for v in c.values()) and not errs
                offline[page] = {"ok": ok, "counts": c, "errors": errs[:1]}
                print(f"    offline {page:<15} {'PASS' if ok else 'FAIL'}  {c}  err={len(errs)}")
                ok_all &= ok
                ctx.close()
            b.close()
        t_off = round(time.time() - t3, 1)
        result["steps"]["offline"] = {"ok": all(v["ok"] for v in offline.values()),
                                      "seconds": t_off, "pages": offline}
        print(f"[5] 断网渲染: {t_off}s")

        total = round(time.time() - t0, 1)
        result["total_seconds"] = total
        result["ok"] = ok_all
        print(f"\n总耗时 {total}s（验收线 300s） → {'PASS' if ok_all and total <= 300 else 'FAIL'}")
    except Exception as e:
        result["ok"] = False
        result["error"] = f"{type(e).__name__}: {e}"
        print("验收中断:", result["error"])
        ok_all = False
    finally:
        if not args.keep:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        json.dump(result, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("结果:", OUT)
    return 0 if ok_all else 1


if __name__ == "__main__":
    raise SystemExit(main())
