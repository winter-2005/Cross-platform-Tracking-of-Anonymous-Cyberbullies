import os
import torch
from sklearn.metrics import classification_report
from transformers import BertTokenizer, default_data_collator
import torch.utils.data as td

import bert_cyberbully_train as m

def main():
    (train_texts, train_labels), (dev_texts, dev_labels), (test_texts, test_labels) = m.load_data()
    categories, lexicon_sets = m.load_lexicons("Vocabulary")
    tokenizer = BertTokenizer.from_pretrained("bert-base-chinese")
    ds = m.CyberbullyDataset(test_texts, test_labels, tokenizer, categories, lexicon_sets)
    loader = td.DataLoader(ds, batch_size=16, collate_fn=default_data_collator)

    model = m.FusionModel("bert-base-chinese", 3 + len(categories), num_labels=2)
    sd_path = os.path.join("best_bert_cyberbully_model", "pytorch_model.bin")
    sd = torch.load(sd_path, map_location="cpu")
    model.load_state_dict(sd)
    model.eval()

    preds = []
    with torch.no_grad():
        for batch in loader:
            outputs = model(
                input_ids=batch["input_ids"],
                attention_mask=batch["attention_mask"],
                keyword_feats=batch["keyword_feats"],
            )
            logits = outputs.logits
            preds.extend(torch.argmax(logits, dim=1).cpu().numpy().tolist())
    print("preds_len:", len(preds))
    print("labels_len:", len(test_labels))

    report = classification_report(
        test_labels,
        preds,
        target_names=["非网暴", "网暴"],
        digits=4,
    )
    out_dir = "bert_cyberbully_results"
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "classification_report.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(report)
    print(out_path, "written")

if __name__ == "__main__":
    main()
