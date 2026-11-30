from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN
from pptx.dml.color import RGBColor
import os

prs = Presentation()

# Use 16:9 layout
prs.slide_width = Inches(16)
prs.slide_height = Inches(9)

def add_title_slide(prs, title_text, subtitle_text):
    slide_layout = prs.slide_layouts[0]
    slide = prs.slides.add_slide(slide_layout)
    title = slide.shapes.title
    subtitle = slide.placeholders[1]
    title.text = title_text
    subtitle.text = subtitle_text
    return slide

def add_content_slide(prs, title_text, content_bullets, images=None):
    slide_layout = prs.slide_layouts[5] # Blank slide with title
    slide = prs.slides.add_slide(slide_layout)
    title = slide.shapes.title
    title.text = title_text
    
    # Add text box for bullets
    txBox = slide.shapes.add_textbox(Inches(0.5), Inches(1.2), Inches(15), Inches(2.5))
    tf = txBox.text_frame
    tf.word_wrap = True
    
    for idx, bullet in enumerate(content_bullets):
        if idx == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        p.text = bullet
        p.level = 0
        p.font.size = Pt(22)
        
    # Add images
    if images:
        num_images = len(images)
        if num_images == 1:
            slide.shapes.add_picture(images[0], Inches(4), Inches(4), height=Inches(4.5))
        elif num_images == 2:
            slide.shapes.add_picture(images[0], Inches(1.5), Inches(4.5), height=Inches(4))
            slide.shapes.add_picture(images[1], Inches(8.5), Inches(4.5), height=Inches(4))
        elif num_images == 3:
            slide.shapes.add_picture(images[0], Inches(0.5), Inches(4.5), width=Inches(4.5))
            slide.shapes.add_picture(images[1], Inches(5.5), Inches(4.5), width=Inches(4.5))
            slide.shapes.add_picture(images[2], Inches(10.5), Inches(4.5), width=Inches(4.5))
        elif num_images == 6:
            # 2 rows, 3 cols
            slide.shapes.add_picture(images[0], Inches(0.5), Inches(4), height=Inches(2.2))
            slide.shapes.add_picture(images[1], Inches(5.5), Inches(4), height=Inches(2.2))
            slide.shapes.add_picture(images[2], Inches(10.5), Inches(4), height=Inches(2.2))
            slide.shapes.add_picture(images[3], Inches(0.5), Inches(6.5), height=Inches(2.2))
            slide.shapes.add_picture(images[4], Inches(5.5), Inches(6.5), height=Inches(2.2))
            slide.shapes.add_picture(images[5], Inches(10.5), Inches(6.5), height=Inches(2.2))

img_dir = "PPT可用图片"
def get_img(name):
    path = os.path.join(img_dir, name)
    if not os.path.exists(path):
        print(f"Warning: Image not found - {path}")
    return path

# Slide 1: 封面
add_title_slide(prs, "跨平台匿名网暴监测与预警系统结项汇报", "汇报人：项目团队\n指导教师：项目导师")

# Slide 2: 研究背景与意义
add_content_slide(prs, "研究背景与意义", [
    "【研究背景】社交媒体普及，网暴事件高发，且呈现跨平台传播、隐蔽性强、有组织化等新特征。",
    "【痛点问题】传统方法在复杂语境下鲁棒性差、预警机制多为静态导致响应滞后、缺乏跨平台溯源能力。",
    "【研究意义】突破单一平台监管壁垒；从“事后处置”向“事前主动预警”转变，为净化网络生态提供技术解决方案。"
], [get_img("网暴现象1.png"), get_img("网暴现象2.png"), get_img("网暴现象3.png")])

# Slide 3: 系统架构
add_content_slide(prs, "总体系统架构与流程", [
    "采用分层架构：数据基础设施层、智能算法引擎层、服务逻辑层、应用交互层。",
    "全流程闭环：抗指纹抓取 -> 数据清洗 -> 多模态检测 -> 传播影响力计算 -> 动态阈值预警 -> 可视化大屏。"
], [get_img("架构图.png"), get_img("流程图.png")])

# Slide 4: 研究内容与方法 - 数据采集底座
add_content_slide(prs, "研究内容与方法：抗指纹数据采集底座", [
    "基于StealthyFetcher的抗指纹穿透技术，动态注入浏览器底层指纹，实现无感穿透WAF与防爬机制。",
    "针对单页应用(SPA)，利用无头浏览器进行动态渲染与DOM树异步解析，实现“所见即所抓”。",
    "智能多策略降级采集：StealthyFetcher -> 移动端降级 -> 纯HTTP源码解析，保障高可用性。"
], [get_img("系统爬虫流程图.png"), get_img("单页应用(SPA)的动态渲染与DOM树异步解析原理图.png"), get_img("多策略降级机制流程图.png")])

# Slide 5: 研究内容与方法 - 多模态融合检测模型
add_content_slide(prs, "研究内容与方法：多模态融合检测模型 (FusionModel)", [
    "引入BERT预训练模型提取深层语义特征，解决传统BoW无法捕捉复杂隐蔽语境的局限。",
    "结合领域敏感词法密度分布与用户行为序列（如傅里叶变换映射的时间特征）。",
    "将深层语义、词法烈度与行为特征在统一高维空间级联，联合优化输出判定结果。"
], [get_img("BERTScore.png"), get_img("FusionModel示意图.png")])

# Slide 6: 研究内容与方法 - 风险评估与动态预警
add_content_slide(prs, "研究内容与方法：网暴风险指数(CRI)与动态预警", [
    "构建用户-帖子-平台的异质信息网络(HIN)，引入PageRank量化节点的传播影响力。",
    "CRI量化评估：综合融合模型置信度(SI)、敏感词密度(KD)与传播影响力(PR)加权得出风险指数。",
    "自适应动态预警：利用时间序列滑动窗口，计算CRI移动平均值与标准差，构建动态阈值，敏锐捕捉爆发拐点。"
], [get_img("异质信息网络示意图.png"), get_img("动态预警流程图.png")])

# Slide 7: 研究过程与成果展示 - 源抓取与风险评估
add_content_slide(prs, "研究过程与成果展示：跨平台源抓取与风险评估", [
    "展示风险检测源抓取功能：后台下发采集指令，实时抓取跨平台多源数据。",
    "通过FusionModel和CRI算法，对源抓取内容进行结构化呈现与高、中、低风险评估。"
], [get_img("预览图3.png"), get_img("预览图4.png"), get_img("预览图6.png")])

# Slide 8: 研究过程与成果展示 - 关联簇与相似度对比
add_content_slide(prs, "研究过程与成果展示：关联簇与相似度对比检索", [
    "跨平台关联簇：自动挖掘水军账号与有组织网暴群体的协同特征。",
    "相似度对比与全库检索：不仅支持对刚抓取内容进行向量相似度计算检索，同时还支持自行输入两段文本进行相似度计算比对。"
], [get_img("预览图5.png"), get_img("预览图7.png"), get_img("预览图8.png")])

# Slide 9: 研究过程与成果展示 - 综合监测大屏与法律咨询
add_content_slide(prs, "研究过程与成果展示：综合监测大屏与法律咨询", [
    "构建轻量级响应式大屏，提供网暴总体态势、趋势曲线、高危警报的直观情报视图。",
    "内置法律咨询模块，为网暴受害者或平台管理人员提供应对指导与相关法规查询。"
], [get_img("预览图1.png"), get_img("预览图2.png"), get_img("预览图9.png")])

# Slide 10: 实验评估与验证
add_content_slide(prs, "实验评估与验证", [
    "在真实数据集与中文敏感词库上进行评估，FusionModel准确率提升约8.6%，召回率提升约10.3%。",
    "模型能稳定收敛并在不同阈值下保持较高的F1-Score，证明了其在隐蔽网暴识别任务中的高鲁棒性。"
], [get_img("actual_loss_curve.png"), get_img("prof_confusion_matrix.png"), get_img("prof_f1_curve.png"), get_img("prof_pr_curve.png"), get_img("chart_bar_comparison.png"), get_img("chart_line_trend.png")])

# Slide 11: 取得的成果
add_content_slide(prs, "取得的成果", [
    "【学术论文】已成功申报一篇省级期刊论文：《跨平台匿名网暴监测与预警研究》。",
    "【知识产权】已获得该系统的软件著作权（软著）1项。",
    "【竞赛奖项】荣获“公安院校学生科技应用创新大赛”铜奖。",
    "【应用成效】系统能够有效识别同源水军攻击，提高日常监测效率，并已具备落地应用的完整度。"
])

# Slide 12: 特色或创新点
add_content_slide(prs, "特色或创新点", [
    "【模型创新】多模态融合网络(FusionModel)：突破单一文本局限，深度融合语义、词法与行为特征。",
    "【算法创新】复合风险指数(CRI)：引入异质图网络与PageRank，精准量化信息传播势能。",
    "【机制创新】自适应动态预警：利用时间序列滑动窗口替代静态阈值，有效解决舆情“潮汐效应”。",
    "【工程创新】抗指纹穿透采集：底层指纹伪装结合动态渲染，打破了跨平台数据感知的技术壁垒。"
])

# Slide 13: 研究体会
add_content_slide(prs, "研究体会", [
    "【工程实践】深刻认识到解决真实的网暴问题不仅需要前沿的AI算法，更需要强大的工程底座(如抗反爬技术)支撑。",
    "【学科交叉】融合了自然语言处理、图网络理论与统计学时间序列算法，才构建出全面立体的评估体系。",
    "【社会责任】技术应向善，作为公安院校的学子，利用专业技术守护网络清朗空间、维护社会稳定是我们不可推卸的责任。"
])

# Slide 14: 致谢
add_title_slide(prs, "感谢聆听！", "敬请各位专家批评指正")

prs.save("结项汇报.pptx")
print("PPT generated successfully at 结项汇报.pptx")
