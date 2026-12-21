# 跨平台匿名网暴监测与预警系统

面向社交媒体公开内容的网络暴力治理工具，尝试解决三个问题：**变体黑话识别不准、跨平台马甲追不到、舆情拐点预警滞后**。

系统以公开页面采集为入口，采用**三层判定**：本地召回模型先筛候选，大模型再按「作者角色 + R1–R5 行为类别」两步判定，最后人工核验高风险样本；风险度由危害与传播热度合成，账号关系用共现网络与画像呈现。

> 早期版本用自训 BERT 直接判定「是否网暴」。实测发现它训练的是「群体歧视」标签空间，在真实语料上误报率约 60%（见「数据与模型」）。现将其降为对照基线，判定改由召回 + 大模型完成。

> 本项目为大学生创新创业训练计划项目成果，配套一篇中文期刊论文与一项软件著作权。代码按研究与教学用途开源。

## 主要能力

| 模块 | 做法 |
|---|---|
| 数据采集 | 虎扑板块/帖子/回复抓取（含作者 UID、时间、属地）；也可在页面现场采集 |
| 召回层 | 本地 `Qwen3Guard-Gen-0.6B` 判断「值不值得细看」，不判类别 |
| 内容判定 | 大模型两步：先判作者角色（施害/转述/谴责/讨论/无关），仅施害者再判 R1–R5 |
| 风险量化 | `CRI = 100 × SI × (0.6 + 0.4 × KD)`，SI 由类别与强度决定，KD 由同帖热度归一 |
| 账号网络 | 同帖共现图：度数、k-core、中介中心性、Louvain 社区、账号画像 |
| 预警 | 只对**已人工核验**的样本分级（红/橙/黄），未核进「待核队列」 |
| 图片理解 | 表情包/长截图 → OCR + 描述 + 有害线索（线索须能引用原文） |
| 可视化 | 六页：总览 / 研判台 / 涉政频道 / 图谱（含时间轴回放）/ 报告 / 法条检索，统一侧栏导航 |
| 报告 | 一键导出 docx 研判报告（数字全部读实跑结果） |

## 目录结构

```
backend_api.py            FastAPI 服务与全部 API
start.py / start.bat      一键启动：起服务 + 打开研判台
demo.py                   一键演示流水线（采集→召回→判定→风险→预警）
recall.py                 本地召回层（Qwen3Guard）
risk.py                   CRI 风险度
account_profile.py        账号画像与预警分级
graph_hupu.py             虎扑账号共现网络
image_understand.py       图片理解（OCR + 线索）
scripts/make_report.py     研判报告导出
大创网页/                  前端：home 总览 / analysis 研判台 / political 涉政 / graph 图谱 / report 报告 / legal 法条
adapters.py               各平台采集适配器
graph_engine.py           异质图构建、CRI 与传播影响力
bert_cyberbully_train.py  BERT 基线（已退役，保留作对照）
scripts/                  采样、标注、比对、导出等研究脚本
```

## 快速开始

1. **Python 3.10–3.12**（建议 3.11），`pip install -r requirements.txt`；
2. 复制 `.env.example` 为 `.env`，填 `GLM_API_KEY`；数据库填 `supabase_config.json`；
3. 准备召回模型（约 1.5GB，二选一）：

   ```bash
   # HuggingFace 镜像
   HF_ENDPOINT=https://hf-mirror.com python -c "from huggingface_hub import snapshot_download as s; s('Qwen/Qwen3Guard-Gen-0.6B', cache_dir='models/hf')"
   ```

   或从 ModelScope 下载 `Qwen/Qwen3Guard-Gen-0.6B` 放到 `models/hf/`；
4. 生成前端数据：`python scripts/export_web_data.py`；
5. 启动：双击 `start.bat`（或 `python start.py`），浏览器打开总览；侧栏可切到研判台/涉政频道/图谱/报告。

自检：`python check_config.py` 检查 Key 与 Cookie，只显示前缀。

### 演示流程（约 1 分钟）

```bash
python demo.py --fast                    # 采集 + 召回，约 10 秒
python demo.py --board yingshi           # 带判定，约 1–3 分钟（受免费接口限流影响）
```

或直接在研判台点「开始采集」与「图片研判」。

### 5 分钟演示路径

1. `python start.py`，自动打开 `http://127.0.0.1:8000/home.html`（总览）
2. 看 KPI 与风险榜（数据已预抓，断网也能显示）
3. 进「研判台」点「开始采集」→ 选影视区 1 帖 → 约 10 秒出候选
4. 选一张截图拖进「图片研判」→ 查看描述/OCR/线索
5. 若后端在线：`curl -s localhost:8000/api/health` 展示数据量与指标版本
6. 需要报告：`python scripts/make_report.py` → `报告/*.docx`

演示前自检：

```bash
python probe_platforms.py   # 采集平台
python offline_check.py     # 断网渲染
python acceptance_check.py  # 全流程验收：启动→六页→报告→断网，输出 PASS 与耗时
curl -s localhost:8000/api/health
```

### 微博 / 贴吧采集（需要一次人工登录）

```bash
python browser_session_auto.py     # 弹浏览器，登录微博/过贴吧验证，自动保存会话
python probe_platforms.py          # 两个 PASS 才开始采（贴吧需 .env 的 TIEBA_COOKIE 注入浏览器）

# 微博：热搜/关键词 → 微博列表 → 热评（结果按 native_id 合并进 weibo_raw.json）
python weibo_collect.py --hot 10 --pages 1 --comments 10
python weibo_collect.py --queries 库里复出,韦德儿子 --pages 2

# 贴吧：热榜话题/指定吧 → 帖子正文 → 回复楼层（Playwright 渲染 + 注入 TIEBA_COOKIE；滚动累积楼层）
python tieba_collect.py --hot-topics 2 --threads-per 2 --max-replies 20
python tieba_collect.py --bars 电影,抗压背锅 --threads-per 3 --max-replies 20
```

说明：贴吧 PC 页是 JS 渲染的，旧选择器（`.d_post_content`）已失效，requests 直连百度域名还会超时；
现在统一用 Playwright 浏览器网络栈 + 注入 Cookie，贴吧热榜话题、帖子正文、回复楼层都能拿到，结果存
`.workbuddy/m01/tieba_raw.json`（与 hupu_raw / weibo_raw 同构，按 `native_id` 去重合并）。

### 断网演示

研判台只依赖本地 `data/bundle.js` 与 `data/echarts.min.js`，断网可正常渲染：

```bash
python offline_check.py            # 检查外链 + 断网渲染，应输出两个 PASS
```

六个页面都只读本地 `data/bundle.js` 与 `echarts.min.js`，断网可渲染；只有现场采集与图片研判需要后端。

## 配置说明

配置分两个文件，**各管一摊，不重复**：

| 文件 | 放什么 | 是否进仓库 |
|---|---|---|
| `supabase_config.json` | Supabase 的 URL 与密钥 | 否（已 gitignore） |
| `.env` | 平台 Cookie、智谱 API Key、代理、模型名 | 否（已 gitignore） |

统一由 `config.py` 读取，**不要在别的脚本里另写一套**。取值优先级：`.env` → `supabase_config.json` → 系统环境变量（`.env` 最高，防止旧环境变量把新配置盖掉）。

`supabase_config.json`：

```json
{
  "SUPABASE_URL": "https://<project-ref>.supabase.co",
  "SUPABASE_SECRET_KEY": "sb_secret_...",
  "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_..."
}
```

- `SUPABASE_SECRET_KEY`：服务端密钥，等价于旧版 `service_role`，会绕过 RLS，**只能放在后端**。
- `SUPABASE_PUBLISHABLE_KEY`：可公开密钥，受 RLS 限制，前端直连时才需要。

`.env`（复制 `.env.example` 得到，模板里只有占位符）：

```ini
WEIBO_COOKIE=
TIEBA_COOKIE=
GLM_API_KEY=
GLM_MODEL_TEXT=glm-4.7-flash
GLM_MODEL_VISION=glm-4.6v-flash
REDDIT_PROXY=
```

- 填法：等号后面直接粘贴，不加引号、前后不留空格；
- 文本与视觉两个模型**共用同一把 `GLM_API_KEY`**，不用申请两个；
- 填完运行 `python check_config.py` 自检，只显示前缀，不会泄露完整值。

旧版用的 `set_cookies.bat` 已不需要：它是把 Cookie 塞进环境变量再启动，现在统一走 `.env`，两者同时存在也不会冲突（`.env` 优先）。

### 网络代理

`config.py` 启动时会做两件事，避免被残留代理拖死：

- **清理失效代理**：如果 `HTTP(S)_PROXY` 指向一个没有在监听的端口，直接清掉；
- **域名直连名单**：把 `supabase.co`、`bigmodel.cn`、微博/贴吧/虎扑/水木加入 `NO_PROXY`，这些请求永不经过代理。

需要出境的只有 Reddit，用 `.env` 里的 `REDDIT_PROXY` 单独指定，Clash 保持**规则模式**（不要全局，也不要开 TUN）。

## 数据库表

| 表 | 用途 |
|---|---|
| `model_outputs` | 原始内容与字段（平台、native_id、作者、时间、属地） |
| `recall_labels` | 召回层输出（safety、类别、是否涉政、是否候选） |
| `content_labels` | 大模型判定结果（角色 A–E、R1–R5、强度、证据） |
| `user_associations` | 跨平台关联簇（历史表，当前未启用） |

建表与补列脚本见 `add_columns.sql` 与 `supabase/migrations/`（若有）。

## 数据与模型

- **召回模型**：`Qwen3Guard-Gen-0.6B`，Apache 2.0，本地推理，仅用于筛候选。模型文件约 1.5GB，已 `gitignore`，需自行下载（见快速开始）。
- **判定模型**：智谱 `glm-4.7-flash`（免费），只允许免费模型，`config.assert_free_model()` 会对非白名单模型直接报错。
- **视觉模型**：`glm-4.6v-flash`（免费），用于图片 OCR 与线索判断。
- **BERT 基线**：训练数据为 ToxiCN（<https://github.com/DUT-lujunyu/ToxiCN>），权重约 390MB，通过 Releases 分发。实测在真实语料上误报率约 60%，且标签空间只覆盖群体歧视，**已不参与判定**，保留用于对照与回归测试。
- **敏感词库**：涉及内容安全，不随仓库分发；新链路不依赖词库。

## 常见问题

| 现象 | 处理 |
|---|---|
| 返回 `1305 访问量过大` | 免费模型限流，脚本会自动退避重试；急用可换时段 |
| 找不到 Qwen3Guard 模型 | 设环境变量 `QWEN_GUARD_DIR` 指向模型目录，或放到 `models/hf/` |
| 端口被占用 | `python start.py --port 8011` |
| 研判台数据为空 | 先跑 `python scripts/export_web_data.py` |
| 图片/判定一直转圈 | 免费接口排队，最长可能 1–2 分钟；失败会显示原因 |

## 免责声明

本项目仅用于学术研究、教学与技术验证。采集功能请遵守目标平台的用户协议与 `robots.txt`，遵守《网络安全法》《个人信息保护法》等法律法规；不得用于未授权的大规模抓取、人肉搜索或任何侵犯他人权益的用途。仓库中的示例数据均为构造数据。

## 致谢

- [Scrapling](https://github.com/D4Vinci/Scrapling) — 抗指纹采集
- [Transformers](https://github.com/huggingface/transformers) / [PyTorch](https://pytorch.org/) — 模型与训练
- [NetworkX](https://networkx.org/) / [SciPy](https://scipy.org/) — 图计算与统计检验
