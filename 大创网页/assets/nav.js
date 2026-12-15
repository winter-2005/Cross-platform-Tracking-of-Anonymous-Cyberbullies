// 统一侧栏导航：与 v2.css 配套，一处维护
(function () {
  var items = [
    ["/home.html", "总览"],
    ["/analysis.html", "研判台"],
    ["/political.html", "涉政频道"],
    ["/graph.html", "图谱"],
    ["/report.html", "报告"],
    ["/legal.html", "法条检索"]
  ];
  function render() {
    var nav = document.getElementById("nav");
    if (!nav) return;
    var here = location.pathname.toLowerCase().replace(/\/$/, "/home.html");
    nav.innerHTML = items.map(function (it) {
      return '<a href="' + it[0] + '" class="' + (here === it[0] ? "on" : "") + '"><i></i><span>' + it[1] + '</span></a>';
    }).join("");
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", render);
  else render();
})();
