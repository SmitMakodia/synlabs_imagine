# memory/semantic_memory.py
"""
L3: Semantic Memory — vector-indexed codebase for intelligent retrieval.

Semantic memory answers the question: "Given what the user is trying to do
RIGHT NOW, which parts of the codebase are most relevant to show the AI?"

This is fundamentally different from the other layers:
- L1 (Working) answers: "What were we just talking about?"
- L2 (Episodic) answers: "What happened earlier / what changed?"
- L3 (Semantic) answers: "Where in the code does the relevant logic live?"

Without semantic memory, every LLM call would need to include either:
a) The entire codebase (too many tokens, often exceeds context limit), or
b) No code at all (LLM has to ask, slowing down every interaction)

With semantic memory, the system retrieves the top-K most relevant code 
chunks (functions, classes, routes) using cosine similarity search against
the user's intent vector. A 50-file codebase becomes a 5-chunk retrieval.

INDEXING ARCHITECTURE:

Phase 1: File Walking
  Walk project tree → filter by extension → filter by excluded dirs

Phase 2: Chunking (splitting files into indexable units)
  Python: AST-based splitting at function/class boundaries
  JS/TS:  Regex-based splitting at function/class boundaries
  Other:  Fixed-size overlapping windows (no AST available)

  Why chunk at AST boundaries vs fixed windows?
  - Functions are the natural unit of meaning in code
  - A 500-line file might have 8 functions: splitting at function 
    boundaries gives 8 meaningful units vs 5 arbitrary 100-line windows
  - "Find where authentication is handled" → retrieves the `authenticate()`
    function, not a window that starts 40 lines before it
  
Phase 3: Hash-Based Delta Detection
  For each chunk, compute MD5(content)
  Compare against stored hashes in DB
  Only re-embed chunks whose hash has changed
  → Re-indexing a large project after changing 2 files = 2 file's worth of API calls

Phase 4: Embedding + Storage
  Batch-embed new/changed chunks via EmbeddingProvider
  Store in FAISS index + SQLite backup

RETRIEVAL ARCHITECTURE:

Given a ParsedIntent:
  1. Use intent.search_query as primary query (pre-optimized by IntentAnalyzer)
  2. Also query with any explicitly referenced file paths (exact file inclusion)
  3. Use intent.target_components to boost retrieval for component-adjacent chunks
  4. Rank results by similarity score, de-duplicate overlapping chunks
  5. Apply token budget limit — trim lowest-scoring chunks first
"""

import ast
import re
import hashlib
import os
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Set, Iterator
from datetime import datetime

from models import CodeChunk, ParsedIntent, IntentCategory
from storage.db import MemoryDatabase
from storage.vector_store import FAISSVectorStore, EmbeddingProvider
from config import MemorySystemConfig, SemanticMemoryConfig


class SemanticMemory:
    """
    L3: Vector-indexed semantic search over the project codebase.
    
    Manages full indexing pipeline (walk → chunk → embed → store) and 
    provides the retrieve() method used by the ContextBuilder.
    
    The index is lazily maintained:
    - Full index: triggered on first access or explicit call to index_project()
    - Incremental update: triggered after each AI code modification
    - The delta detection ensures re-indexing is always fast
    """

    def __init__(
        self,
        project_id: str,
        project_root: str,
        db: MemoryDatabase,
        vector_store: FAISSVectorStore,
        config: Optional[MemorySystemConfig] = None,
    ):
        self.project_id = project_id
        self.project_root = Path(project_root).resolve()
        self.db = db
        self.vector_store = vector_store
        self.config = config or MemorySystemConfig()
        self.sm_config: SemanticMemoryConfig = self.config.semantic_memory
        self.embedder: EmbeddingProvider = vector_store.embedder

        # Internal state tracking for delta detection
        # Maps file_path → set of chunk IDs currently indexed for that file
        self._indexed_files: Dict[str, Set[str]] = {}
        self._index_built: bool = False

    # ─── Indexing Pipeline ────────────────────────────────────────────────────

    def index_project(self, force_full: bool = False) -> dict:
        """
        Indexes or re-indexes the entire project codebase.
        
        This is the master indexing method. It runs the full pipeline:
        walk → chunk → delta-detect → embed → store.
        
        Args:
            force_full: If True, re-embeds ALL chunks regardless of whether 
                       they have changed. Use this after changing embedding
                       models or when you suspect index corruption.
                       Default False uses delta detection (much faster).
        
        Returns:
            Dict with indexing statistics:
            {
              "files_scanned": 42,
              "chunks_total": 187,
              "chunks_new": 23,       # Newly added chunks
              "chunks_updated": 5,    # Changed chunks re-embedded
              "chunks_deleted": 2,    # Chunks from deleted files removed
              "embedding_calls": 28,  # Actual API calls made (new + updated)
              "duration_seconds": 3.4
            }
        """
        start_time = datetime.utcnow()
        stats = {
            "files_scanned": 0,
            "chunks_total": 0,
            "chunks_new": 0,
            "chunks_updated": 0,
            "chunks_deleted": 0,
            "embedding_calls": 0,
        }

        # Load existing chunk hashes from DB for delta detection
        # {chunk_id: hash} for all chunks currently in DB
        existing_hashes: Dict[str, str] = {} if force_full else \
            self.db.get_chunk_hashes(self.project_id)

        # Track which chunk IDs we see during this indexing run
        # Any chunk ID that was in existing_hashes but NOT seen here 
        # belongs to a deleted file → must be removed from the index
        seen_chunk_ids: Set[str] = set()

        # Collect new/changed chunks for batch embedding
        chunks_to_embed: List[CodeChunk] = []

        # Walk project files
        for file_path in self._walk_project_files():
            stats["files_scanned"] += 1
            rel_path = str(file_path.relative_to(self.project_root))

            try:
                content = file_path.read_text(encoding="utf-8", errors="replace")
            except (IOError, OSError):
                continue

            # Chunk the file into semantic units
            chunks = self._chunk_file(
                content=content,
                file_path=rel_path,
                extension=file_path.suffix,
            )
            stats["chunks_total"] += len(chunks)

            for chunk in chunks:
                seen_chunk_ids.add(chunk.id)

                if force_full:
                    chunks_to_embed.append(chunk)
                    stats["chunks_new"] += 1
                else:
                    existing_hash = existing_hashes.get(chunk.id)
                    if existing_hash is None:
                        # New chunk — never seen before
                        chunks_to_embed.append(chunk)
                        stats["chunks_new"] += 1
                    elif existing_hash != chunk.chunk_hash:
                        # Changed chunk — content has been modified
                        chunks_to_embed.append(chunk)
                        stats["chunks_updated"] += 1
                    # else: chunk unchanged — skip (reuse existing embedding)

        # Detect deleted chunks: in existing_hashes but not seen this run
        deleted_chunk_ids = set(existing_hashes.keys()) - seen_chunk_ids
        for chunk_id in deleted_chunk_ids:
            self.vector_store.remove_chunk(chunk_id)
            stats["chunks_deleted"] += 1

        # Batch embed and store all new/changed chunks
        if chunks_to_embed:
            self._embed_and_store_batch(chunks_to_embed)
            stats["embedding_calls"] = len(chunks_to_embed)

        duration = (datetime.utcnow() - start_time).total_seconds()
        stats["duration_seconds"] = round(duration, 2)

        self._index_built = True

        if self.config.debug_mode:
            print(
                f"[SemanticMemory] Indexing complete: {stats['files_scanned']} files, "
                f"{stats['chunks_total']} chunks, "
                f"{stats['embedding_calls']} embeddings generated, "
                f"{stats['chunks_deleted']} deleted. "
                f"({stats['duration_seconds']}s)"
            )

        return stats

    def update_file(self, file_path: str, new_content: str) -> int:
        """
        Incrementally updates the index for a single file.
        
        Called by the MemoryManager immediately after the AI writes or
        modifies a file. This keeps the semantic index fresh without 
        requiring a full re-index of the entire project.
        
        Process:
        1. Remove all existing chunks for this file from the index
        2. Re-chunk the new content
        3. Embed new chunks and store them
        
        This is the most called indexing method during active development:
        every file change triggers it.
        
        Args:
            file_path:    Relative path of the file that changed
            new_content:  The new file content after the change
        
        Returns:
            Number of new chunks added to the index
        """
        # Step 1: Remove old chunks for this file from FAISS + DB
        self.vector_store.remove_file_chunks(file_path)
        self.db.delete_chunks_for_file(self.project_id, file_path)

        # Step 2: Re-chunk the new content
        ext = Path(file_path).suffix
        new_chunks = self._chunk_file(
            content=new_content,
            file_path=file_path,
            extension=ext,
        )

        # Step 3: Embed and store
        if new_chunks:
            self._embed_and_store_batch(new_chunks)

        return len(new_chunks)

    def remove_file(self, file_path: str) -> int:
        """
        Removes all indexed chunks for a deleted file.
        Called when the AI deletes a file from the project.
        Returns count of chunks removed.
        """
        removed = self.vector_store.remove_file_chunks(file_path)
        self.db.delete_chunks_for_file(self.project_id, file_path)
        return removed

    # ─── File Chunking ────────────────────────────────────────────────────────

    def _chunk_file(
        self,
        content: str,
        file_path: str,
        extension: str,
    ) -> List[CodeChunk]:
        """
        Splits a file into semantic chunks suitable for vector embedding.
        
        Dispatches to the appropriate chunker based on file type:
        - .py → AST-based chunking (most accurate)
        - .js/.ts/.jsx/.tsx → Regex-based chunking (good accuracy)
        - .html/.css/.md/.json/.yaml → Fixed window chunking (no AST available)
        
        All chunkers guarantee:
        1. No chunk exceeds max_chunk_tokens
        2. Each chunk has a deterministic, content-based ID
           (chunk_id = MD5(project_id + file_path + chunk_content))
           This means if the same content exists in two files, they get
           different IDs (file_path is part of hash), but moving content
           within a file doesn't break the hash unless content changes.
        3. start_line and end_line are populated for all chunks
        """
        if not content.strip():
            return []

        if extension == ".py":
            raw_chunks = self._chunk_python(content, file_path)
        elif extension in (".js", ".ts", ".jsx", ".tsx"):
            raw_chunks = self._chunk_javascript(content, file_path)
        else:
            raw_chunks = self._chunk_fixed_window(content, file_path)

        # Post-process: assign IDs and hashes, enforce size limits
        result = []
        for chunk in raw_chunks:
            # Enforce max chunk size
            if len(chunk.content) // 4 > self.sm_config.max_chunk_tokens:
                sub_chunks = self._split_large_chunk(chunk)
                result.extend(sub_chunks)
            else:
                # Assign deterministic ID and hash
                chunk.id = self._make_chunk_id(
                    self.project_id, file_path, chunk.content
                )
                chunk.chunk_hash = hashlib.md5(
                    chunk.content.encode()
                ).hexdigest()
                chunk.project_id = self.project_id
                result.append(chunk)

        return result

    def _chunk_python(self, content: str, file_path: str) -> List[CodeChunk]:
        """
        Splits a Python file at function and class boundaries using the AST.
        
        Chunking strategy:
        1. Parse the full module AST
        2. Extract all top-level function definitions, class definitions,
           and async function definitions
        3. For each class, also extract its methods as sub-chunks
           (a 400-line class should not be one chunk — its methods are 
           independently meaningful)
        4. Any module-level code not inside a function/class becomes 
           a "module_block" chunk
        5. Import blocks are combined into one "imports" chunk
        
        Falls back to fixed-window if AST parsing fails (e.g., syntax error
        in partially-written AI code — common during code generation).
        """
        try:
            tree = ast.parse(content)
        except SyntaxError:
            # AI-generated code may have syntax errors during generation
            return self._chunk_fixed_window(content, file_path)

        lines = content.splitlines()
        chunks = []

        # Track which line ranges are covered by top-level nodes
        covered_ranges: List[Tuple[int, int]] = []

        # Process top-level nodes
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                chunk = self._ast_node_to_chunk(
                    node, lines, file_path, "function"
                )
                if chunk:
                    chunks.append(chunk)
                    covered_ranges.append((node.lineno, node.end_lineno))

            elif isinstance(node, ast.ClassDef):
                # Add the class as a whole (for class-level understanding)
                class_chunk = self._ast_node_to_chunk(
                    node, lines, file_path, "class"
                )
                if class_chunk:
                    chunks.append(class_chunk)
                    covered_ranges.append((node.lineno, node.end_lineno))

                # Also add each method individually (for method-level retrieval)
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        method_chunk = self._ast_node_to_chunk(
                            child, lines, file_path, "method",
                            class_name=node.name
                        )
                        if method_chunk:
                            chunks.append(method_chunk)

        # Add module-level code (imports, globals, etc.) as its own chunk
        module_level_lines = []
        for i, line in enumerate(lines, 1):
            in_covered = any(start <= i <= end for start, end in covered_ranges)
            if not in_covered and line.strip():
                module_level_lines.append(line)

        if module_level_lines:
            module_content = "\n".join(module_level_lines[:60])  # Cap at 60 lines
            if module_content.strip():
                chunks.append(CodeChunk(
                    project_id=self.project_id,
                    file_path=file_path,
                    chunk_type="module",
                    name=f"{Path(file_path).stem}:module",
                    content=module_content,
                    start_line=1,
                    end_line=min(60, len(lines)),
                ))

        return chunks if chunks else self._chunk_fixed_window(content, file_path)

    def _ast_node_to_chunk(
        self,
        node,
        lines: List[str],
        file_path: str,
        chunk_type: str,
        class_name: str = "",
    ) -> Optional[CodeChunk]:
        """
        Converts an AST node (function/class) into a CodeChunk.
        
        Adds `surrounding_lines` lines of context above the function 
        definition (for decorators and docstring context that appear 
        before the `def` keyword but are semantically part of it).
        """
        if not hasattr(node, 'lineno') or not hasattr(node, 'end_lineno'):
            return None

        # Add surrounding lines above for decorator context
        surround = self.sm_config.surrounding_lines
        start = max(0, node.lineno - 1 - surround)
        end = node.end_lineno

        chunk_lines = lines[start:end]
        content = "\n".join(chunk_lines).strip()

        if not content:
            return None

        # Build a meaningful chunk name
        if class_name:
            name = f"{class_name}.{node.name}"
        else:
            name = node.name

        # Add async indicator
        if isinstance(node, ast.AsyncFunctionDef):
            name = f"async:{name}"

        return CodeChunk(
            project_id=self.project_id,
            file_path=file_path,
            chunk_type=chunk_type,
            name=name,
            content=content,
            start_line=node.lineno,
            end_line=node.end_lineno,
        )

    def _chunk_javascript(
        self, content: str, file_path: str
    ) -> List[CodeChunk]:
        """
        Splits JS/TS files at function and class boundaries using regex.
        
        Handles these JS/TS patterns:
        - Named function declarations: function foo() { ... }
        - Arrow function assignments:  const foo = () => { ... }
        - Async variations:            async function foo() { ... }
        - Class declarations:          class Foo { ... }
        - Method definitions inside classes
        - React functional components (special case of arrow functions)
        - Export variants:             export default function ...
        
        Limitation vs AST: Brace matching is regex-based, which breaks on
        deeply nested braces. For production, use tree-sitter-javascript.
        
        Falls back to fixed windows if < 3 pattern matches found.
        """
        chunks = []
        lines = content.splitlines()

        # Patterns for different JS/TS constructs
        patterns = [
            # Named function declarations
            (r'(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+(\w+)\s*\(',
             "function"),
            # Class declarations
            (r'(?:export\s+)?(?:default\s+)?class\s+(\w+)',
             "class"),
            # Arrow functions and const assignments (React components, etc.)
            (r'(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(',
             "function"),
            # Arrow with explicit React component pattern
            (r'(?:export\s+)?(?:const|let|var)\s+(\w+):\s*(?:React\.)?FC',
             "component"),
        ]

        found_positions = []
        for pattern, chunk_type in patterns:
            for match in re.finditer(pattern, content, re.MULTILINE):
                line_no = content[:match.start()].count('\n') + 1
                found_positions.append((line_no, match.group(1), chunk_type))

        if len(found_positions) < 2:
            # Too few recognizable structures — use fixed windows
            return self._chunk_fixed_window(content, file_path)

        # Sort by line number
        found_positions.sort(key=lambda x: x[0])

        # Create chunks between consecutive structure starts
        for i, (start_line, name, chunk_type) in enumerate(found_positions):
            if i + 1 < len(found_positions):
                end_line = found_positions[i + 1][0] - 1
            else:
                end_line = len(lines)

            chunk_lines = lines[max(0, start_line - 1):end_line]
            chunk_content = "\n".join(chunk_lines).strip()

            if chunk_content:
                chunks.append(CodeChunk(
                    project_id=self.project_id,
                    file_path=file_path,
                    chunk_type=chunk_type,
                    name=name,
                    content=chunk_content,
                    start_line=start_line,
                    end_line=end_line,
                ))

        return chunks if chunks else self._chunk_fixed_window(content, file_path)

    def _chunk_fixed_window(
        self, content: str, file_path: str
    ) -> List[CodeChunk]:
        """
        Splits a file into overlapping fixed-size windows.
        
        Used for:
        - Non-code files (HTML, CSS, JSON, YAML, Markdown)
        - Fallback when AST/regex chunking yields too few results
        
        Window parameters:
        - Size: max_chunk_tokens (approx 400 tokens = ~1600 chars)
        - Overlap: 20% of window size (80 tokens)
        
        Overlap is crucial for semantic coherence: without it, a concept
        that spans a window boundary would be split across two chunks,
        making both chunks less meaningful. With 20% overlap, every 
        boundary region appears in two chunks.
        """
        max_chars = self.sm_config.max_chunk_tokens * 4  # tokens → chars
        overlap_chars = max_chars // 5  # 20% overlap
        lines = content.splitlines()

        chunks = []
        current_start = 0  # Line index (0-based)
        chunk_num = 0

        while current_start < len(lines):
            # Build chunk until size limit is reached
            chunk_lines = []
            char_count = 0
            line_idx = current_start

            while line_idx < len(lines) and char_count < max_chars:
                chunk_lines.append(lines[line_idx])
                char_count += len(lines[line_idx]) + 1  # +1 for newline
                line_idx += 1

            if not chunk_lines:
                break

            chunk_content = "\n".join(chunk_lines).strip()
            if chunk_content:
                chunk_num += 1
                stem = Path(file_path).stem
                chunks.append(CodeChunk(
                    project_id=self.project_id,
                    file_path=file_path,
                    chunk_type="block",
                    name=f"{stem}:block{chunk_num}",
                    content=chunk_content,
                    start_line=current_start + 1,
                    end_line=line_idx,
                ))

            # Advance with overlap: move forward (window - overlap) lines
            overlap_lines = max(1, overlap_chars // 80)  # Approx chars per line
            advance = max(1, len(chunk_lines) - overlap_lines)
            current_start += advance

        return chunks

    def _split_large_chunk(self, chunk: CodeChunk) -> List[CodeChunk]:
        """
        Splits a chunk that exceeds max_chunk_tokens into smaller sub-chunks.
        
        This handles edge cases like a 600-line function that can't be split
        at AST boundaries (it IS the boundary). We fall back to line-based
        splitting while preserving the chunk's metadata for readability.
        """
        lines = chunk.content.splitlines()
        max_lines = self.sm_config.max_chunk_tokens * 4 // 80  # Approx lines
        sub_chunks = []
        part = 0

        for start_idx in range(0, len(lines), max_lines):
            part += 1
            part_lines = lines[start_idx:start_idx + max_lines]
            part_content = "\n".join(part_lines).strip()
            if part_content:
                sub_chunk = CodeChunk(
                    id=self._make_chunk_id(
                        self.project_id,
                        chunk.file_path,
                        part_content
                    ),
                    project_id=self.project_id,
                    file_path=chunk.file_path,
                    chunk_type=chunk.chunk_type,
                    name=f"{chunk.name}:part{part}",
                    content=part_content,
                    start_line=chunk.start_line + start_idx,
                    end_line=chunk.start_line + start_idx + len(part_lines),
                    chunk_hash=hashlib.md5(part_content.encode()).hexdigest(),
                )
                sub_chunks.append(sub_chunk)

        return sub_chunks

    # ─── Embedding & Storage ──────────────────────────────────────────────────

    def _embed_and_store_batch(self, chunks: List[CodeChunk]) -> None:
        """
        Batch-embeds chunks and stores them in the vector store + database.
        
        Batch embedding is 3-10x faster than embedding one chunk at a time
        because embedding models process matrices more efficiently than 
        individual vectors (GPU batching, reduced API call overhead).
        
        The embedding text is richer than just the code content:
        It includes the file path, chunk type, and name as prefix context.
        
        Example embedding input:
            "Python function: authenticate in auth/login.py
             def authenticate(user, password):
                 # Verify user credentials against database
                 user_record = db.query(User).filter_by(email=user).first()
                 ..."
        
        This prefix helps the embedding model understand what kind of code
        this is and where it lives, producing better semantic vectors.
        """
        if not chunks:
            return

        # Build enriched text representations for embedding
        embed_texts = []
        for chunk in chunks:
            prefix = (
                f"{chunk.chunk_type}: {chunk.name} in {chunk.file_path}\n"
            )
            embed_texts.append(prefix + chunk.content)

        # Batch embed
        import numpy as np
        embeddings_matrix = self.embedder.embed_batch(embed_texts)

        # Prepare batch data for vector store
        batch_data = []
        for i, chunk in enumerate(chunks):
            embedding_vec = embeddings_matrix[i]
            chunk.embedding = embedding_vec.tolist()
            chunk.last_indexed = datetime.utcnow()

            metadata = {
                "file_path": chunk.file_path,
                "chunk_type": chunk.chunk_type,
                "name": chunk.name,
                "content": chunk.content,
                "start_line": chunk.start_line,
                "end_line": chunk.end_line,
            }
            batch_data.append((chunk.id, embedding_vec, metadata))

            # Persist to SQLite (backup store)
            self.db.upsert_code_chunk(chunk)

        # Batch add to FAISS
        self.vector_store.add_chunks_batch(batch_data)

    # ─── Retrieval ────────────────────────────────────────────────────────────

    def retrieve(
        self,
        intent: ParsedIntent,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None,
        token_budget: Optional[int] = None,
    ) -> List[CodeChunk]:
        """
        Retrieves the most semantically relevant code chunks for a given intent.
        
        This is the primary method called by the ContextBuilder when 
        assembling context. It runs a multi-query retrieval strategy:
        
        Query 1: intent.search_query
          The pre-optimized search query from IntentAnalyzer.
          Example: "fix sidebar close click user interaction handler"
        
        Query 2: target component names (if any)
          Each component name is queried separately to ensure we find 
          ALL relevant code for the component, not just what matched 
          the first query.
          Example: "sidebar", "navigation", "panel"
        
        Query 3: exact file inclusion (if target files specified)
          If the user explicitly mentioned specific files, those files'
          chunks are always included regardless of similarity score.
          Example: user said "in Sidebar.tsx" → include all Sidebar.tsx chunks
        
        Results from all queries are merged, de-duplicated by chunk ID,
        and ranked by max similarity score (a chunk that scored high in 
        any query is ranked high overall).
        
        Finally, the token budget is applied: we keep adding chunks 
        (highest score first) until the budget would be exceeded.
        
        Args:
            intent:             The ParsedIntent from IntentAnalyzer
            top_k:              Override config top_k
            similarity_threshold: Override config threshold
            token_budget:       Max tokens to spend on retrieved chunks
        
        Returns:
            List of CodeChunk objects, sorted by relevance (best first),
            trimmed to fit within token_budget.
        """
        if not self._index_built:
            # Auto-index on first retrieval if not done explicitly
            self.index_project()

        k = top_k or self.sm_config.top_k_retrieval
        threshold = similarity_threshold or self.sm_config.similarity_threshold
        budget = token_budget or self.config.token_budgets.semantic_chunks

        # Results accumulator: chunk_id → (CodeChunk, max_similarity_score)
        merged: Dict[str, Tuple[CodeChunk, float]] = {}

        # ── Query 1: Main intent search query ──────────────────────────────
        if intent.search_query:
            results = self.vector_store.search_by_text(
                intent.search_query,
                top_k=k,
                similarity_threshold=threshold,
            )
            for r in results:
                self._merge_result(r, merged)

        # ── Query 2: Component-based queries ───────────────────────────────
        # Each component gets its own query to avoid the "one query for all"
        # problem where a multi-topic query produces mediocre results for each
        for component in intent.target_components[:3]:
            results = self.vector_store.search_by_text(
                component,
                top_k=max(3, k // 2),
                similarity_threshold=threshold - 0.05,  # Slightly lower bar
            )
            for r in results:
                self._merge_result(r, merged)

        # ── Query 3: Explicit file inclusions ──────────────────────────────
        # Files the user explicitly named are always included in full
        for file_path in intent.target_files[:3]:
            file_chunks = self.db.get_chunks_for_file(
                self.project_id, file_path
            )
            for chunk in file_chunks[:5]:  # Cap per-file inclusion at 5 chunks
                if chunk.id not in merged:
                    merged[chunk.id] = (chunk, 1.0)  # Max score for explicit ref

        # ── Sort and apply token budget ────────────────────────────────────
        sorted_chunks = sorted(
            merged.values(),
            key=lambda x: x[1],
            reverse=True  # Highest similarity first
        )

        result_chunks = []
        used_tokens = 0

        for chunk, score in sorted_chunks:
            chunk_tokens = len(chunk.content) // 4
            if used_tokens + chunk_tokens > budget:
                # This chunk would exceed budget — skip it and try smaller ones
                continue
            result_chunks.append(chunk)
            used_tokens += chunk_tokens

        return result_chunks

    def _merge_result(
        self,
        result: dict,
        merged: Dict[str, Tuple[CodeChunk, float]],
    ) -> None:
        """
        Merges a vector search result into the accumulated results dict.
        
        Uses the higher similarity score if the chunk was already found
        by a previous query. This ensures multi-query retrieval correctly
        boosts chunks that are relevant to multiple aspects of the intent.
        """
        chunk_id = result.get("chunk_id")
        if not chunk_id:
            return

        score = result.get("similarity_score", 0.0)

        if chunk_id in merged:
            existing_chunk, existing_score = merged[chunk_id]
            if score > existing_score:
                merged[chunk_id] = (existing_chunk, score)
        else:
            # Reconstruct CodeChunk from metadata
            chunk = CodeChunk(
                id=chunk_id,
                project_id=self.project_id,
                file_path=result.get("file_path", ""),
                chunk_type=result.get("chunk_type", "block"),
                name=result.get("name", ""),
                content=result.get("content", ""),
                start_line=result.get("start_line", 0),
                end_line=result.get("end_line", 0),
            )
            merged[chunk_id] = (chunk, score)

    # ─── Utilities ────────────────────────────────────────────────────────────

    def _walk_project_files(self) -> Iterator[Path]:
        """Yields all trackable files in the project tree."""
        excluded = set(self.sm_config.excluded_dirs)
        tracked_exts = set(self.sm_config.indexed_extensions)

        for dirpath, dirnames, filenames in os.walk(self.project_root):
            dirnames[:] = [
                d for d in dirnames
                if d not in excluded and not d.startswith(".")
            ]
            for filename in filenames:
                fp = Path(dirpath) / filename
                if fp.suffix in tracked_exts:
                    yield fp

    @staticmethod
    def _make_chunk_id(project_id: str, file_path: str, content: str) -> str:
        """
        Generates a deterministic, content-based chunk ID.
        
        The ID is based on project_id + file_path + content hash.
        This means:
        - The same content in the same file always gets the same ID
          (delta detection can skip re-embedding unchanged chunks)
        - Moving a function to a different file changes its ID
          (correct: it's semantically in a new context)
        - Renaming a function changes its ID
          (correct: its content changed)
        """
        key = f"{project_id}:{file_path}:{hashlib.md5(content.encode()).hexdigest()}"
        return hashlib.md5(key.encode()).hexdigest()

    def get_index_stats(self) -> dict:
        """Returns statistics about the current semantic index."""
        vs_stats = self.vector_store.get_stats()
        return {
            "index_built": self._index_built,
            **vs_stats,
        }
