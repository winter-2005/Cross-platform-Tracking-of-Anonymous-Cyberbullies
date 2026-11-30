import pandas as pd
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset
from transformers import BertTokenizer, BertForSequenceClassification, BertModel, Trainer, TrainingArguments
from transformers.modeling_outputs import SequenceClassifierOutput
from sklearn.metrics import classification_report
import os
import glob

# --------------------------
# 1. 数据加载
# --------------------------
def load_data():
    """加载预处理后的数据"""
    train_df = pd.read_csv("train_preprocessed.csv")
    dev_df = pd.read_csv("dev_preprocessed.csv")
    test_df = pd.read_csv("test_preprocessed.csv")

    for df in (train_df, dev_df, test_df):
        df.dropna(subset=["TEXT_cut", "label"], inplace=True)
        df["TEXT_cut"] = df["TEXT_cut"].astype(str)
        df["label"] = df["label"].astype(int)
    
    # 提取文本和标签（确保列名正确）
    train_texts = train_df["TEXT_cut"].tolist()
    train_labels = train_df["label"].tolist()
    
    dev_texts = dev_df["TEXT_cut"].tolist()
    dev_labels = dev_df["label"].tolist()
    
    test_texts = test_df["TEXT_cut"].tolist()
    test_labels = test_df["label"].tolist()
    
    return (train_texts, train_labels), (dev_texts, dev_labels), (test_texts, test_labels)

def load_lexicons(dir_path="Vocabulary"):
    files = sorted([p for p in glob.glob(os.path.join(dir_path, "*.txt"))])
    categories = []
    lexicon_sets = []
    for fp in files:
        cat = os.path.splitext(os.path.basename(fp))[0]
        categories.append(cat)
        with open(fp, "r", encoding="utf-8", errors="ignore") as f:
            words = [w.strip() for w in f.readlines()]
        words = [w for w in words if w]
        words_norm = set(words)
        lexicon_sets.append(words_norm)
    return categories, lexicon_sets

def compute_keyword_features(text, lexicon_sets):
    tokens = [t for t in str(text).split() if t]
    n = max(len(tokens), 1)
    cat_counts = []
    for s in lexicon_sets:
        c = 0
        for t in tokens:
            if t in s:
                c += 1
        cat_counts.append(c)
    total_hits = sum(cat_counts)
    hits_total_norm = total_hits / n
    hits_ratio = total_hits / n
    any_hit_flag = 1.0 if total_hits > 0 else 0.0
    cat_norm = [c / n for c in cat_counts]
    feats = [hits_total_norm, hits_ratio, any_hit_flag] + cat_norm
    return torch.tensor(feats, dtype=torch.float32)

# --------------------------
# 2. 数据集类定义
# --------------------------
class CyberbullyDataset(Dataset):
    def __init__(self, texts, labels, tokenizer, categories, lexicon_sets, max_length=128):
        self.texts = texts
        self.labels = labels
        self.tokenizer = tokenizer
        self.categories = categories
        self.lexicon_sets = lexicon_sets
        self.max_length = max_length
    
    def __len__(self):
        return len(self.texts)
    
    def __getitem__(self, idx):
        text = self.texts[idx]
        label = self.labels[idx]
        
        encoding = self.tokenizer(
            text,
            truncation=True,
            padding="max_length",
            max_length=self.max_length,
            return_tensors="pt"
        )
        keyword_feats = compute_keyword_features(text, self.lexicon_sets)
        item = {
            "input_ids": encoding["input_ids"].flatten(),
            "attention_mask": encoding["attention_mask"].flatten(),
            "labels": torch.tensor(label, dtype=torch.long),
            "keyword_feats": keyword_feats
        }
        return item

class FusionModel(nn.Module):
    def __init__(self, bert_name, feat_dim, num_labels=2):
        super().__init__()
        try:
            self.bert = BertModel.from_pretrained(bert_name, local_files_only=True)
        except Exception:
            try:
                from transformers import AutoConfig
                config = AutoConfig.from_pretrained(bert_name, local_files_only=True)
            except Exception:
                from transformers import BertConfig
                config = BertConfig()
            self.bert = BertModel(config)
        hidden = self.bert.config.hidden_size
        fusion_in = hidden + feat_dim
        self.classifier = nn.Sequential(
            nn.Linear(fusion_in, hidden),
            nn.Dropout(0.1),
            nn.ReLU(),
            nn.Linear(hidden, num_labels)
        )

    def forward(self, input_ids=None, attention_mask=None, keyword_feats=None, behavior_feats=None, labels=None, return_style_vector=False):
        """
        升级后的前向传播：融合 BERT 特征、词库特征及行为特征
        behavior_feats: 包含活跃时间、平台属性等 (Tensor)
        """
        outputs = self.bert(input_ids=input_ids, attention_mask=attention_mask)
        pooled = outputs.pooler_output # 768 维
        
        # 融合多模态特征
        # pooled: 语言风格
        # keyword_feats: 词法特征
        # behavior_feats: 行为/元数据特征 (如果传入)
        if behavior_feats is not None:
            x = torch.cat([pooled, keyword_feats, behavior_feats], dim=1)
        else:
            x = torch.cat([pooled, keyword_feats], dim=1)
            
        logits = self.classifier(x)
        loss = None
        if labels is not None:
            loss = nn.CrossEntropyLoss()(logits, labels)
        
        if return_style_vector:
            # 返回融合后的高维向量作为用户指纹
            return SequenceClassifierOutput(loss=loss, logits=logits, hidden_states=x)
        return SequenceClassifierOutput(loss=loss, logits=logits)

# --------------------------
# 3. 模型训练
# --------------------------
def train_model():
    # 加载数据
    (train_texts, train_labels), (dev_texts, dev_labels), (test_texts, test_labels) = load_data()
    
    # 加载中文BERT分词器和预训练模型
    tokenizer = BertTokenizer.from_pretrained("bert-base-chinese")
    categories, lexicon_sets = load_lexicons("Vocabulary")
    feat_dim = 3 + len(categories)
    model = FusionModel("bert-base-chinese", feat_dim, num_labels=2)
    
    # 创建数据集
    train_dataset = CyberbullyDataset(train_texts, train_labels, tokenizer, categories, lexicon_sets)
    dev_dataset = CyberbullyDataset(dev_texts, dev_labels, tokenizer, categories, lexicon_sets)
    test_dataset = CyberbullyDataset(test_texts, test_labels, tokenizer, categories, lexicon_sets)
    
    # 训练参数设置
    training_args = TrainingArguments(
        output_dir="./bert_cyberbully_results",  # 输出目录
        num_train_epochs=3,                      # 全量训练3轮
        per_device_train_batch_size=8,           # 适配CPU的较小批次
        per_device_eval_batch_size=16,           # 评估较小批次
        learning_rate=2e-5,                     # 学习率（BERT常用）
        weight_decay=0.01,                      # 权重衰减（防止过拟合）
        logging_dir="./logs",                    # 日志目录
        logging_steps=10,
        fp16=torch.cuda.is_available()
    )
    
    def compute_metrics(eval_pred):
        import numpy as np
        from sklearn.metrics import accuracy_score, precision_recall_fscore_support
        logits, labels = eval_pred
        preds = np.argmax(logits, axis=1)
        precision, recall, f1, _ = precision_recall_fscore_support(labels, preds, average="binary")
        acc = accuracy_score(labels, preds)
        return {"accuracy": acc, "precision": precision, "recall": recall, "f1": f1}

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=dev_dataset,
        compute_metrics=compute_metrics
    )
    
    trainer.train()

    # 从最新checkpoint恢复并评估与保存
    ckpts = sorted([
        p for p in glob.glob(os.path.join("./bert_cyberbully_results", "checkpoint-*"))
    ], key=lambda x: int(os.path.basename(x).split("-")[-1]))
    if ckpts:
        latest = ckpts[-1]
        sf = os.path.join(latest, "model.safetensors")
        pb = os.path.join(latest, "pytorch_model.bin")
        if os.path.exists(sf):
            try:
                from safetensors.torch import load_file as safe_load
                state = safe_load(sf)
                model.load_state_dict(state)
            except Exception:
                pass
        elif os.path.exists(pb):
            state = torch.load(pb, map_location="cpu")
            model.load_state_dict(state)
    
    # --------------------------
    # 4. 模型评估
    # --------------------------
    print("\n=== 模型评估 ===")
    predictions = trainer.predict(test_dataset)
    pred_labels = np.argmax(predictions.predictions, axis=1)
    
    # 输出分类报告
    report = classification_report(
        test_labels,
        pred_labels,
        target_names=["非网暴", "网暴"],
        digits=4
    )
    print(report)
    
    # 保存分类报告
    with open("classification_report.txt", "w", encoding="utf-8") as f:
        f.write(report)
    
    # --------------------------
    # 5. 模型保存
    # --------------------------
    print("\n=== 保存模型 ===")
    # 保存最佳模型
    os.makedirs("./best_bert_cyberbully_model", exist_ok=True)
    torch.save(model.state_dict(), os.path.join("./best_bert_cyberbully_model", "pytorch_model.bin"))
    # 保存分词器
    tokenizer.save_pretrained("./best_bert_cyberbully_tokenizer")
    
    print("模型保存完成！")
    print("模型路径: ./best_bert_cyberbully_model")
    print("分词器路径: ./best_bert_cyberbully_tokenizer")

# --------------------------
# 6. 模型预测（使用保存的模型）
# --------------------------
def predict_with_saved_model(text):
    """使用保存的模型预测新文本"""
    # 加载保存的分词器和模型
    tokenizer = BertTokenizer.from_pretrained("./best_bert_cyberbully_tokenizer")
    categories, lexicon_sets = load_lexicons("Vocabulary")
    feat_dim = 3 + len(categories)
    model = FusionModel("bert-base-chinese", feat_dim, num_labels=2)
    sd_path = os.path.join("./best_bert_cyberbully_model", "pytorch_model.bin")
    if os.path.exists(sd_path):
        state_dict = torch.load(sd_path, map_location="cpu")
        model.load_state_dict(state_dict)
    
    model.eval()
    
    # 文本编码
    encoding = tokenizer(
        text,
        truncation=True,
        padding="max_length",
        max_length=128,
        return_tensors="pt"
    )
    keyword_feats = compute_keyword_features(text, lexicon_sets).unsqueeze(0)
    input_ids = encoding["input_ids"]
    attention_mask = encoding["attention_mask"]
    
    # 预测
    with torch.no_grad():  # 关闭梯度计算
        outputs = model(input_ids=input_ids, attention_mask=attention_mask, keyword_feats=keyword_feats)
        logits = outputs.logits
        pred_probs = torch.softmax(logits, dim=1)  # 转换为概率
        pred_label = torch.argmax(logits, dim=1).item()
    
    # 返回结果
    result = "网暴" if pred_label == 1 else "非网暴"
    confidence = pred_probs[0][pred_label].item()
    
    return {
        "text": text,
        "prediction": result,
        "confidence": round(confidence, 4)
    }

def finalize_from_latest_checkpoint():
    (train_texts, train_labels), (dev_texts, dev_labels), (test_texts, test_labels) = load_data()
    tokenizer = BertTokenizer.from_pretrained("bert-base-chinese")
    categories, lexicon_sets = load_lexicons("Vocabulary")
    feat_dim = 3 + len(categories)
    # 找到最新checkpoint
    ckpts = sorted([
        p for p in glob.glob(os.path.join("./bert_cyberbully_results", "checkpoint-*"))
    ], key=lambda x: int(os.path.basename(x).split("-")[-1]))
    if not ckpts:
        return
    latest = ckpts[-1]
    # 构建模型并加载权重
    model = FusionModel("bert-base-chinese", feat_dim, num_labels=2)
    sf = os.path.join(latest, "model.safetensors")
    pb = os.path.join(latest, "pytorch_model.bin")
    if os.path.exists(sf):
        from safetensors.torch import load_file as safe_load
        state = safe_load(sf)
        model.load_state_dict(state)
    elif os.path.exists(pb):
        state = torch.load(pb, map_location="cpu")
        model.load_state_dict(state)
    model.eval()
    # 构建测试数据加载
    test_dataset = CyberbullyDataset(test_texts, test_labels, tokenizer, categories, lexicon_sets)
    from transformers import default_data_collator
    import torch.utils.data as td
    loader = td.DataLoader(test_dataset, batch_size=16, collate_fn=default_data_collator)
    all_preds = []
    with torch.no_grad():
        for batch in loader:
            logits = model(input_ids=batch["input_ids"], attention_mask=batch["attention_mask"], keyword_feats=batch["keyword_feats"])['logits']
            preds = torch.argmax(logits, dim=1).cpu().numpy().tolist()
            all_preds.extend(preds)
    # 生成并保存报告
    report = classification_report(
        test_labels,
        all_preds,
        target_names=["非网暴", "网暴"],
        digits=4
    )
    with open("classification_report.txt", "w", encoding="utf-8") as f:
        f.write(report)
    # 保存最佳模型与分词器
    os.makedirs("./best_bert_cyberbully_model", exist_ok=True)
    torch.save(model.state_dict(), os.path.join("./best_bert_cyberbully_model", "pytorch_model.bin"))
    tokenizer.save_pretrained("./best_bert_cyberbully_tokenizer")

# --------------------------
# 主函数
# --------------------------
if __name__ == "__main__":
    train_model()
