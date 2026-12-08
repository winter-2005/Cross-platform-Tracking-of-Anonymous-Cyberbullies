# 跨平台匿名网暴监测与预警系统

面向社交媒体公开内容的网络暴力治理工具，尝试解决三个问题：**变体黑话识别不准、跨平台马甲追不到、舆情拐点预警滞后**。

系统以抗指纹采集为数据入口，用「BERT + 敏感词库」融合模型做内容判别，用异质图上的 PageRank 量化传播影响力，再用 GraphSAGE 把不同平台的账号聚成关联簇，最后用非参数趋势检验做动态阈值预警。

> 本项目为大学生创新创业训练计划项目成果，配套一篇中文期刊论文与一项软件著作权。代码按研究与教学用途开源。

## 主要能力

| 模块 | 做法 |
|---|---|
| 数据采集 | Scrapling `StealthyFetcher` 抗指纹采集，动态渲染 + 多策略降级 |
| 内容检测 | BERT 语义特征 + 敏感词库词法特征 + 用户行为序列 → `FusionModel` 特征级联 |
| 风险量化 | `CRI =（SI×0.4 + Norm(KD)×0.6）×(1 + PR×100)`，PR 由异质图 PageRank 得出 |
| 跨平台关联 | 高维向量余弦相似度 + GraphSAGE 聚类，Siamese 三元组损失优化同源判定 |
| 趋势预警 | Theil-Sen 稳健斜率 + Mann-Kendall 非参数检验 + 滑动窗口动态阈值 |
| 可视化 | 态势总览、功能页（抓取/评估/相似度/关联簇）、法律检索三个页面 |

## 目录结构

```
backend_api.py            FastAPI 服务与全部 API
run_system.bat            一键启动后端 + 后台巡逻
run_patrol.py             后台自动巡逻（定时采集与研判）
大创网页/                  前端页面：home / index / legal
adapters.py               各平台采集适配器（微博 / 贴吧 / Reddit / V2EX 等）
graph_engine.py           异质图构建、CRI 与传播影响力计算
gnn_engine.py             GraphSAGE 聚类与关联簇落库
trend_engine.py           趋势计算与动态阈值预警
similarity_service.py     语义相似度检索
siamese_vector_engine.py  孪生网络同源判定
bert_cyberbully_train.py  融合模型训练与评估
generate_*charts.py       论文与 PPT 用图表生成
```

## 快速开始

1. **Python 3.10–3.12**（PyTorch 对 3.13 的支持仍不完整，建议 3.11）
2. 安装依赖：`pip install -r requirements.txt`
3. 配置数据库：复制 `supabase_config.example.json` 为 `supabase_config.json`，填入项目 URL 与密钥
4. 准备模型：从 [Releases](../../releases) 下载 `best_bert_cyberbully_model.zip`，解压到项目根目录，得到 `best_bert_cyberbully_model/`
5. 准备词库：`Vocabulary/` 下的敏感词表未随仓库分发，需自行准备（每行一个词，按类别分文件）
6. 启动：双击 `run_system.bat`，浏览器访问 `http://127.0.0.1:8000/home.html`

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
| `model_outputs` | 采集到的内容、模型判别结果、`style_vector`、CRI 与传播分值 |
| `user_associations` | 跨平台关联簇（cluster_id / author_id / platform / confidence） |

建表与补列脚本见 `add_columns.sql`。

## 数据与模型

- **训练数据**：ToxiCN 中文网络暴力数据集（<https://github.com/DUT-lujunyu/ToxiCN>）。因许可与体积原因未随仓库分发，请按上游说明获取；预处理脚本见 `yuchuli.py`。
- **模型权重**：体积约 390 MB，通过 Releases 分发，不进入 git 历史。
- **敏感词库**：涉及内容安全，不随仓库分发。

## 免责声明

本项目仅用于学术研究、教学与技术验证。采集功能请遵守目标平台的用户协议与 `robots.txt`，遵守《网络安全法》《个人信息保护法》等法律法规；不得用于未授权的大规模抓取、人肉搜索或任何侵犯他人权益的用途。仓库中的示例数据均为构造数据。

## 致谢

- [Scrapling](https://github.com/D4Vinci/Scrapling) — 抗指纹采集
- [Transformers](https://github.com/huggingface/transformers) / [PyTorch](https://pytorch.org/) — 模型与训练
- [NetworkX](https://networkx.org/) / [SciPy](https://scipy.org/) — 图计算与统计检验
