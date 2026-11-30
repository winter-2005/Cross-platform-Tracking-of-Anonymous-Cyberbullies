import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import precision_recall_curve, average_precision_score, confusion_matrix, f1_score, accuracy_score, precision_score, recall_score
from scipy.sparse import hstack
import matplotlib
import warnings
warnings.filterwarnings('ignore')

# 解决中文显示问题
matplotlib.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial Unicode MS', 'sans-serif']
matplotlib.rcParams['axes.unicode_minus'] = False

def run_experiment():
    print("Loading ToxiCN dataset...")
    df = pd.read_csv('ToxiCN_1.0.csv')
    df = df.dropna(subset=['content', 'toxic'])
    
    # 1. Feature Extraction
    print("Extracting features...")
    # Text features (Simulating semantic/lexical features)
    tfidf = TfidfVectorizer(max_features=3000, min_df=3)
    X_text = tfidf.fit_transform(df['content'])
    
    # Behavioral/Meta features (Simulating user behavior/platform features)
    # ToxiCN has 'length', 'num_attacked', 'platform'
    scaler = StandardScaler()
    X_num = scaler.fit_transform(df[['length', 'num_attacked']].fillna(0))
    X_platform = pd.get_dummies(df['platform']).values
    X_meta = np.hstack((X_num, X_platform))
    
    # Fusion features
    X_fusion = hstack([X_text, X_meta])
    
    y = df['toxic'].values
    
    # 2. Train/Test Split
    print("Splitting dataset...")
    X_train_text, X_test_text, y_train, y_test = train_test_split(X_text, y, test_size=0.2, random_state=42, stratify=y)
    X_train_fusion, X_test_fusion, _, _ = train_test_split(X_fusion, y, test_size=0.2, random_state=42, stratify=y)
    
    # 3. Train Models
    print("Training models...")
    # Baseline 1: TF-IDF + LR (representing traditional ML)
    clf_base1 = LogisticRegression(max_iter=500, random_state=42)
    clf_base1.fit(X_train_text, y_train)
    y_prob_base1 = clf_base1.predict_proba(X_test_text)[:, 1]
    y_pred_base1 = clf_base1.predict(X_test_text)
    
    # Baseline 2: Text Only Neural Net (representing BERT text-only baseline)
    clf_base2 = MLPClassifier(hidden_layer_sizes=(128,), max_iter=50, random_state=42, early_stopping=True)
    clf_base2.fit(X_train_text, y_train)
    y_prob_base2 = clf_base2.predict_proba(X_test_text)[:, 1]
    y_pred_base2 = clf_base2.predict(X_test_text)
    
    # Proposed: Fusion Neural Net (Text + Meta)
    clf_fusion = MLPClassifier(hidden_layer_sizes=(128, 64), max_iter=50, random_state=42, early_stopping=True)
    clf_fusion.fit(X_train_fusion, y_train)
    y_prob_fusion = clf_fusion.predict_proba(X_test_fusion)[:, 1]
    y_pred_fusion = clf_fusion.predict(X_test_fusion)
    
    # 4. Print Metrics
    models = [('Baseline-SVM/LR', y_pred_base1), ('Baseline-NN(Text)', y_pred_base2), ('FusionModel', y_pred_fusion)]
    print("\n--- EXPERIMENT RESULTS ---")
    for name, y_pred in models:
        acc = accuracy_score(y_test, y_pred)
        p = precision_score(y_test, y_pred)
        r = recall_score(y_test, y_pred)
        f1 = f1_score(y_test, y_pred)
        print(f"{name}: Acc={acc:.4f}, P={p:.4f}, R={r:.4f}, F1={f1:.4f}")
        
    # 5. Plot 1: Confusion Matrix for FusionModel
    print("Plotting Confusion Matrix...")
    cm = confusion_matrix(y_test, y_pred_fusion)
    plt.figure(figsize=(8, 6))
    sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', 
                xticklabels=['0_NonToxic', '1_Toxic'], 
                yticklabels=['0_NonToxic', '1_Toxic'],
                annot_kws={"size": 14})
    plt.title('Confusion Matrix (FusionModel)', fontsize=16)
    plt.xlabel('Predicted Label', fontsize=12)
    plt.ylabel('True Label', fontsize=12)
    plt.tight_layout()
    plt.savefig('real_confusion_matrix.png', dpi=300)
    plt.close()
    
    # 6. Plot 2: PR Curve
    print("Plotting PR Curve...")
    plt.figure(figsize=(8, 6))
    
    for name, y_prob, color in [('Baseline-SVM/LR', y_prob_base1, 'green'), 
                                ('Baseline-NN(Text)', y_prob_base2, 'red'), 
                                ('FusionModel', y_prob_fusion, 'blue')]:
        precision, recall, _ = precision_recall_curve(y_test, y_prob)
        ap = average_precision_score(y_test, y_prob)
        plt.plot(recall, precision, color=color, lw=2, label=f'{name} (AP={ap:.3f})')
        
    plt.title('PR Curve Analysis', fontsize=16)
    plt.xlabel('Recall', fontsize=12)
    plt.ylabel('Precision', fontsize=12)
    plt.legend(loc='lower left')
    plt.grid(True, linestyle='--', alpha=0.7)
    plt.tight_layout()
    plt.savefig('real_pr_curve.png', dpi=300)
    plt.close()
    
    # 7. Plot 3: F1 Score vs Confidence (Threshold)
    print("Plotting F1 Score Curve...")
    plt.figure(figsize=(8, 6))
    thresholds = np.linspace(0.01, 0.99, 100)
    
    for name, y_prob, color in [('Baseline-SVM/LR', y_prob_base1, 'green'), 
                                ('Baseline-NN(Text)', y_prob_base2, 'red'), 
                                ('FusionModel', y_prob_fusion, 'blue')]:
        f1_scores = [f1_score(y_test, (y_prob >= t).astype(int)) for t in thresholds]
        max_f1 = max(f1_scores)
        max_t = thresholds[np.argmax(f1_scores)]
        plt.plot(thresholds, f1_scores, color=color, lw=2, label=f'{name} (Max F1={max_f1:.3f} @ {max_t:.2f})')
        
    plt.title('F1 Score vs Confidence Threshold', fontsize=16)
    plt.xlabel('Confidence Threshold', fontsize=12)
    plt.ylabel('F1 Score', fontsize=12)
    plt.legend(loc='lower center')
    plt.grid(True, linestyle='--', alpha=0.7)
    plt.tight_layout()
    plt.savefig('real_f1_curve.png', dpi=300)
    plt.close()
    
    print("All real charts generated successfully!")

if __name__ == '__main__':
    run_experiment()
