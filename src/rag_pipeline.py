"""
src/rag_pipeline.py  —  RAG pipeline for FCI Shed Incharge AI

Indexes all documents in data/knowledge/ using sentence-transformers embeddings
stored in a persistent ChromaDB vector store.

Usage:
    from src.rag_pipeline import RAGPipeline
    rag = RAGPipeline()
    context = rag.retrieve("what variety does wheat have?", top_k=4)
"""

import json
import logging
from pathlib import Path

ROOT         = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = ROOT / "data" / "knowledge"
INDEX_DIR     = ROOT / "data" / "rag_index"

log = logging.getLogger(__name__)


# ── Dependency check ──────────────────────────────────────────────────────────

try:
    from sentence_transformers import SentenceTransformer
    import chromadb
    RAG_AVAILABLE = True
except ImportError:
    RAG_AVAILABLE = False


# ── RAG Pipeline ──────────────────────────────────────────────────────────────

class RAGPipeline:
    """
    Loads knowledge documents from data/knowledge/, embeds them with a local
    sentence-transformer model, stores in ChromaDB, and retrieves relevant
    chunks for each user query.
    """

    COLLECTION  = "fci_knowledge"
    EMBED_MODEL = "all-MiniLM-L6-v2"   # ~90 MB, downloads once, runs locally
    MIN_CHUNK   = 60                    # ignore chunks shorter than this (chars)

    def __init__(self):
        if not RAG_AVAILABLE:
            raise ImportError(
                "RAG dependencies missing. Run:\n"
                "  pip install sentence-transformers chromadb"
            )

        print("[RAG] Loading embedding model...")
        self.model = SentenceTransformer(self.EMBED_MODEL)

        INDEX_DIR.mkdir(parents=True, exist_ok=True)
        self.client     = chromadb.PersistentClient(path=str(INDEX_DIR))
        self.collection = self.client.get_or_create_collection(
            self.COLLECTION,
            metadata={"hnsw:space": "cosine"}
        )

        if self.collection.count() == 0:
            print("[RAG] Index empty — building now...")
            self._build_index()
        else:
            print(f"[RAG] Index loaded — {self.collection.count()} chunks ready.")

    # ── Indexing ──────────────────────────────────────────────────────────────

    def _split_markdown(self, text: str, source: str) -> list[dict]:
        """Split markdown into chunks at heading boundaries and blank lines."""
        chunks = []
        current_heading = ""
        current_lines   = []

        for line in text.splitlines():
            if line.startswith("#"):
                # Save previous chunk
                block = "\n".join(current_lines).strip()
                if len(block) >= self.MIN_CHUNK:
                    chunks.append({
                        "text":    (current_heading + "\n" + block).strip(),
                        "source":  source,
                    })
                current_heading = line
                current_lines   = []
            else:
                current_lines.append(line)

        # Last chunk
        block = "\n".join(current_lines).strip()
        if len(block) >= self.MIN_CHUNK:
            chunks.append({
                "text":   (current_heading + "\n" + block).strip(),
                "source": source,
            })

        return chunks

    def _split_json(self, data: dict, source: str) -> list[dict]:
        """Flatten a JSON dict into readable text chunks."""
        chunks = []

        def flatten(obj, prefix=""):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    flatten(v, f"{prefix}{k}: ")
            elif isinstance(obj, list):
                for item in obj:
                    flatten(item, prefix)
            else:
                text = f"{prefix}{obj}".strip()
                if len(text) >= self.MIN_CHUNK:
                    chunks.append({"text": text, "source": source})

        flatten(data)
        return chunks

    def _collect_chunks(self) -> list[dict]:
        """Read all files in knowledge dir and return list of text chunks."""
        all_chunks = []

        for md_file in sorted(KNOWLEDGE_DIR.glob("*.md")):
            text   = md_file.read_text(encoding="utf-8")
            chunks = self._split_markdown(text, md_file.stem)
            all_chunks.extend(chunks)
            print(f"[RAG]   {md_file.name} → {len(chunks)} chunks")

        for json_file in sorted(KNOWLEDGE_DIR.glob("*.json")):
            data   = json.loads(json_file.read_text(encoding="utf-8"))
            chunks = self._split_json(data, json_file.stem)
            all_chunks.extend(chunks)
            print(f"[RAG]   {json_file.name} → {len(chunks)} chunks")

        return all_chunks

    def _build_index(self):
        """Embed all knowledge chunks and store in ChromaDB."""
        chunks = self._collect_chunks()
        if not chunks:
            print(f"[RAG] No documents found in {KNOWLEDGE_DIR}")
            return

        texts      = [c["text"]   for c in chunks]
        sources    = [c["source"] for c in chunks]
        ids        = [f"{sources[i]}_{i}" for i in range(len(chunks))]
        embeddings = self.model.encode(texts, show_progress_bar=True).tolist()

        self.collection.add(
            documents  = texts,
            embeddings = embeddings,
            ids        = ids,
            metadatas  = [{"source": s} for s in sources],
        )
        print(f"[RAG] Indexed {len(chunks)} chunks.")

    def rebuild(self):
        """Delete and rebuild the index — call after adding new knowledge docs."""
        print("[RAG] Rebuilding index...")
        self.client.delete_collection(self.COLLECTION)
        self.collection = self.client.get_or_create_collection(
            self.COLLECTION,
            metadata={"hnsw:space": "cosine"}
        )
        self._build_index()

    # ── Retrieval ─────────────────────────────────────────────────────────────

    def retrieve(self, query: str, top_k: int = 5) -> str:
        """
        Embed the query, find the top-k most similar chunks,
        return them as a formatted string ready to inject into the prompt.
        """
        if self.collection.count() == 0:
            return ""

        q_emb    = self.model.encode([query]).tolist()
        results  = self.collection.query(
            query_embeddings = q_emb,
            n_results        = min(top_k, self.collection.count()),
        )

        docs     = results["documents"][0]
        sources  = [m["source"] for m in results["metadatas"][0]]
        distances = results.get("distances", [[]])[0]

        parts = []
        for doc, src, dist in zip(docs, sources, distances):
            score = round(1 - dist, 3)          # cosine similarity
            parts.append(f"[{src} | relevance={score}]\n{doc}")

        return "\n\n---\n\n".join(parts)

    def stats(self) -> dict:
        """Return index statistics."""
        return {
            "total_chunks": self.collection.count(),
            "knowledge_dir": str(KNOWLEDGE_DIR),
            "index_dir":     str(INDEX_DIR),
            "embed_model":   self.EMBED_MODEL,
        }
