from pptx import Presentation
from pptx.util import Inches, Pt

# 创建幻灯片对象
prs = Presentation()

# Slide 1: 封面
slide = prs.slides.add_slide(prs.slide_layouts[0])
title = slide.shapes.title
subtitle = slide.placeholders[1]
title.text = "基于深度学习的跨平台匿名网暴追踪系统"
subtitle.text = "多维语义鉴别与异质图谱穿透技术在网安实战中的应用\n\n汇报人：[你的名字/团队名称]"

# Slide 2: 背景
slide = prs.slides.add_slide(prs.slide_layouts[1])
title = slide.shapes.title
title.text = "研究背景：时代背景与治理挑战"
body = slide.shapes.placeholders[1]
tf = body.text_frame
tf.text = "政策导向：公安部持续推进“净网”、“清朗”系列专项行动，打击网络暴力、网络谣言是维护网络公共秩序的重中之重。"
p = tf.add_paragraph()
p.text = "严峻现状：网暴事件频发，不仅侵害公民合法权益，甚至引发极端现实案件。"
p = tf.add_paragraph()
p.text = "作案演变：不法分子反侦察意识极强，呈现出“跨平台流窜”、“有组织水军化”、“隐蔽化匿名作案”的显著特征。"

# Slide 3: 问题
slide = prs.slides.add_slide(prs.slide_layouts[1])
title = slide.shapes.title
title.text = "问题分析：传统网安巡查模式的“三大技术瓶颈”"
body = slide.shapes.placeholders[1]
tf = body.text_frame
tf.text = "痛点一：语义伪装，识别难\n不法分子广泛使用拼音、谐音、特殊字符等“网络黑话”规避审查，传统基于静态规则和关键词的检索拦截失效。"
p = tf.add_paragraph()
p.text = "痛点二：平台壁垒，穿透难\n各社交平台数据形成“孤岛”，同一网暴团伙利用多平台“马甲”账号流窜作案，单平台数据无法实现实体溯源。"
p = tf.add_paragraph()
p.text = "痛点三：数据嘈杂，预警慢\n海量网络信息中充斥大量“水军刷榜”噪声，传统简单移动平均算法极易产生误报，导致舆情发酵预警严重滞后。"

# Slide 4: 创新 1
slide = prs.slides.add_slide(prs.slide_layouts[1])
title = slide.shapes.title
title.text = "创新工作：总体技术路线图"
body = slide.shapes.placeholders[1]
tf = body.text_frame
tf.text = "“语义-图谱-时序”三维溯源新范式"
p = tf.add_paragraph()
p.text = "微观层：解决“识别难” —— 双驱动语义鉴别"
p = tf.add_paragraph()
p.text = "中观层：解决“穿透难” —— 图神经网络（GNN）实体对齐"
p = tf.add_paragraph()
p.text = "宏观层：解决“预警慢” —— 非参数时序科学预警"

# Slide 5: 创新 2
slide = prs.slides.add_slide(prs.slide_layouts[1])
title = slide.shapes.title
title.text = "创新点一：融合实战先验知识的“双驱动”语义鉴别"
body = slide.shapes.placeholders[1]
tf = body.text_frame
tf.text = "算法设计：首创“预训练大模型（BERT） + 实战特征词库”的 FusionModel 融合架构。"
p = tf.add_paragraph()
p.text = "技术优势：既利用BERT深层提取长文本上下文语境，又引入暴恐、涉政、涉枪涉爆等十余类公安实战词库作为定性锚点。"
p = tf.add_paragraph()
p.text = "实战效果：极大破解了谐音字、缩写的语义伪装，显著降低复杂语境下的误报率与漏报率。"

# Slide 6: 创新 3
slide = prs.slides.add_slide(prs.slide_layouts[1])
title = slide.shapes.title
title.text = "创新点二：基于异质图神经网络的跨平台身份对齐"
body = slide.shapes.placeholders[1]
tf = body.text_frame
tf.text = "算法设计：引入工业级 GraphSAGE 图神经网络与孪生网络（Siamese Network）。"
p = tf.add_paragraph()
p.text = "技术优势：打破“文本检索”局限，将跨平台（微博、贴吧、Reddit等）的用户、文本、时间戳构建为高维异质拓扑图。"
p = tf.add_paragraph()
p.text = "实战效果：精准挖掘跨平台行为模式相似的“马甲”账号，实现跨网域虚拟身份聚类与水军团伙的“拔出萝卜带出泥”。"

# Slide 7: 创新 4
slide = prs.slides.add_slide(prs.slide_layouts[1])
title = slide.shapes.title
title.text = "创新点三：抗噪性极强的非参数时序动态预警"
body = slide.shapes.placeholders[1]
tf = body.text_frame
tf.text = "算法设计：跨学科引入统计与气象学中的 Theil-Sen 稳健估计与 Mann-Kendall 检验模型。"
p = tf.add_paragraph()
p.text = "技术优势：不依赖数据正态分布假设，强效抵抗社交网络中极端异常值（如机器刷量）的干扰。"
p = tf.add_paragraph()
p.text = "实战效果：结合动态阈值算法，实现精准过滤噪声，提供分钟级、高置信度的舆情突变与发酵拐点告警。"

# Slide 8: 系统 1
slide = prs.slides.add_slide(prs.slide_layouts[1])
title = slide.shapes.title
title.text = "系统实现：系统架构与工作流"
body = slide.shapes.placeholders[1]
tf = body.text_frame
tf.text = "底层采集：集成拟人化抗侦察爬虫（Scrapling），跨平台隐蔽获取电子数据线索。"
p = tf.add_paragraph()
p.text = "核心中枢：全异步计算引擎（Graph Engine & Trend Engine），量化网暴风险指数（CRI）。"
p = tf.add_paragraph()
p.text = "交互前台：基于FastAPI与前端可视化技术，打造“开箱即用”的全景研判大屏。"

# Slide 9: 系统 2
slide = prs.slides.add_slide(prs.slide_layouts[1])
title = slide.shapes.title
title.text = "系统实现：核心功能演示"
body = slide.shapes.placeholders[1]
tf = body.text_frame
tf.text = "全景态势感知：多平台数据分布与虚假信息指数实时大屏。"
p = tf.add_paragraph()
p.text = "高危线索追踪：高风险网暴言论动态排行及溯源明细。"
p = tf.add_paragraph()
p.text = "团伙关联图谱：跨平台疑似同一控制人的账号聚类清单。"

# Slide 10: 意义
slide = prs.slides.add_slide(prs.slide_layouts[1])
title = slide.shapes.title
title.text = "实战意义：科技赋能公安实战"
body = slide.shapes.placeholders[1]
tf = body.text_frame
tf.text = "战法升维：由传统的“单平台被动检索拦截”跨越至“跨网域主动图谱推理研判”。"
p = tf.add_paragraph()
p.text = "降本增效：通过自动化侦收与一键智能生成线索报告，极大降低了基层办案民警的技术使用门槛与人工筛查成本。"
p = tf.add_paragraph()
p.text = "实战赋能：系统提供的跨平台关联簇与风险预警，直接为“落地查人”与“摧毁网络黑产链条”提供高价值电子证据指引。"
p = tf.add_paragraph()
p.text = "社会价值：从源头遏制网络暴力的蔓延，为维护清朗、健康的网络空间提供坚实的技术后盾。"

# Slide 11: 结尾
slide = prs.slides.add_slide(prs.slide_layouts[0])
title = slide.shapes.title
title.text = "感谢聆听！"
subtitle = slide.placeholders[1]
subtitle.text = "请各位专家批评指正"

# 保存 PPT
prs.save("跨平台匿名网暴追踪系统_申报汇报.pptx")
print("PPT 生成成功！文件名为：跨平台匿名网暴追踪系统_申报汇报.pptx")