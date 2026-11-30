import urllib.request
import pandas as pd
import os

url = "https://raw.githubusercontent.com/DUT-lujunyu/ToxiCN/main/ToxiCN_1.0.csv"
output_path = "ToxiCN_1.0.csv"

print("Downloading ToxiCN dataset...")
try:
    urllib.request.urlretrieve(url, output_path)
    print("Download successful!")
    df = pd.read_csv(output_path)
    print(df.head())
    print(f"Total samples: {len(df)}")
    print(f"Columns: {df.columns.tolist()}")
    print(f"Label distribution:\n{df['toxic'].value_counts()}")
except Exception as e:
    print(f"Error: {e}")
