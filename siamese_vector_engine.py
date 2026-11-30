import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
from datetime import datetime

class UserBehaviorEncoder:
    """
    将用户行为特征（活跃时间、平台、互动量）转换为数值向量
    """
    @staticmethod
    def encode(record):
        # 1. 时间特征：活跃小时 (0-23) 归一化为正弦/余弦周期特征
        # 理由：23点和0点在风格上是接近的，使用周期编码更科学
        ts = record.get('created_at', 0)
        dt = datetime.fromtimestamp(ts)
        hour = dt.hour
        h_sin = np.sin(2 * np.pi * hour / 24)
        h_cos = np.cos(2 * np.pi * hour / 24)
        
        # 2. 平台特征：One-hot 编码
        platform = record.get('platform', 'v2ex')
        p_vec = [1, 0] if platform == 'v2ex' else [0, 1] # 扩展时增加维度
        
        # 3. 互动特征：归一化处理
        # interactions 示例: {'upvotes': 10, 'replies': 2}
        inter = record.get('interactions', {}) or {}
        upvotes = min(inter.get('upvotes', 0) / 100, 1.0)
        replies = min(inter.get('replies', 0) / 50, 1.0)
        
        return torch.tensor([h_sin, h_cos] + p_vec + [upvotes, replies], dtype=torch.float32)

class TripletLossNetwork(nn.Module):
    """
    Siamese/Triplet 网络结构：用于增强跨平台向量的鲁棒性
    科研依据：通过 Triplet Loss 缩小同一用户在不同平台的距离，拉开不同用户的距离
    """
    def __init__(self, input_dim=800, embedding_dim=256):
        super(TripletLossNetwork, self).__init__()
        self.projection = nn.Sequential(
            nn.Linear(input_dim, 512),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(512, embedding_dim),
            nn.LayerNorm(embedding_dim)
        )
        
    def forward(self, x):
        # 输出 L2 归一化的嵌入向量
        emb = self.projection(x)
        return F.normalize(emb, p=2, dim=1)

def compute_triplet_loss(anchor, positive, negative, margin=1.0):
    """
    Triplet Loss 计算
    Loss = max(d(a, p) - d(a, n) + margin, 0)
    """
    distance_positive = (anchor - positive).pow(2).sum(1)
    distance_negative = (anchor - negative).pow(2).sum(1)
    losses = F.relu(distance_positive - distance_negative + margin)
    return losses.mean()

# 示例：如何组合多维特征
def extract_multimodal_user_vector(bert_hidden, record):
    """
    科学依据：组合语言风格(BERT)、行为模式(Temporal)、社交属性(Metadata)
    """
    behavior_vec = UserBehaviorEncoder.encode(record)
    # bert_hidden 已经在 ingestion_demo.py 中通过 FusionModel 提取 (768维)
    # 这里将行为特征拼接到 BERT 向量之后
    combined = torch.cat([torch.tensor(bert_hidden), behavior_vec], dim=0)
    return combined.numpy().tolist()
