# config.py
"""
Central configuration for the memory management system.
All token budgets, thresholds, and behavioral switches live here.
"""

from dataclasses import dataclass, field
from typing import Dict


@dataclass
class TokenBudgets:
    """
    Defines how many tokens each memory layer is allowed to contribute
    to the final assembled context.
    
    Total context budget = sum of all layer budgets + LLM response reserve.
    For Claude Sonnet (200k window), we use ~80k for context and reserve 
    ~120k for the generated response.
    
    These are approximate token counts (1 token ≈ 4 characters in English code).
    """
    # L4 Procedural rules are always injected first — they're small but critical
    procedural_rules: int = 2_000

    # L1 Working memory: the last N full raw conversation turns
    # This is the most important layer — keep it generous
    working_memory: int = 20_000

    # L2 Episodic memory: compressed summaries of older turns
    # Plus the recent change log (last 10 file changes)
    episodic_summary: int = 6_000
    change_log: int = 4_000

    # L3 Semantic memory: retrieved code chunks relevant to current intent
    # Only pulls what is needed — not the whole codebase
    semantic_chunks: int = 12_000

    # Reserve space for the user's current prompt + LLM output tokens
    prompt_reserve: int = 2_000

    @property
    def total_context_budget(self) -> int:
        return (
            self.procedural_rules
            + self.working_memory
            + self.episodic_summary
            + self.change_log
            + self.semantic_chunks
            + self.prompt_reserve
        )


@dataclass
class WorkingMemoryConfig:
    """
    Parameters controlling the L1 sliding window behavior.
    """
    # Maximum number of raw turns to keep in working memory before 
    # triggering compression of the oldest batch
    max_turns: int = 20

    # When eviction is triggered, compress the oldest N turns into a summary
    # and move that summary to episodic memory
    eviction_batch_size: int = 6

    # Minimum turns to always preserve fully (never compress these — they
    # represent the most immediately relevant context)
    min_preserve_turns: int = 4


@dataclass
class SemanticMemoryConfig:
    """
    Controls codebase indexing and semantic retrieval behavior.
    """
    # How many top-k semantic matches to retrieve per query
    top_k_retrieval: int = 6

    # Minimum cosine similarity score to consider a chunk relevant
    # (0.0 = anything, 1.0 = exact match)
    similarity_threshold: float = 0.35

    # Maximum token size of a single code chunk before it gets split
    max_chunk_tokens: int = 400

    # How many lines of context to add above/below a matched function
    # boundary (for readability in the injected context)
    surrounding_lines: int = 3

    # File extensions to index (all others are skipped)
    indexed_extensions: list = field(default_factory=lambda: [
        ".py", ".js", ".ts", ".jsx", ".tsx", ".html",
        ".css", ".sql", ".json", ".yaml", ".md"
    ])

    # Directories to always exclude from indexing
    excluded_dirs: list = field(default_factory=lambda: [
        ".git", "node_modules", "__pycache__", ".venv",
        "dist", "build", ".next", "venv"
    ])


@dataclass
class CompressionConfig:
    """
    Controls when and how conversation compression is triggered.
    """
    # Compression model to use (cheaper model is fine for summarization)
    compression_model: str = "claude-3-haiku-20240307"

    # Trigger compression when total working memory token count exceeds this
    token_threshold: int = 15_000

    # The level of detail to preserve in compressed summaries
    # Options: "minimal", "standard", "detailed"
    summary_detail_level: str = "standard"


@dataclass
class MemorySystemConfig:
    """Root configuration object passed to the MemoryManager."""
    token_budgets: TokenBudgets = field(default_factory=TokenBudgets)
    working_memory: WorkingMemoryConfig = field(default_factory=WorkingMemoryConfig)
    semantic_memory: SemanticMemoryConfig = field(default_factory=SemanticMemoryConfig)
    compression: CompressionConfig = field(default_factory=CompressionConfig)

    # Path where all persistent data (SQLite, FAISS index) will be stored
    data_dir: str = ".memory_store"

    # Primary LLM to use for actual code generation responses
    primary_model: str = "claude-3-5-sonnet-20241022"

    # Whether to automatically extract and save project rules from responses
    auto_extract_rules: bool = True

    # Whether to print debug information during context assembly
    debug_mode: bool = False


# ── Default global config instance (importable directly) ──────────────────
DEFAULT_CONFIG = MemorySystemConfig()
