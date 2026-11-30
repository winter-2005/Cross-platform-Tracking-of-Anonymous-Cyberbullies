#  验证清洗 train.csv 文件


# import pandas as pd
# import re
# 
# # 加载原始 train.csv（用你从 GitHub 下载的未清洗文件）
# raw_train = pd.read_csv("train.csv", encoding="utf-8")  # 编码按实际情况换 gbk（如果需要）
# 
# # 1. 统计缺失值（看 TEXT/label 列是否有空白）
# missing_text = raw_train["TEXT"].isna().sum()
# missing_label = raw_train["label"].isna().sum()
# print(f"1. 缺失值统计：")
# print(f"   - TEXT 列空值数量：{missing_text}")
# print(f"   - label 列空值数量：{missing_label}")
# 
# # 2. 统计重复行（看是否有完全一样的样本）
# duplicate_rows = raw_train.duplicated().sum()
# print(f"\n2. 完全重复的样本数量：{duplicate_rows}")
# 
# # 3. 检查标签合法性（看 label 是否只有 0/1，符合标注规则）
# invalid_labels = raw_train[~raw_train["label"].isin([0, 1])]["label"].count()
# print(f"\n3. 无效标签（非 0/1）数量：{invalid_labels}")
# 
# # 4. 检查文本噪声（随机抽 10 行，看是否有 URL/HTML 标签等）
# print(f"\n4. 随机抽 10 行文本，检查是否有明显噪声（如 http、<xxx>）：")
# sample_texts = raw_train["TEXT"].sample(10, random_state=42).tolist()
# for i, text in enumerate(sample_texts, 1):
#     # 检查是否包含 URL 或 HTML 标签
#     has_url = bool(re.search(r'http\S+', str(text)))
#     has_html = bool(re.search(r'<[^>]+>', str(text)))
#     # print(f"   第{i}行：{'含URL' if has_url else '无URL'}，{'含HTML' if has_html else '无HTML'}，内容：{text[:50]}...")



import pandas as pd
import re
import jieba

# --------------------------
# 步骤1：加载数据
# --------------------------
# 替换成你的文件路径（确保和stopwords.txt同目录）
train = pd.read_csv("train.csv", encoding="utf-8")
dev = pd.read_csv("dev.csv", encoding="utf-8")
test = pd.read_csv("test.csv", encoding="utf-8")  # 已有label列，无需转换

# 检查test是否有label列（确认用户反馈）
print("测试集列名：", test.columns.tolist())  # 应包含'label'


# --------------------------
# 步骤2：文本标准化（重点调整：保留并替换表情）
# --------------------------
def normalize_text(text):
    if pd.isna(text):
        return ""
    
    # 1. 先替换表情符号（保留情绪信息）
    # 扩展更多表情映射（根据你的数据补充）
    emoji_map = {
        r'[😡😠👊💢]': '[愤怒表情]',    # 愤怒类
        r'[🤢🤮]': '[厌恶表情]',         # 厌恶类
        r'[😭😢]': '[悲伤表情]',         # 悲伤类
        r'[👍👏]': '[积极表情]'          # 积极类（网暴中较少，可保留）
    }
    for emoji_pattern, label in emoji_map.items():
        text = re.sub(emoji_pattern, label, text)  # 正则匹配同类表情
    
    # 2. 替换网络黑话（补充更多你的数据中常见的黑话）
    slang_map = {
        "mmp": "[不雅词汇]",
        "傻X": "[不雅词汇]",
        "屌": "[不雅词汇]",
        "龟儿子": "[不雅词汇]",
        "脑瘫": "[不雅词汇]",
        "绝了": "非常",
        "yyds": "非常好"
    }
    for slang, standard in slang_map.items():
        text = text.replace(slang, standard)
    
    # 3. 去除特殊符号（保留中文、数字、基本标点、已替换的表情标签）
    # 注意：[愤怒表情]中的[]和文字要保留，所以正则允许[a-zA-Z\u4e00-\u9fa50-9，。！？；：“”‘’（）\[\]]
    text = re.sub(r'[^\u4e00-\u9fa50-9，。！？；：“”‘’（）\[\]a-zA-Z\s]', '', text)
    
    # 4. 统一空格和换行（处理全角空格、连续空格）
    text = re.sub(r'\s+', ' ', text).strip()  # 不会破坏正常句子结构，仅统一空格
    
    return text

# 应用到所有文本列
train["TEXT_normalized"] = train["TEXT"].apply(normalize_text)
dev["TEXT_normalized"] = dev["TEXT"].apply(normalize_text)
test["TEXT_normalized"] = test["TEXT"].apply(normalize_text)


# --------------------------
# 步骤3：分词（使用你的stopwords.txt）
# --------------------------
# 从文件加载停用词（确保stopwords.txt和代码同目录）
with open("stopwords.txt", "r", encoding="utf-8") as f:
    stopwords = set([line.strip() for line in f])  # 用set加快查询速度

def cut_text(text):
    if not text:  # 空文本返回空
        return ""
    # 分词（精确模式，适合网暴文本的短句子）
    words = jieba.lcut(text)
    # 过滤：去除停用词、单字、纯空格
    filtered = [
        word for word in words 
        if word not in stopwords 
        and len(word) > 1 
        and word.strip()  # 排除纯空格
    ]
    return " ".join(filtered)  # 用空格连接，方便后续转特征

# 应用分词
train["TEXT_cut"] = train["TEXT_normalized"].apply(cut_text)
dev["TEXT_cut"] = dev["TEXT_normalized"].apply(cut_text)
test["TEXT_cut"] = test["TEXT_normalized"].apply(cut_text)


# --------------------------
# 步骤4：保存预处理结果
# --------------------------
train.to_csv("train_preprocessed.csv", index=False, encoding="utf-8-sig")
dev.to_csv("dev_preprocessed.csv", index=False, encoding="utf-8-sig")
test.to_csv("test_preprocessed.csv", index=False, encoding="utf-8-sig")

print("预处理完成！生成文件：")
print("- 训练集：train_preprocessed.csv")
print("- 验证集：dev_preprocessed.csv")
print("- 测试集：test_preprocessed.csv（使用原有label列）")