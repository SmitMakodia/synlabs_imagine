# storage/vector_store.py
"""
FAISS-backed vector storage for semantic codebase search (L3 Memory).

Architecture:
- FAISSVectorStore: Main class managing the index, metadata, and persistence
- EmbeddingProvider: Handles embedding generation via API or local model
- The FAISS index lives in memory at runtime and is persisted to disk as 
  a binary .index file after every write operation
- Metadata (chunk IDs, file paths, names) is stored in a parallel JSON 
  file since FAISS itself only stores raw vectors, not metadata

Why FAISS over ChromaDB/Pinecone for this POC:
- Zero external services required — runs fully offline
- Extremely fast for up to ~100k vectors (more than enough for any single project)
- The FlatIP (inner product) index with normalized vectors gives exact 
  cosine similarity, not approximate — accuracy matters here
- Easily swappable: the interface is generic, so swapping to ChromaDB 
  requires only changing FAISSVectorStore, nothing else

Embedding dimensions:
- OpenAI text-embedding-3-small: 1536 dims
- OpenAI text-embedding-3-large: 3072 dims
- Anthropic: uses Voyage AI embeddings (voyage-code-2): 1536 dims
- SentenceTransformers all-MiniLM-L6-v2: 384 dims (free, local)
- Default in this POC: 384 dims for zero-cost local embedding
"""

import os
import json
import numpy as np
from pathlib import Path
from typing import List, Tuple, Dict, Optional, Any
from datetime import datetime
import hashlib


# ─── Try importing FAISS, fall back to pure-numpy cosine search ──────────────
# This makes the POC work even if faiss-cpu is not installed.
# In production, always use FAISS — numpy fallback is 1000x slower.
try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False
    print("[VectorStore] WARNING: faiss-cpu not installed. "
          "Falling back to numpy cosine search (slow for large codebases).")

# ─── Try importing sentence-transformers for local embeddings ─────────────────
try:
    from sentence_transformers import SentenceTransformer
    ST_AVAILABLE = True
except ImportError:
    ST_AVAILABLE = False


class EmbeddingProvider:
    """
    Generates vector embeddings for text.
    
    This class is a thin abstraction over whichever embedding model you use.
    The default uses sentence-transformers locally (free, no API calls).
    You can swap to OpenAI or Voyage embeddings by changing the provider string.
    
    The embed() method always returns a normalized L2 unit vector so that
    inner product == cosine similarity. This is required for FAISS FlatIP 
    to behave as a cosine similarity index.
    
    Args:
        provider:   "local" (SentenceTransformer) | "openai" | "voyage"
        model_name: Model identifier for the chosen provider
        api_key:    API key (only needed for openai/voyage)
        dimension:  Vector dimension (must match model output dimension)
    """

    PROVIDER_DIMENSIONS = {
        "local": 384,           # all-MiniLM-L6-v2
        "openai-small": 1536,   # text-embedding-3-small
        "openai-large": 3072,   # text-embedding-3-large
        "voyage": 1536,         # voyage-code-2 (best for code)
    }

    def __init__(
        self,
        provider: str = "local",
        model_name: str = "all-MiniLM-L6-v2",
        api_key: Optional[str] = None,
        dimension: Optional[int] = None,
    ):
        self.provider = provider
        self.model_name = model_name
        self.api_key = api_key
        self.dimension = dimension or self.PROVIDER_DIMENSIONS.get(provider, 384)
        self._model = None  # Lazy-loaded on first call
        self._call_count = 0
        self._cache: Dict[str, List[float]] = {}  # Simple in-memory cache

    def _load_model(self):
        """Lazy-loads the embedding model on first use."""
        if self.provider == "local":
            if not ST_AVAILABLE:
                raise ImportError(
                    "sentence-transformers not installed. "
                    "Run: pip install sentence-transformers"
                )
            self._model = SentenceTransformer(self.model_name)
        elif self.provider in ("openai-small", "openai-large"):
            try:
                from openai import OpenAI
                self._model = OpenAI(api_key=self.api_key)
            except ImportError:
                raise ImportError("openai package not installed. Run: pip install openai")
        elif self.provider == "voyage":
            try:
                import anthropic
                # Voyage embeddings are accessed via the Anthropic SDK
                self._model = anthropic.Anthropic(api_key=self.api_key)
            except ImportError:
                raise ImportError("anthropic package required for voyage embeddings.")

    def embed(self, text: str) -> np.ndarray:
        """
        Embeds a single text string into a normalized L2 unit vector.
        
        Caches results by MD5 hash of input text to avoid re-embedding 
        identical content (crucial for re-indexing workflows where most 
        chunks haven't changed).
        
        Returns:
            numpy array of shape (dimension,) with dtype float32
        """
        # Cache check — avoid re-computing embeddings for identical text
        text_hash = hashlib.md5(text.encode()).hexdigest()
        if text_hash in self._cache:
            return np.array(self._cache[text_hash], dtype=np.float32)

        if self._model is None:
            self._load_model()

        if self.provider == "local":
            # SentenceTransformer returns normalized embeddings by default
            vec = self._model.encode(
                text,
                normalize_embeddings=True,  # L2 normalization built-in
                show_progress_bar=False
            ).astype(np.float32)

        elif self.provider in ("openai-small", "openai-large"):
            model_id = (
                "text-embedding-3-small" 
                if self.provider == "openai-small" 
                else "text-embedding-3-large"
            )
            response = self._model.embeddings.create(input=text, model=model_id)
            vec = np.array(response.data[0].embedding, dtype=np.float32)
            # OpenAI embeddings are already normalized, but normalize anyway
            vec = self._normalize(vec)

        elif self.provider == "voyage":
            import voyageai
            vo = voyageai.Client(api_key=self.api_key)
            result = vo.embed([text], model="voyage-code-2")
            vec = np.array(result.embeddings[0], dtype=np.float32)
            vec = self._normalize(vec)
        else:
            raise ValueError(f"Unknown embedding provider: {self.provider}")

        self._cache[text_hash] = vec.tolist()
        self._call_count += 1
        return vec

    def embed_batch(self, texts: List[str]) -> np.ndarray:
        """
        Embeds a batch of texts at once.
        More efficient than calling embed() in a loop because
        most embedding APIs and local models support batched inference.
        
        Returns:
            numpy array of shape (len(texts), dimension) with dtype float32
        """
        if self._model is None:
            self._load_model()

        if self.provider == "local":
            vecs = self._model.encode(
                texts,
                normalize_embeddings=True,
                batch_size=32,
                show_progress_bar=False
            ).astype(np.float32)
            return vecs

        # For API providers, batch where possible but fall back to loop
        return np.array(
            [self.embed(text) for text in texts], dtype=np.float32
        )

    @staticmethod
    def _normalize(vec: np.ndarray) -> np.ndarray:
        """L2-normalize a vector to unit length."""
        norm = np.linalg.norm(vec)
        if norm == 0:
            return vec
        return vec / norm


class FAISSVectorStore:
    """
    FAISS-based vector index for semantic code chunk retrieval.
    
    Storage layout on disk:
        data_dir/
        ├── chunks.index      # FAISS binary index file
        └── chunks_meta.json  # Parallel metadata for each vector
    
    The metadata file maps vector positions (FAISS integer IDs) to chunk IDs,
    file paths, names, and content. Since FAISS stores only vectors,
    all other data about a chunk lives in this metadata file.
    
    Thread safety:
    - Read operations (search) are safe to call concurrently
    - Write operations (add, delete, rebuild) should not be called 
      concurrently. In production, add a threading.Lock().
    
    Usage:
        store = FAISSVectorStore(data_dir=".memory_store", dimension=384)
        store.add_chunk(chunk_id, embedding, metadata)
        results = store.search(query_embedding, top_k=5)
    """

    INDEX_FILE = "chunks.index"
    META_FILE = "chunks_meta.json"

    def __init__(
        self,
        data_dir: str = ".memory_store",
        dimension: int = 384,
        embedding_provider: Optional[EmbeddingProvider] = None,
    ):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.dimension = dimension
        self.embedder = embedding_provider or EmbeddingProvider()

        # metadata[faiss_int_id] = {chunk_id, file_path, name, content, ...}
        self._metadata: Dict[int, Dict[str, Any]] = {}
        # reverse lookup: chunk_id → faiss_int_id
        self._chunk_id_to_faiss_id: Dict[str, int] = {}
        # next available FAISS integer ID (FAISS uses int64 IDs)
        self._next_id: int = 0

        self._index = None
        self._load_or_create_index()

    # ─── Index Initialization ─────────────────────────────────────────────────

    def _load_or_create_index(self) -> None:
        """
        Loads existing index from disk, or creates a new empty one.
        
        Index type: IndexFlatIP (Flat Inner Product)
        - "Flat": exhaustive search (no approximation) — exact results
        - "IP": inner product metric
        - With L2-normalized vectors, inner product == cosine similarity
        - For projects up to ~100k chunks, flat search is fast enough
        
        For very large codebases (monorepos), swap to IndexHNSWFlat or 
        IndexIVFFlat for approximate-but-fast search.
        """
        index_path = self.data_dir / self.INDEX_FILE
        meta_path = self.data_dir / self.META_FILE

        if index_path.exists() and meta_path.exists():
            # Load existing index
            if FAISS_AVAILABLE:
                self._index = faiss.read_index(str(index_path))
            # Load metadata
            with open(meta_path, "r") as f:
                raw = json.load(f)
            # JSON keys are strings, FAISS IDs are ints — convert
            self._metadata = {int(k): v for k, v in raw.get("metadata", {}).items()}
            self._chunk_id_to_faiss_id = raw.get("chunk_id_map", {})
            self._next_id = raw.get("next_id", 0)
        else:
            # Create fresh index
            if FAISS_AVAILABLE:
                self._index = faiss.IndexFlatIP(self.dimension)
            self._metadata = {}
            self._chunk_id_to_faiss_id = {}
            self._next_id = 0

    def _save_to_disk(self) -> None:
        """Persists the current index and metadata to disk."""
        index_path = self.data_dir / self.INDEX_FILE
        meta_path = self.data_dir / self.META_FILE

        if FAISS_AVAILABLE and self._index is not None:
            faiss.write_index(self._index, str(index_path))

        with open(meta_path, "w") as f:
            json.dump({
                "metadata": self._metadata,
                "chunk_id_map": self._chunk_id_to_faiss_id,
                "next_id": self._next_id,
            }, f, indent=2)

    # ─── Write Operations ─────────────────────────────────────────────────────

    def add_chunk(
        self,
        chunk_id: str,
        embedding: np.ndarray,
        metadata: Dict[str, Any],
    ) -> None:
        """
        Adds a single code chunk's embedding to the index.
        
        If a chunk with the same chunk_id already exists, it is first 
        removed (FAISS doesn't support in-place update). This handles
        the "re-index changed file" case cleanly.
        
        Args:
            chunk_id:  Unique identifier for this chunk (from CodeChunk.id)
            embedding: L2-normalized float32 array of shape (dimension,)
            metadata:  Dict with at minimum: file_path, name, content, chunk_type
        """
        # Remove existing entry if updating
        if chunk_id in self._chunk_id_to_faiss_id:
            self.remove_chunk(chunk_id)

        faiss_id = self._next_id
        self._next_id += 1

        # Store metadata keyed by FAISS integer ID
        self._metadata[faiss_id] = {
            "chunk_id": chunk_id,
            "faiss_id": faiss_id,
            "added_at": datetime.utcnow().isoformat(),
            **metadata
        }
        self._chunk_id_to_faiss_id[chunk_id] = faiss_id

        # Add to FAISS index
        vec = embedding.reshape(1, -1).astype(np.float32)
        if FAISS_AVAILABLE:
            self._index.add_with_ids(
                vec,
                np.array([faiss_id], dtype=np.int64)
            )
        else:
            # Numpy fallback: store embeddings directly in metadata
            self._metadata[faiss_id]["_embedding"] = embedding.tolist()

        self._save_to_disk()

    def add_chunks_batch(
        self,
        chunks: List[Tuple[str, np.ndarray, Dict[str, Any]]]
    ) -> None:
        """
        Adds multiple chunks in a single batch write.
        Much faster than calling add_chunk() in a loop because FAISS 
        batch adds avoid repeated index rebuilding.
        
        Args:
            chunks: List of (chunk_id, embedding, metadata) tuples
        """
        # Remove any existing chunks that are being updated
        for chunk_id, _, _ in chunks:
            if chunk_id in self._chunk_id_to_faiss_id:
                self.remove_chunk(chunk_id, save=False)

        faiss_ids = []
        embeddings = []
        for chunk_id, embedding, metadata in chunks:
            faiss_id = self._next_id
            self._next_id += 1
            self._metadata[faiss_id] = {
                "chunk_id": chunk_id,
                "faiss_id": faiss_id,
                "added_at": datetime.utcnow().isoformat(),
                **metadata
            }
            self._chunk_id_to_faiss_id[chunk_id] = faiss_id
            faiss_ids.append(faiss_id)
            embeddings.append(embedding)

        if embeddings:
            vecs = np.array(embeddings, dtype=np.float32)
            ids = np.array(faiss_ids, dtype=np.int64)
            if FAISS_AVAILABLE:
                self._index.add_with_ids(vecs, ids)
            else:
                for i, faiss_id in enumerate(faiss_ids):
                    self._metadata[faiss_id]["_embedding"] = vecs[i].tolist()

        self._save_to_disk()

    def remove_chunk(self, chunk_id: str, save: bool = True) -> None:
        """
        Removes a chunk from the index by its chunk_id.
        
        FAISS IndexFlatIP doesn't support deletion natively. To remove an 
        entry, we rebuild the index without that vector. This is O(n) but 
        acceptable for project-sized codebases (<100k chunks).
        
        For production at scale, use IndexIDMap2 with faiss.remove_ids().
        """
        if chunk_id not in self._chunk_id_to_faiss_id:
            return

        faiss_id = self._chunk_id_to_faiss_id.pop(chunk_id)
        self._metadata.pop(faiss_id, None)

        if FAISS_AVAILABLE:
            # Rebuild index without the removed vector
            # Collect all remaining vectors
            remaining_ids = list(self._chunk_id_to_faiss_id.values())
            if remaining_ids:
                # Reconstruct vectors for remaining entries
                vecs = self._index.reconstruct_batch(
                    np.array(remaining_ids, dtype=np.int64)
                )
                # Create fresh index
                new_index = faiss.IndexFlatIP(self.dimension)
                new_index.add_with_ids(
                    vecs.astype(np.float32),
                    np.array(remaining_ids, dtype=np.int64)
                )
                self._index = new_index
            else:
                # No chunks remain, reset entirely
                self._index = faiss.IndexFlatIP(self.dimension)

        if save:
            self._save_to_disk()

    def remove_file_chunks(self, file_path: str) -> int:
        """
        Removes all chunks belonging to a specific file.
        Returns count of removed chunks.
        Called when a file is deleted from the project.
        """
        to_remove = [
            cid for cid, meta in self._metadata.items()
            if self._metadata.get(cid, {}).get("file_path") == file_path
        ]
        chunk_ids_to_remove = [
            self._metadata[fid]["chunk_id"]
            for fid in to_remove
            if "chunk_id" in self._metadata.get(fid, {})
        ]
        for chunk_id in chunk_ids_to_remove:
            self.remove_chunk(chunk_id, save=False)
        if chunk_ids_to_remove:
            self._save_to_disk()
        return len(chunk_ids_to_remove)

    # ─── Search Operations ────────────────────────────────────────────────────

    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 6,
        similarity_threshold: float = 0.30,
        filter_file_path: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Searches for the top_k most semantically similar chunks.
        
        Process:
        1. Query embedding is L2-normalized (in case caller didn't normalize)
        2. FAISS searches for top_k nearest neighbors by inner product
        3. Results below similarity_threshold are filtered out
        4. Each result is enriched with its full metadata
        
        Args:
            query_embedding:       The query vector (will be auto-normalized)
            top_k:                 Max number of results to return
            similarity_threshold:  Min cosine similarity to include (0.0-1.0)
            filter_file_path:      If set, only return chunks from this file
        
        Returns:
            List of dicts, each containing chunk metadata + similarity score.
            Sorted by similarity descending (most relevant first).
        """
        if self._next_id == 0:
            return []  # Empty index

        # Normalize query vector
        query_vec = query_embedding.copy().astype(np.float32)
        norm = np.linalg.norm(query_vec)
        if norm > 0:
            query_vec = query_vec / norm
        query_vec = query_vec.reshape(1, -1)

        # Search more than top_k initially to account for filtering
        search_k = min(top_k * 3, self._next_id)

        if FAISS_AVAILABLE:
            scores, faiss_ids = self._index.search(query_vec, search_k)
            scores = scores[0].tolist()
            faiss_ids = faiss_ids[0].tolist()
        else:
            # Pure numpy cosine similarity fallback
            scores, faiss_ids = self._numpy_search(query_vec[0], search_k)

        results = []
        for score, faiss_id in zip(scores, faiss_ids):
            if faiss_id == -1:
                continue  # FAISS returns -1 for empty slots
            if score < similarity_threshold:
                continue
            meta = self._metadata.get(int(faiss_id))
            if meta is None:
                continue
            if filter_file_path and meta.get("file_path") != filter_file_path:
                continue
            results.append({**meta, "similarity_score": float(score)})
            if len(results) >= top_k:
                break

        # Sort by similarity score descending
        results.sort(key=lambda x: x["similarity_score"], reverse=True)
        return results

    def _numpy_search(
        self,
        query_vec: np.ndarray,
        top_k: int
    ) -> Tuple[List[float], List[int]]:
        """
        Pure numpy fallback for when FAISS is not available.
        O(n) exhaustive search — slow for large indexes but functionally correct.
        """
        if not self._metadata:
            return [], []

        faiss_ids = []
        embeddings = []
        for fid, meta in self._metadata.items():
            emb = meta.get("_embedding")
            if emb is not None:
                faiss_ids.append(fid)
                embeddings.append(emb)

        if not embeddings:
            return [], []

        matrix = np.array(embeddings, dtype=np.float32)
        # Cosine similarity = dot product of normalized vectors
        sims = matrix @ query_vec
        top_indices = np.argsort(sims)[::-1][:top_k]
        return (
            [float(sims[i]) for i in top_indices],
            [faiss_ids[i] for i in top_indices]
        )

    def search_by_text(
        self,
        query_text: str,
        top_k: int = 6,
        similarity_threshold: float = 0.30,
    ) -> List[Dict[str, Any]]:
        """
        Convenience method: embeds the query text then searches.
        This is what the ContextBuilder calls when given a user intent string.
        """
        query_embedding = self.embedder.embed(query_text)
        return self.search(query_embedding, top_k, similarity_threshold)

    # ─── Utility ──────────────────────────────────────────────────────────────

    def get_stats(self) -> Dict[str, Any]:
        return {
            "total_vectors": self._next_id,
            "active_chunks": len(self._chunk_id_to_faiss_id),
            "dimension": self.dimension,
            "faiss_available": FAISS_AVAILABLE,
            "index_size_on_disk": self._get_index_size_bytes(),
        }

    def _get_index_size_bytes(self) -> int:
        index_path = self.data_dir / self.INDEX_FILE
        return index_path.stat().st_size if index_path.exists() else 0
