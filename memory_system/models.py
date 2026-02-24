# models.py
"""
Core data models for the memory management system.

Design principles:
- Every model is a dataclass for clean instantiation and type safety
- All models have a .to_dict() method for serialization to SQLite/JSON
- Enums are used for any field with a fixed set of values
- IDs are UUIDs (string) — never auto-increment integers, so data 
  can be merged across databases or exported
"""

from __future__ import annotations
import uuid
import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Dict, Optional, Any


# ─── Enums ────────────────────────────────────────────────────────────────────

class ChangeType(Enum):
    """Type of filesystem change an AI action produced."""
    CREATE = "create"    # New file was created
    MODIFY = "modify"    # Existing file was changed
    DELETE = "delete"    # File was removed
    RENAME = "rename"    # File was moved/renamed


class IntentCategory(Enum):
    """
    High-level classification of what the user is trying to do.
    Used by the IntentAnalyzer to select the right retrieval strategy.
    
    - ADD_FEATURE:     User wants something new built
    - MODIFY_EXISTING: User wants changes to something already built
    - FIX_BUG:         User wants a broken thing repaired
    - REFACTOR:        User wants code restructured without behavior change
    - EXPLAIN:         User wants to understand what exists
    - REVERT:          User wants to undo a previous change
    - QUESTION:        General question, no code change expected
    """
    ADD_FEATURE = "add_feature"
    MODIFY_EXISTING = "modify_existing"
    FIX_BUG = "fix_bug"
    REFACTOR = "refactor"
    EXPLAIN = "explain"
    REVERT = "revert"
    QUESTION = "question"
    UNKNOWN = "unknown"


class MemoryTier(Enum):
    """Which memory layer a piece of data belongs to."""
    WORKING = "working"        # L1: Full raw, hot
    EPISODIC = "episodic"      # L2: Compressed, warm
    SEMANTIC = "semantic"      # L3: Vector-indexed, cold
    PROCEDURAL = "procedural"  # L4: Rules, frozen


class RulePriority(Enum):
    """
    How critical a procedural rule is.
    CRITICAL rules are always injected and never skipped even if token
    budget is tight.
    IMPORTANT rules are injected when budget allows.
    ADVISORY rules are only injected if plenty of budget remains.
    """
    CRITICAL = 1
    IMPORTANT = 2
    ADVISORY = 3


# ─── Core Data Models ─────────────────────────────────────────────────────────

@dataclass
class ConversationTurn:
    """
    A single user→AI or AI→user message pair in the conversation.
    
    This is the atomic unit of working memory. When a turn is evicted 
    from working memory (L1), it is summarized and moved to episodic 
    memory (L2). The original content is archived but no longer injected
    into active context.
    
    Fields:
        id:                  UUID, unique across all projects and sessions
        session_id:          Groups turns within one continuous session
        project_id:          Which project this turn belongs to
        timestamp:           UTC time of creation
        role:                "user" or "assistant" 
        content:             Raw message text
        intent:              Extracted intent category (set post-creation)
        referenced_files:    Files mentioned in this turn (set post-creation)
        user_intent_text:    Free-text description of what user wanted
        token_count:         Approximate token count for budget tracking
        is_compressed:       True if this turn has been evicted and compressed
        compression_summary: The summary that replaced this turn in L2
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str = ""
    project_id: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    role: str = ""
    content: str = ""
    intent: Optional[IntentCategory] = None
    referenced_files: List[str] = field(default_factory=list)
    user_intent_text: Optional[str] = None
    token_count: int = 0
    is_compressed: bool = False
    compression_summary: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "project_id": self.project_id,
            "timestamp": self.timestamp.isoformat(),
            "role": self.role,
            "content": self.content,
            "intent": self.intent.value if self.intent else None,
            "referenced_files": self.referenced_files,
            "user_intent_text": self.user_intent_text,
            "token_count": self.token_count,
            "is_compressed": self.is_compressed,
            "compression_summary": self.compression_summary,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ConversationTurn":
        return cls(
            id=d["id"],
            session_id=d["session_id"],
            project_id=d["project_id"],
            timestamp=datetime.fromisoformat(d["timestamp"]),
            role=d["role"],
            content=d["content"],
            intent=IntentCategory(d["intent"]) if d.get("intent") else None,
            referenced_files=d.get("referenced_files", []),
            user_intent_text=d.get("user_intent_text"),
            token_count=d.get("token_count", 0),
            is_compressed=d.get("is_compressed", False),
            compression_summary=d.get("compression_summary"),
        )

    def to_api_message(self) -> Dict[str, str]:
        """Convert to the dict format expected by Anthropic/OpenAI APIs."""
        return {"role": self.role, "content": self.content}


@dataclass
class FileChange:
    """
    Records one atomic file modification event produced by the AI.
    
    This is the primary input to episodic memory's change log.
    Every time the AI touches a file, a FileChange is created with:
    - A unified diff (so we can show exactly what changed)
    - A human-readable description (AI-generated)
    - The user's original intent that caused this change
    
    This lets future queries like "undo the sidebar change" or 
    "what did you change in auth.py last time?" be answered accurately.
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str = ""
    session_id: str = ""
    turn_id: str = ""          # Which conversation turn caused this change
    timestamp: datetime = field(default_factory=datetime.utcnow)
    file_path: str = ""        # Relative path from project root
    change_type: ChangeType = ChangeType.MODIFY
    before_hash: Optional[str] = None    # MD5 of file before change
    after_hash: Optional[str] = None     # MD5 of file after change
    diff: Optional[str] = None           # Unified diff string
    lines_added: int = 0
    lines_removed: int = 0
    description: str = ""      # AI-generated: "Added JWT token validation"
    user_intent: Optional[str] = None    # What the user asked for

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "session_id": self.session_id,
            "turn_id": self.turn_id,
            "timestamp": self.timestamp.isoformat(),
            "file_path": self.file_path,
            "change_type": self.change_type.value,
            "before_hash": self.before_hash,
            "after_hash": self.after_hash,
            "diff": self.diff,
            "lines_added": self.lines_added,
            "lines_removed": self.lines_removed,
            "description": self.description,
            "user_intent": self.user_intent,
        }

    @classmethod
    def from_dict(cls, d: Dict) -> "FileChange":
        return cls(
            id=d["id"], project_id=d["project_id"], session_id=d["session_id"],
            turn_id=d.get("turn_id", ""), 
            timestamp=datetime.fromisoformat(d["timestamp"]),
            file_path=d["file_path"],
            change_type=ChangeType(d["change_type"]),
            before_hash=d.get("before_hash"), after_hash=d.get("after_hash"),
            diff=d.get("diff"), lines_added=d.get("lines_added", 0),
            lines_removed=d.get("lines_removed", 0),
            description=d.get("description", ""), user_intent=d.get("user_intent"),
        )

    def format_for_context(self) -> str:
        """
        Returns a compact, human-readable change summary for injection 
        into the LLM context. This is what gets put in the 'Recent Changes'
        section of the assembled context.
        """
        lines = [
            f"[{self.change_type.value.upper()}] {self.file_path}",
            f"  When: {self.timestamp.strftime('%Y-%m-%d %H:%M')} UTC",
            f"  What: {self.description}",
            f"  Why: {self.user_intent or 'not recorded'}",
        ]
        if self.lines_added or self.lines_removed:
            lines.append(
                f"  Diff: +{self.lines_added} lines / -{self.lines_removed} lines"
            )
        return "\n".join(lines)


@dataclass
class CodeChunk:
    """
    A semantic unit of code extracted from a project file.
    
    Files are split into CodeChunks for vector embedding and semantic 
    retrieval. Each chunk is a logical unit: a function, class, route 
    handler, or standalone block.
    
    The embedding field stores the vector representation (list of floats)
    used for cosine similarity search during context retrieval.
    
    chunk_hash is used by the Merkle-style change detector: if a chunk's 
    hash changes, it is re-embedded. If it hasn't changed, the stored 
    embedding is reused. This makes re-indexing fast even for large codebases.
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str = ""
    file_path: str = ""
    chunk_type: str = ""    # "function", "class", "method", "block", "module"
    name: str = ""          # Function/class name if available, else file:line
    content: str = ""       # Actual code text
    start_line: int = 0
    end_line: int = 0
    chunk_hash: str = ""    # MD5 of content — for change detection
    embedding: Optional[List[float]] = None
    last_indexed: datetime = field(default_factory=datetime.utcnow)
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "file_path": self.file_path,
            "chunk_type": self.chunk_type,
            "name": self.name,
            "content": self.content,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "chunk_hash": self.chunk_hash,
            "embedding": self.embedding,
            "last_indexed": self.last_indexed.isoformat(),
            "metadata": self.metadata,
        }

    def format_for_context(self) -> str:
        """Returns the chunk formatted for injection into LLM context."""
        header = f"# File: {self.file_path} | {self.chunk_type}: {self.name} (lines {self.start_line}-{self.end_line})"
        return f"{header}\n```\n{self.content}\n```"


@dataclass
class ProjectRule:
    """
    A persistent instruction, convention, or architectural decision 
    that should always be provided to the LLM before any code task.
    
    Rules can be:
    - Manually written by the developer (e.g., "always use async/await")
    - Auto-extracted by the system from conversation (e.g., "user chose 
      PostgreSQL over MySQL in session 3")
    
    The priority field controls injection order and eviction priority.
    CRITICAL rules are NEVER evicted from context regardless of token 
    budget pressure.
    
    category helps the ContextBuilder organize rules in the system prompt:
    - "architecture":  High-level design decisions
    - "convention":    Code style and naming rules
    - "constraint":    Things the AI must NOT do
    - "technology":    Stack choices (DB, framework, language)
    - "decision":      One-time choices made during development
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str = ""
    category: str = "convention"
    title: str = ""
    content: str = ""
    priority: RulePriority = RulePriority.IMPORTANT
    active: bool = True
    created_at: datetime = field(default_factory=datetime.utcnow)
    auto_generated: bool = False
    source_turn_id: Optional[str] = None    # Which turn triggered auto-creation

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "category": self.category,
            "title": self.title,
            "content": self.content,
            "priority": self.priority.value,
            "active": self.active,
            "created_at": self.created_at.isoformat(),
            "auto_generated": self.auto_generated,
            "source_turn_id": self.source_turn_id,
        }

    def format_for_context(self) -> str:
        return f"[{self.category.upper()}] {self.title}: {self.content}"


@dataclass
class EpisodicSummary:
    """
    A compressed representation of a batch of ConversationTurns 
    that have been evicted from working memory (L1).
    
    Instead of losing those turns entirely, the Compressor uses an 
    LLM to produce a dense, factual summary of what was decided/built
    in that batch. That summary is stored here and injected into 
    context as part of episodic memory (L2).
    
    This is the core mechanism that allows the system to "remember" 
    what happened earlier in a long session without overflowing the 
    context window.
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str = ""
    session_id: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    summary_text: str = ""          # The compressed narrative
    turn_ids_covered: List[str] = field(default_factory=list)   # Which turns this covers
    files_touched: List[str] = field(default_factory=list)       # Which files were changed
    decisions_made: List[str] = field(default_factory=list)      # Key decisions extracted
    token_count: int = 0            # Token count of this summary

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "session_id": self.session_id,
            "timestamp": self.timestamp.isoformat(),
            "summary_text": self.summary_text,
            "turn_ids_covered": self.turn_ids_covered,
            "files_touched": self.files_touched,
            "decisions_made": self.decisions_made,
            "token_count": self.token_count,
        }


@dataclass
class ParsedIntent:
    """
    The output of the IntentAnalyzer for a given user prompt.
    
    This is used by the ContextBuilder to decide WHICH memory layers 
    to query and how aggressively to search each one.
    
    For example:
    - FIX_BUG intent → search semantic memory hard for relevant code
    - REVERT intent → search episodic change log for past file changes
    - ADD_FEATURE intent → read procedural rules first, then semantic context
    - MODIFY_EXISTING intent → both semantic search + recent change log
    """
    intent_category: IntentCategory = IntentCategory.UNKNOWN
    confidence: float = 0.0          # 0.0–1.0 how confident we are in the category
    target_files: List[str] = field(default_factory=list)     # Files user mentioned
    target_components: List[str] = field(default_factory=list) # Components mentioned
    action_keywords: List[str] = field(default_factory=list)  # "add", "remove", "fix"
    raw_prompt: str = ""
    search_query: str = ""           # Optimized query for semantic memory search


@dataclass
class AssembledContext:
    """
    The final assembled context object ready for LLM consumption.
    
    The ContextBuilder produces this after querying all 4 memory layers,
    applying token budgets, ranking by relevance, and formatting.
    
    to_api_messages() converts this into the list-of-dicts format that
    Anthropic and OpenAI APIs expect.
    """
    system_prompt: str = ""
    injected_rules: List[ProjectRule] = field(default_factory=list)
    recent_changes_text: str = ""
    episodic_summaries_text: str = ""
    semantic_chunks: List[CodeChunk] = field(default_factory=list)
    working_memory_turns: List[ConversationTurn] = field(default_factory=list)
    total_token_estimate: int = 0
    assembly_metadata: Dict = field(default_factory=dict)  # Debug info

    def to_api_messages(self) -> List[Dict[str, str]]:
        """
        Converts this assembled context to the messages array format used
        by Anthropic (claude) and OpenAI APIs.
        
        The structure is:
        1. A synthetic "user" message containing all background context
           (episodic summaries, recent changes, relevant code chunks)
        2. A synthetic "assistant" acknowledgment 
        3. The actual working memory turns (in chronological order)
        
        This structure ensures the LLM sees the background context before 
        the conversation, treating it as established shared knowledge.
        """
        messages = []
        
        # Build the background context block
        context_sections = []
        
        if self.episodic_summaries_text:
            context_sections.append(
                "## HISTORY SUMMARY (Earlier in this session)\n"
                + self.episodic_summaries_text
            )
        
        if self.recent_changes_text:
            context_sections.append(
                "## RECENT FILE CHANGES\n" + self.recent_changes_text
            )
        
        if self.semantic_chunks:
            chunks_text = "\n\n".join(c.format_for_context() 
                                      for c in self.semantic_chunks)
            context_sections.append(
                "## RELEVANT CODE CONTEXT\n" + chunks_text
            )

        if context_sections:
            messages.append({
                "role": "user",
                "content": (
                    "Here is the current project context to inform your work:\n\n"
                    + "\n\n---\n\n".join(context_sections)
                )
            })
            messages.append({
                "role": "assistant",
                "content": (
                    "I have reviewed the project context including history, "
                    "recent changes, and relevant code. I understand the current "
                    "state of the project and am ready to proceed."
                )
            })

        # Append actual working memory conversation turns
        for turn in self.working_memory_turns:
            messages.append(turn.to_api_message())

        return messages
