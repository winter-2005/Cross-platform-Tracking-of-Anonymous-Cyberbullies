[x] 了解当前 `index.html` 与 `backend_api.py` 中爬虫、评估与对比模块的现状
[x] 在后端 (`backend_api.py`) 实现基于 `Scrapling` 的源抓取 API `/api/scrape-url`
[x] 在后端实现风险评估 API `/api/assess-risk`，调用预训练模型并落库、结合图计算 CRI
[x] 前端 (`index.html`) 对接源抓取功能，实现“开始抓取”、“停止”及“右侧实时显示”逻辑
[x] 前端对接“一键评估”按钮与“评估全部”逻辑，调用后端 `/api/assess-risk`
[x] 在“相似度对比”面板中添加“比对最新抓取内容”功能，自动从全库获取最新抓取内容并进行相似度计算和关联分析
[x] 检查整体代码，确保逻辑严密、不影响系统的后台自动巡逻 (Patrol Bot)