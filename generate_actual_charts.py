import json
from pathlib import Path
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
import matplotlib
import pandas as pd

# 解决中文显示问题
matplotlib.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial Unicode MS', 'sans-serif']
matplotlib.rcParams['axes.unicode_minus'] = False

BASE_DIR = Path(__file__).resolve().parent
PPT_IMG_DIR = BASE_DIR / 'PPT可用图片'

# 1. 绘制真实的训练 Loss 曲线
def plot_real_loss():
    with open(BASE_DIR / 'bert_cyberbully_results' / 'checkpoint-1000' / 'trainer_state.json', 'r', encoding='utf-8') as f:
        data = json.load(f)
        
    steps = []
    losses = []
    for log in data['log_history']:
        if 'loss' in log:
            steps.append(log['step'])
            losses.append(log['loss'])
            
    plt.figure(figsize=(8.4, 5.4))
    # 为了让曲线平滑，可以使用指数加权移动平均(EMA)
    alpha = 0.3
    ema_losses = [losses[0]]
    for i in range(1, len(losses)):
        ema_losses.append(alpha * losses[i] + (1 - alpha) * ema_losses[-1])

    raw_color = '#c65d2e'
    smooth_color = '#163a70'

    plt.plot(
        steps,
        losses,
        color=raw_color,
        alpha=0.75,
        linewidth=1.8,
        linestyle='--',
        marker='o',
        markersize=3.8,
        markevery=max(1, len(steps) // 14),
        label='Original Loss'
    )
    plt.plot(
        steps,
        ema_losses,
        color=smooth_color,
        linewidth=3.0,
        linestyle='-',
        marker='s',
        markersize=4.2,
        markevery=max(1, len(steps) // 14),
        label='Smoothed Loss'
    )
    plt.title('FusionModel 训练损失下降曲线 (Training Loss)', fontsize=15)
    plt.xlabel('训练步数 (Steps)', fontsize=12)
    plt.ylabel('损失 (Loss)', fontsize=12)
    plt.legend(frameon=True, fontsize=11)
    plt.grid(True, linestyle=':', linewidth=0.8, alpha=0.7)
    plt.tight_layout()
    plt.savefig(BASE_DIR / 'actual_loss_curve.png', dpi=600, bbox_inches='tight')
    plt.savefig(PPT_IMG_DIR / 'actual_loss_curve.png', dpi=600, bbox_inches='tight')
    plt.close()

# 2. 绘制真实的混淆矩阵
def plot_real_cm():
    # 数据来源于 classification_report.txt
    cm = np.array([[2427, 788], [427, 1680]])
    labels = ['非网暴 (Non-Toxic)', '网暴 (Toxic)']
    
    plt.figure(figsize=(7, 6))
    sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', 
                xticklabels=labels, yticklabels=labels, 
                annot_kws={'size': 16})
    plt.title('多模态融合网络 (FusionModel) 测试集混淆矩阵', fontsize=14)
    plt.xlabel('预测标签 (Predicted)', fontsize=12)
    plt.ylabel('真实标签 (True)', fontsize=12)
    plt.tight_layout()
    plt.savefig(BASE_DIR / 'actual_confusion_matrix.png', dpi=300)
    plt.close()

if __name__ == '__main__':
    plot_real_loss()
    plot_real_cm()
    print("Generated actual_loss_curve.png and actual_confusion_matrix.png based on real local data!")
