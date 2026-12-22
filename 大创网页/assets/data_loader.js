// 在线优先读实时接口，离线/失败回退到预导出的 bundle.js
window.loadData = async function () {
  if (location.protocol !== "file:") {
    try {
      const r = await fetch("/api/webdata", { cache: "no-store" });
      if (r.ok) {
        const d = await r.json();
        window.DATA = d;
        startAutoWatch(d);
        return d;
      }
    } catch (e) { /* 回退静态 bundle */ }
  }
  return window.DATA || {};
};

// 后台巡检完成提示条：任何页面停留时，巡检更新后给出「点击刷新」，避免看到旧数据
function startAutoWatch(d) {
  if (window.__autoWatch || location.protocol === "file:" || document.getElementById("fresh-bar")) return;
  window.__autoWatch = true;
  let seen = (d && d.auto_status && d.auto_status.last_finish) || "";
  setInterval(async () => {
    try {
      const r = await fetch("/api/auto/status", { cache: "no-store" });
      if (!r.ok) return;
      const a = await r.json();
      if (!a.running && a.last_finish && seen && a.last_finish !== seen) {
        let bar = document.getElementById("__auto_toast");
        if (!bar) {
          bar = document.createElement("div");
          bar.id = "__auto_toast";
          bar.style.cssText = "position:fixed;right:18px;bottom:18px;z-index:9999;background:#0f1c2e;border:1px solid var(--cyan,#4cc2ff);color:#e8eef7;border-radius:6px;padding:10px 14px;font-size:12px;box-shadow:0 6px 22px rgba(0,0,0,.45);display:flex;gap:10px;align-items:center;max-width:420px";
          bar.innerHTML = '<span id="__auto_msg"></span><button id="__auto_btn" style="background:var(--cyan,#4cc2ff);color:#04121a;border:0;border-radius:4px;padding:4px 10px;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap">刷新本页</button>';
          document.body.appendChild(bar);
        }
        document.getElementById("__auto_msg").textContent = `后台巡检已更新数据（${a.last_finish}${a.summary ? "，" + a.summary : ""}），本页还是旧快照，点击刷新查看最新结果。`;
        document.getElementById("__auto_btn").onclick = () => location.reload();
      }
    } catch (e) {}
  }, 20000);
}
