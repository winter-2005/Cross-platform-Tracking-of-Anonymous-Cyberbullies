// 在线优先读实时接口，离线/失败回退到预导出的 bundle.js
window.loadData = async function () {
  if (location.protocol !== "file:") {
    try {
      const r = await fetch("/api/webdata", { cache: "no-store" });
      if (r.ok) {
        const d = await r.json();
        window.DATA = d;
        return d;
      }
    } catch (e) { /* 回退静态 bundle */ }
  }
  return window.DATA || {};
};
