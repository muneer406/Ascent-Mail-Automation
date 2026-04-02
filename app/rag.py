import re
import faiss
import numpy as np
from sentence_transformers import SentenceTransformer
from typing import List, Dict


class FAQRetriever:
    """FAQ retrieval system using sentence transformers and FAISS"""

    def __init__(self, faq_path: str):
        self.model = SentenceTransformer('all-MiniLM-L6-v2')
        self.chunks = self._load_faq(faq_path)
        self.index = self._build_index()

    def _load_faq(self, path: str) -> List[str]:
        """Load FAQ content from file"""
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()

        qa_pairs = re.split(r'Q:\s*', text)[1:]
        chunks = []

        for pair in qa_pairs:
            if 'A:' in pair:
                q, a = pair.split('A:', 1)
                chunks.append(f"Q: {q.strip()}\nA: {a.strip()}")

        return chunks

    def _build_index(self):
        """Build FAISS index for semantic search"""
        embeddings = self.model.encode(self.chunks)
        index = faiss.IndexFlatL2(len(embeddings[0]))
        index.add(np.array(embeddings))
        return index

    def retrieve_relevant_faqs(self, query: str, top_k: int = 3) -> List[Dict]:
        """Retrieve most relevant FAQ entries for a query"""
        if not self.chunks:
            return []

        query_embedding = self.model.encode([query])
        distances, indices = self.index.search(
            query_embedding, min(top_k, len(self.chunks)))

        results = []
        for i, idx in enumerate(indices[0]):
            if idx < len(self.chunks):
                results.append({
                    'content': self.chunks[idx],
                    # Convert distance to similarity
                    'similarity': 1.0 / (1.0 + distances[0][i])
                })

        return results


class RAG:
    def __init__(self, faq_path):
        self.model = SentenceTransformer('all-MiniLM-L6-v2')
        self.chunks = self.load_faq(faq_path)
        self.index = self.build_index()

    def load_faq(self, path):
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()

        qa_pairs = re.split(r'Q:\s*', text)[1:]
        chunks = []

        for pair in qa_pairs:
            if 'A:' in pair:
                q, a = pair.split('A:', 1)
                chunks.append(f"Q: {q.strip()}\nA: {a.strip()}")

        return chunks

    def build_index(self):
        embeddings = self.model.encode(self.chunks)
        index = faiss.IndexFlatL2(len(embeddings[0]))
        index.add(np.array(embeddings))
        return index

    def retrieve(self, query, k=3):
        q_emb = self.model.encode([query])
        D, I = self.index.search(q_emb, k)
        return [self.chunks[i] for i in I[0]]
