import config  # 统一读取 .env，勿删
import torch
import numpy as np
from transformers import BertTokenizer, BertModel
import bert_cyberbully_train as m
import os
import json
import requests
from sklearn.metrics.pairwise import cosine_similarity

class SimilarityService:
    _instance = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def __init__(self):
        print("Initializing SimilarityService...")
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.tokenizer = None
        self.model = None
        self.categories = []
        self.lexicon_sets = []
        self.model_type = "bert" # bert or fusion
        
        # Try to load pretrained models first, fall back to local FusionModel
        self._load_model()

    def _load_model(self):
        # 1. Try text2vec (Online)
        try:
            model_name = "shibing624/text2vec-base-chinese"
            print(f"Attempting to load online model: {model_name}...")
            self.tokenizer = BertTokenizer.from_pretrained(model_name)
            self.model = BertModel.from_pretrained(model_name)
            self.model_type = "bert"
            self.model.to(self.device)
            self.model.eval()
            print(f"Successfully loaded {model_name}")
            return
        except Exception as e:
            print(f"Failed to load {model_name}: {e}")

        # 2. Try bert-base-chinese (Online/Cache)
        try:
            model_name = "bert-base-chinese"
            print(f"Attempting to load fallback model: {model_name}...")
            self.tokenizer = BertTokenizer.from_pretrained(model_name)
            self.model = BertModel.from_pretrained(model_name)
            self.model_type = "bert"
            self.model.to(self.device)
            self.model.eval()
            print(f"Successfully loaded {model_name}")
            return
        except Exception as e:
            print(f"Failed to load {model_name}: {e}")

        # 3. Fallback to Local FusionModel
        print("Falling back to local FusionModel...")
        try:
            self.categories, self.lexicon_sets = m.load_lexicons("Vocabulary")
            tokenizer_path = "./best_bert_cyberbully_tokenizer"
            if os.path.isdir(tokenizer_path):
                self.tokenizer = BertTokenizer.from_pretrained(tokenizer_path, local_files_only=True)
            else:
                # If local tokenizer missing, try bert-base-chinese again but catch error
                try:
                    self.tokenizer = BertTokenizer.from_pretrained("bert-base-chinese")
                except:
                    print("Critical: No tokenizer available.")
                    return

            feat_dim = 3 + len(self.categories)
            self.model = m.FusionModel("bert-base-chinese", feat_dim, num_labels=2)
            
            model_path = os.path.join("best_bert_cyberbully_model", "pytorch_model.bin")
            if os.path.exists(model_path):
                state_dict = torch.load(model_path, map_location=self.device)
                self.model.load_state_dict(state_dict)
            else:
                print("Warning: Local model weights not found! Using initialized weights.")
            
            self.model_type = "fusion"
            self.model.to(self.device)
            self.model.eval()
            print("Successfully loaded local FusionModel")
        except Exception as e:
            print(f"Critical Error: Failed to load any model. {e}")

    def _mean_pooling(self, model_output, attention_mask):
        token_embeddings = model_output[0]
        input_mask_expanded = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
        return torch.sum(token_embeddings * input_mask_expanded, 1) / torch.clamp(input_mask_expanded.sum(1), min=1e-9)

    def get_embedding(self, text):
        if not self.tokenizer or not self.model:
            return None
        
        if self.model_type == "bert":
            # Standard BERT / Text2Vec
            encoded_input = self.tokenizer(
                text,
                padding=True,
                truncation=True,
                max_length=128,
                return_tensors='pt'
            )
            input_ids = encoded_input["input_ids"].to(self.device)
            attention_mask = encoded_input["attention_mask"].to(self.device)
            
            with torch.no_grad():
                model_output = self.model(input_ids=input_ids, attention_mask=attention_mask)
            
            sentence_embeddings = self._mean_pooling(model_output, attention_mask)
            sentence_embeddings = torch.nn.functional.normalize(sentence_embeddings, p=2, dim=1)
            return sentence_embeddings.cpu().numpy()[0]
            
        else:
            # Fusion Model
            encoding = self.tokenizer(
                text,
                truncation=True,
                padding="max_length",
                max_length=128,
                return_tensors="pt"
            )
            keyword_feats = m.compute_keyword_features(text, self.lexicon_sets).unsqueeze(0)
            
            input_ids = encoding["input_ids"].to(self.device)
            attention_mask = encoding["attention_mask"].to(self.device)
            keyword_feats = keyword_feats.to(self.device)
            
            with torch.no_grad():
                outputs = self.model(
                    input_ids=input_ids, 
                    attention_mask=attention_mask, 
                    keyword_feats=keyword_feats,
                    return_style_vector=True
                )
                embedding = outputs.hidden_states.cpu().numpy()[0]
            return embedding

    def compute_similarity(self, text1, text2):
        vec1 = self.get_embedding(text1)
        vec2 = self.get_embedding(text2)
        
        if vec1 is None or vec2 is None:
            return 0.0
            
        score = cosine_similarity(vec1.reshape(1, -1), vec2.reshape(1, -1))[0][0]
        return float(score)

    def _get_supabase_config(self):
        url = os.environ.get("SUPABASE_URL", "").rstrip("/")
        key = (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_PUBLISHABLE_KEY") or os.environ.get("SUPABASE_ANON_KEY"))
        if not url or not key:
            cfg_path = os.path.join(os.getcwd(), "supabase_config.json")
            if os.path.exists(cfg_path):
                with open(cfg_path, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                    url = cfg.get("SUPABASE_URL", "").rstrip("/")
                    key = (cfg.get("SUPABASE_SECRET_KEY") or cfg.get("SUPABASE_SERVICE_ROLE_KEY") or cfg.get("SUPABASE_PUBLISHABLE_KEY") or cfg.get("SUPABASE_ANON_KEY"))
        return url, key

    def search_similar(self, text, limit=5):
        target_vec = self.get_embedding(text)
        if target_vec is None:
            return []
            
        url, key = self._get_supabase_config()
        if not url or not key:
            print("Supabase config missing.")
            return []
            
        headers = {"apikey": key}
        records = []
        offset = 0
        batch_size = 1000
        
        while True:
            api = f"{url}/rest/v1/model_outputs?select=id,text,platform,created_at,risk_score,style_vector&limit={batch_size}&offset={offset}"
            try:
                resp = requests.get(api, headers=headers)
                if resp.status_code != 200:
                    break
                batch = resp.json()
                if not batch:
                    break
                records.extend(batch)
                if len(batch) < batch_size:
                    break
                offset += batch_size
            except Exception as e:
                print(f"Error fetching records: {e}")
                break
            
        results = []
        
        for r in records:
            r_text = r.get('text', '')
            if not r_text:
                continue
            
            db_vec = r.get('style_vector')
            if db_vec is not None and isinstance(db_vec, list) and len(db_vec) == target_vec.shape[0]:
                r_vec = np.array(db_vec)
            else:
                r_vec = self.get_embedding(r_text)
                
            if r_vec is None:
                continue
                
            score = cosine_similarity(target_vec.reshape(1, -1), r_vec.reshape(1, -1))[0][0]
            
            if score > 0.4:
                results.append({
                    "id": r.get('id'),
                    "text": r_text,
                    "platform": r.get('platform'),
                    "created_at": r.get('created_at'),
                    "risk_score": r.get('risk_score'),
                    "similarity": float(score)
                })
            
        results.sort(key=lambda x: x['similarity'], reverse=True)
        return results[:limit]
