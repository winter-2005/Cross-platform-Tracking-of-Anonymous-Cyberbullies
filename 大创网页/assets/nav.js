// 统一导航：一处维护，各页共享
(function () {
  const items = [
    ["/home.html", "总览"],
    ["/analysis.html", "研判台"],
    ["/graph.html", "图谱", true],
    ["/report.html", "报告", true],
    ["/legal.html", "法条检索"],
  ];
  const here = location.pathname.toLowerCase().replace(/\/$/, "/home.html");
  const nav = document.getElementById("nav");
  if (!nav) return;
  nav.innerHTML = items.map(([href, label, todo]) =>
    todo
      ? `<span class="todo" title="重做中">${label}</span>`
      : `<a href="${href}" class="${here === href ? "on" : ""}">${label}</a>`
  ).join("");
})();
