from sentence_transformers import SentenceTransformer
import numpy as np

model = SentenceTransformer("all-MiniLM-L6-v2")

def embed_chunks(chunks):
    embeddings = model.encode(chunks)
    return [np.array(e, dtype=np.float32) for e in embeddings]

def embed_query(text):
    return np.array(model.encode([text])[0], dtype=np.float32)
