# memory/memory_manager.py
"""
MemoryManager — Master orchestrator for the entire memory system.

This is the ONLY class that application code needs to import and use.
Everything else (WorkingMemory, EpisodicMemory, SemanticMemory, etc.) is
internal implementation detail that MemoryManager manages on your behalf.

COMPLETE USAGE PATTERN:

    # 1. Initialize once at application startup
    manager = MemoryManager.create(
        project_id="my-saas-app",
        project_name="My SaaS Application",
        project_root="/path/to/project",
        llm_api_key="sk-ant-...",
        config=MemorySystemConfig(debug_mode=True),
    )

    # 2. Start a session (one per user browser session or chat session)
    session_id = manager.start_session()

    # 3. Process each conversation turn
    while True:
        user_input = get_user_input()
        
        # Build context for the LLM
        context = manager.build_context(user_input)
        
        # Call your LLM with the assembled context
        llm_response = call_llm(
            system=context.system_prompt,
            messages=context.to_api_messages()
        )
        
        # Record both turns
        manager.record_user_turn(user_input)
        manager.record_assistant_turn(llm_response.content)
        
        # If AI modified files, record those changes
        for file_path, new_content in ai_file_changes.items():
            manager.record_file_change(
                file_path=file_path,
                new_content=new_content,
                user_intent=user_input,
            )

    # 4. End session when user closes the browser/chat
    manager.end_session()

THE ORCHESTRATION SEQUENCE per conversation turn:

    User sends prompt
        │
        ▼
    [IntentAnalyzer] Parse intent, extract files/components
        │
        ▼
    [ContextBuilder] Query all 4 memory layers, assemble context
        │
        ▼
    [LLM API call] Primary model generates response
        │
        ▼
    [WorkingMemory] Record user turn + assistant turn
        │
        ▼
    [ChangeTracker] Detect file changes (snapshot diff)
        │
        ▼  (for each changed file)
    [EpisodicMemory] Record FileChange to change log
    [SemanticMemory] Re-index changed file incrementally
        │
        ▼
    [ProceduralMemory] Auto-extract rules from response
        │
        ▼
    [WorkingMemory] Check eviction conditions → compress if needed
        │   (evicted turns → EpisodicMemory summaries)
        ▼
    Ready for next turn
"""

import uuid
import os
from pathlib import Path
from typing import Optional, List, Dict, Tuple, Any
from datetime import datetime

from config import MemorySystemConfig
from models import (
    ConversationTurn, FileChange, EpisodicSummary,
    ProjectRule, AssembledContext, ChangeType, RulePriority
)
from storage.db import MemoryDatabase
from storage.vector_store import FAISSVectorStore, EmbeddingProvider
from memory.working_memory import WorkingMemory
from memory.episodic_memory import EpisodicMemory
from memory.semantic_memory import SemanticMemory
from memory.procedural_memory import ProceduralMemory
from memory.context_builder import ContextBuilder
from tracking.change_tracker import ChangeTracker
from tracking.intent_analyzer import IntentAnalyzer
from tracking.compressor import ConversationCompressor


class MemoryManager:
    """
    Master orchestrator for the 4-layer memory system.

    All interactions with the memory system go through this class.
    It owns the lifecycle of all sub-components and wires them together.

    Key design principles:
    - Single Responsibility per sub-component (each layer does one thing)
    - Fail-safe: every operation has try/except so a memory failure
      never crashes the main application loop
    - Incremental: file indexing and turn compression happen lazily
      as part of the normal conversation flow, not as batch jobs
    - Observable: debug_mode=True prints a full trace of every operation
    """

    def __init__(
        self,
        project_id: str,
        project_name: str,
        project_root: str,
        config: MemorySystemConfig,
        llm_client=None,
    ):
        self.project_id = project_id
        self.project_name = project_name
        self.project_root = Path(project_root).resolve()
        self.config = config
        self.llm_client = llm_client

        # Active session tracking
        self._session_id: Optional[str] = None
        self._session_active: bool = False

        # Pre-turn snapshot for change detection
        # (taken before every LLM call, compared after file writes)
        self._pre_turn_snapshot = None

        # ── Initialize storage layer ───────────────────────────────────────
        self.db = MemoryDatabase(data_dir=config.data_dir)

        # Ensure project record exists
        self.db.upsert_project(
            project_id=project_id,
            name=project_name,
            root_path=str(self.project_root),
        )

        # ── Initialize vector store ────────────────────────────────────────
        # Use local sentence-transformers by default (zero API cost)
        # Swap provider to "openai-small" or "voyage" for better code search
        embedding_provider = EmbeddingProvider(
            provider="local",
            model_name="all-MiniLM-L6-v2",
            dimension=384,
        )
        self.vector_store = FAISSVectorStore(
            data_dir=config.data_dir,
            dimension=384,
            embedding_provider=embedding_provider,
        )

        # ── Initialize tracking layer ──────────────────────────────────────
        self.change_tracker = ChangeTracker(
            project_root=str(self.project_root),
            config=config,
        )
        self.intent_analyzer = IntentAnalyzer(confidence_threshold=0.5)
        self.compressor = ConversationCompressor(
            llm_client=llm_client,
            config=config,
        )

        # ── These are session-scoped — created fresh in start_session() ────
        self._working_memory: Optional[WorkingMemory] = None
        self._episodic_memory: Optional[EpisodicMemory] = None
        self._context_builder: Optional[ContextBuilder] = None

        # ── Semantic + Procedural memory are project-scoped (persist) ──────
        self.semantic_memory = SemanticMemory(
            project_id=project_id,
            project_root=str(self.project_root),
            db=self.db,
            vector_store=self.vector_store,
            config=config,
        )
        self.procedural_memory = ProceduralMemory(
            project_id=project_id,
            db=self.db,
            llm_client=llm_client,
            config=config,
        )

        # Track all file changes in the current turn for cross-component use
        self._current_turn_changes: List[FileChange] = []

        if config.debug_mode:
            print(
                f"[MemoryManager] Initialized for project '{project_name}' "
                f"(id={project_id})"
            )

    # ─── Factory Method ───────────────────────────────────────────────────────

    @classmethod
    def create(
        cls,
        project_id: str,
        project_name: str,
        project_root: str,
        llm_api_key: Optional[str] = None,
        llm_provider: str = "anthropic",
        config: Optional[MemorySystemConfig] = None,
    ) -> "MemoryManager":
        """
        Factory method — the recommended way to create a MemoryManager.

        Handles all initialization including:
        - Creating the LLM client with the provided API key
        - Setting up the config with sensible defaults
        - Ensuring the data directory exists

        Args:
            project_id:    Unique stable ID for this project (used as DB key)
            project_name:  Human-readable project name
            project_root:  Absolute path to the project's root directory
            llm_api_key:   API key for the primary LLM
            llm_provider:  "anthropic" | "openai" | "kimi"
            config:        Optional custom config (uses defaults if None)

        Returns:
            Fully initialized MemoryManager ready for start_session()
        """
        cfg = config or MemorySystemConfig()

        # Create the data directory
        Path(cfg.data_dir).mkdir(parents=True, exist_ok=True)

        # Initialize LLM client
        llm = None
        if llm_api_key:
            from llm.client import LLMClient
            llm = LLMClient(
                provider=llm_provider,
                api_key=llm_api_key,
                default_model=cfg.primary_model,
            )

        return cls(
            project_id=project_id,
            project_name=project_name,
            project_root=project_root,
            config=cfg,
            llm_client=llm,
        )

    # ─── Session Lifecycle ────────────────────────────────────────────────────

    def start_session(self, session_id: Optional[str] = None) -> str:
        """
        Starts a new conversation session.

        Must be called before any turn recording or context building.
        Creates a new session record in the DB and initializes the
        session-scoped memory components (WorkingMemory, EpisodicMemory).

        A "session" maps to one continuous user interaction period:
        - One browser tab open = one session
        - User refreshes and gets a new session ID = new session
        - User returns next day = new session

        Args:
            session_id: Optional explicit session ID.
                       If None, a UUID is generated automatically.

        Returns:
            The session_id string (either provided or generated)
        """
        self._session_id = session_id or str(uuid.uuid4())
        self._session_active = True
        self._current_turn_changes = []

        # Persist session record
        self.db.create_session(self._session_id, self.project_id)

        # Initialize session-scoped memory layers
        self._working_memory = WorkingMemory(
            session_id=self._session_id,
            project_id=self.project_id,
            db=self.db,
            compressor=self.compressor,
            intent_analyzer=self.intent_analyzer,
            config=self.config,
        )
        self._episodic_memory = EpisodicMemory(
            session_id=self._session_id,
            project_id=self.project_id,
            db=self.db,
            config=self.config,
        )

        # Initialize context builder with all components wired
        self._context_builder = ContextBuilder(
            project_id=self.project_id,
            project_name=self.project_name,
            working_memory=self._working_memory,
            episodic_memory=self._episodic_memory,
            semantic_memory=self.semantic_memory,
            procedural_memory=self.procedural_memory,
            intent_analyzer=self.intent_analyzer,
            db=self.db,
            config=self.config,
        )

        # Index the project on session start (incremental — fast after first run)
        self._index_project_async()

        if self.config.debug_mode:
            print(
                f"[MemoryManager] Session started: {self._session_id}\n"
                f"  Project: {self.project_name}\n"
                f"  Root: {self.project_root}"
            )

        return self._session_id

    def end_session(self) -> dict:
        """
        Closes the current session.

        On session end:
        1. Compress any remaining uncompressed turns into a final summary
        2. Generate a session-level summary (stored with the session record)
        3. Close the session in the DB
        4. Return the session summary dict for display to the user

        Returns:
            Session summary dict with statistics about what was accomplished
        """
        self._assert_session_active("end_session")
        self._session_active = False

        # Compress any remaining turns
        active_turns = self._working_memory.get_active_turns()
        if len(active_turns) > self.config.working_memory.min_preserve_turns:
            try:
                self._working_memory.force_evict(
                    file_changes=self._current_turn_changes
                )
            except Exception as e:
                if self.config.debug_mode:
                    print(f"[MemoryManager] Final eviction failed: {e}")

        # Generate session closing summary
        session_summary = self._episodic_memory.generate_session_closing_summary(
            active_turns=self._working_memory.get_active_turns()
        )

        # Close session in DB
        summary_text = (
            f"Modified {session_summary['files_modified_count']} files, "
            f"{session_summary['total_file_changes']} changes, "
            f"{session_summary['net_lines_added']} net lines added."
        )
        self.db.close_session(self._session_id, summary=summary_text)

        if self.config.debug_mode:
            print(
                f"[MemoryManager] Session {self._session_id} closed.\n"
                f"  {summary_text}"
            )

        return session_summary

    # ─── Core Turn Recording ──────────────────────────────────────────────────

    def record_user_turn(
        self,
        content: str,
        take_snapshot: bool = True,
    ) -> ConversationTurn:
        """
        Records a user message in working memory.

        Also takes a filesystem snapshot BEFORE the AI acts.
        This snapshot is stored internally and compared against the
        post-AI snapshot to detect file changes.

        Args:
            content:        The user's message text
            take_snapshot:  Whether to snapshot the project filesystem now.
                           Set False if you're managing snapshots manually.

        Returns:
            The created ConversationTurn object
        """
        self._assert_session_active("record_user_turn")

        # Take pre-action snapshot for change detection
        if take_snapshot:
            self._pre_turn_snapshot = self.change_tracker.take_snapshot(
                label=f"before_{self._session_id[:8]}",
                project_id=self.project_id,
            )

        # Record in working memory (also runs intent analysis)
        turn = self._working_memory.add_user_turn(content)

        if self.config.debug_mode:
            print(
                f"[MemoryManager] User turn recorded "
                f"(intent={turn.intent.value if turn.intent else 'unknown'}, "
                f"files={turn.referenced_files})"
            )

        return turn

    def record_assistant_turn(
        self,
        content: str,
        file_writes: Optional[Dict[str, str]] = None,
        user_intent: Optional[str] = None,
    ) -> Tuple[ConversationTurn, List[FileChange]]:
        """
        Records an AI response in working memory and processes any file changes.

        This is the most complex recording method because it:
        1. Records the assistant turn
        2. Detects and records file changes (two supported methods)
        3. Updates the semantic index for changed files
        4. Auto-extracts procedural rules from the response
        5. Checks if working memory eviction is needed

        Two file change detection methods:

        Method A — Explicit file_writes dict (preferred when you parse the
                   AI response yourself):
            You parse the AI's code blocks and pass the results directly:
            file_writes = {"src/auth.py": "...new content...", ...}
            This is exact and requires no filesystem access.

        Method B — Snapshot comparison (when AI writes files directly):
            If file_writes is None, a post-action filesystem snapshot is
            taken and diffed against the pre-turn snapshot from
            record_user_turn(). This requires actual file writes to have
            already happened.

        Args:
            content:       The AI's full response text
            file_writes:   Dict of {relative_file_path: new_content}
                          representing files the AI created/modified.
                          Pass None to use snapshot-based detection.
            user_intent:   The user's intent text (auto-detected if None)

        Returns:
            Tuple of (ConversationTurn, List[FileChange])
        """
        self._assert_session_active("record_assistant_turn")

        # Step 1: Record the assistant turn
        turn = self._working_memory.add_assistant_turn(content)

        # Step 2: Detect file changes
        detected_changes: List[FileChange] = []

        if file_writes is not None:
            # Method A: Explicit file writes
            detected_changes = self._process_explicit_file_writes(
                file_writes=file_writes,
                turn=turn,
                user_intent=user_intent,
            )
        elif self._pre_turn_snapshot is not None:
            # Method B: Snapshot comparison
            detected_changes = self._process_snapshot_diff(
                turn=turn,
                user_intent=user_intent,
            )

        # Step 3: Record changes in episodic memory + update semantic index
        if detected_changes:
            self._episodic_memory.record_file_changes_batch(detected_changes)
            self._current_turn_changes.extend(detected_changes)

            # Incremental semantic re-indexing for changed files
            for change in detected_changes:
                if change.change_type == ChangeType.DELETE:
                    self.semantic_memory.remove_file(change.file_path)
                elif change.after_hash is not None:
                    # Re-index modified/created file
                    self._reindex_file_from_change(change)

        # Step 4: Auto-extract procedural rules from the AI response
        if self.config.auto_extract_rules:
            try:
                new_rules = self.procedural_memory.extract_rules_from_response(
                    response_text=content,
                    turn_id=turn.id,
                )
                if new_rules and self.config.debug_mode:
                    print(
                        f"[MemoryManager] Auto-extracted {len(new_rules)} "
                        f"rule(s) from response"
                    )
            except Exception as e:
                if self.config.debug_mode:
                    print(f"[MemoryManager] Rule extraction failed: {e}")

        if self.config.debug_mode and detected_changes:
            changed_files = [c.file_path for c in detected_changes]
            print(
                f"[MemoryManager] Assistant turn recorded. "
                f"Files changed: {changed_files}"
            )

        return turn, detected_changes

    # ─── Context Building ─────────────────────────────────────────────────────

    def build_context(
        self,
        user_prompt: str,
        force_include_files: Optional[List[str]] = None,
        include_diffs: bool = False,
    ) -> AssembledContext:
        """
        Builds the complete LLM context for the current user prompt.

        This is called BEFORE making the LLM API call. The returned
        AssembledContext contains the assembled system prompt and messages.

        Typical usage:
            ctx = manager.build_context(user_prompt)
            response = anthropic_client.messages.create(
                model="claude-3-5-sonnet-20241022",
                system=ctx.system_prompt,
                messages=ctx.to_api_messages(),
                max_tokens=8096,
            )

        Args:
            user_prompt:         The user's current message
            force_include_files: File paths to always include in semantic context
            include_diffs:       Include diff text in the change log section

        Returns:
            AssembledContext with system_prompt, to_api_messages(), and metadata
        """
        self._assert_session_active("build_context")
        return self._context_builder.build(
            current_user_prompt=user_prompt,
            force_include_files=force_include_files,
            include_diffs=include_diffs,
        )

    def get_context_preview(self, user_prompt: str) -> dict:
        """
        Returns what the context assembly WOULD look like for a given prompt,
        without actually querying all the memory layers.
        Useful for debugging and UI display.
        """
        self._assert_session_active("get_context_preview")
        return self._context_builder.get_context_preview(user_prompt)

    # ─── File Change Recording (Direct API) ───────────────────────────────────

    def record_file_change(
        self,
        file_path: str,
        new_content: str,
        old_content: Optional[str] = None,
        user_intent: Optional[str] = None,
        turn_id: Optional[str] = None,
    ) -> FileChange:
        """
        Manually records a single file change.

        Use this when you know exactly which file changed and have both
        the old and new content. This is more precise than snapshot
        diffing and is the preferred approach for platforms where the
        AI's output is parsed before writing to disk.

        Process:
        1. Generate unified diff between old and new content
        2. Create FileChange record
        3. Save to episodic memory change log
        4. Incrementally re-index the file in semantic memory

        Args:
            file_path:    Relative path from project root
            new_content:  New file content after the change
            old_content:  Old file content before the change.
                         If None, treats the change as CREATE
            user_intent:  What the user asked for (stored with the change)
            turn_id:      ID of the conversation turn that caused this change

        Returns:
            The created FileChange object
        """
        self._assert_session_active("record_file_change")

        if old_content is None:
            # Treat as a new file creation
            change = FileChange(
                project_id=self.project_id,
                session_id=self._session_id,
                turn_id=turn_id or "",
                file_path=file_path,
                change_type=ChangeType.CREATE,
                diff=None,
                lines_added=len(new_content.splitlines()),
                lines_removed=0,
                description=f"Created {Path(file_path).name}",
                user_intent=user_intent,
            )
        else:
            # Use the ChangeTracker to generate the proper diff
            change = self.change_tracker.diff_single_file(
                file_path=file_path,
                before_content=old_content,
                after_content=new_content,
                session_id=self._session_id,
                project_id=self.project_id,
                turn_id=turn_id or "",
                user_intent=user_intent or "",
            )
            if change is None:
                # No actual change detected
                return None

        self._episodic_memory.record_file_change(change)
        self._current_turn_changes.append(change)

        # Re-index the changed file
        try:
            self.semantic_memory.update_file(file_path, new_content)
        except Exception as e:
            if self.config.debug_mode:
                print(f"[MemoryManager] Re-indexing {file_path} failed: {e}")

        return change

    # ─── Project Rules API ────────────────────────────────────────────────────

    def add_rule(
        self,
        category: str,
        title: str,
        content: str,
        priority: RulePriority = RulePriority.IMPORTANT,
    ) -> Tuple[ProjectRule, Optional[str]]:
        """
        Adds a project rule manually. Returns (rule, conflict_warning).
        conflict_warning is None if no conflicts detected.
        """
        return self.procedural_memory.add_rule(
            category=category,
            title=title,
            content=content,
            priority=priority,
            auto_generated=False,
        )

    def add_rules_from_file(self, rules_file_path: str) -> List[ProjectRule]:
        """
        Loads rules from a JSON or YAML file and adds them to procedural memory.

        Expected JSON format:
        [
          {
            "category": "technology",
            "title": "Use PostgreSQL",
            "content": "Use PostgreSQL for all database operations.",
            "priority": 1
          },
          ...
        ]

        Args:
            rules_file_path: Path to the JSON rules file

        Returns:
            List of created ProjectRule objects
        """
        import json
        with open(rules_file_path, "r") as f:
            rules_data = json.load(f)

        return self.procedural_memory.add_rules_batch(
            rules_data=rules_data,
            auto_generated=False,
        )

    def get_rules(self) -> List[ProjectRule]:
        """Returns all active project rules."""
        return self.procedural_memory.get_active_rules()

    def get_rules_summary(self) -> str:
        """Returns human-readable summary of all active rules."""
        return self.procedural_memory.get_rules_summary()

    # ─── History & Retrieval API ──────────────────────────────────────────────

    def get_file_history(
        self, file_path: str, limit: int = 10
    ) -> List[FileChange]:
        """Returns the change history for a specific file."""
        return self._episodic_memory.get_file_history(file_path, limit)

    def search_changes(self, query: str) -> List[FileChange]:
        """
        Searches the change log by keyword.
        Example: manager.search_changes("login") returns all changes
        related to login functionality.
        """
        return self._episodic_memory.find_change_by_description(query)

    def get_recent_changes(self, limit: int = 10) -> List[FileChange]:
        """Returns the N most recent file changes across the whole project."""
        return self._episodic_memory.get_recent_changes(limit=limit)

    def get_project_stats(self) -> dict:
        """Returns statistics about memory usage for this project."""
        stats = self.db.get_project_stats(self.project_id)
        if self._working_memory:
            stats["working_memory"] = self._working_memory.get_window_stats()
        stats["semantic_index"] = self.semantic_memory.get_index_stats()
        return stats

    # ─── Index Management ─────────────────────────────────────────────────────

    def index_project(self, force_full: bool = False) -> dict:
        """
        Explicitly triggers full project indexing.

        Normally indexing happens automatically on session start.
        Call this manually when:
        - You want to force a full re-index after changing embedding models
        - You've made many external changes to the codebase
        - You want to see indexing statistics

        Returns indexing statistics dict.
        """
        return self.semantic_memory.index_project(force_full=force_full)

    # ─── Internal Helpers ─────────────────────────────────────────────────────

    def _assert_session_active(self, operation: str) -> None:
        """Raises an error if called before start_session()."""
        if not self._session_active or self._session_id is None:
            raise RuntimeError(
                f"Cannot call '{operation}' before start_session(). "
                "Call manager.start_session() first."
            )

    def _index_project_async(self) -> None:
        """
        Triggers incremental project indexing on session start.
        Wrapped in try/except so an indexing failure never blocks the session.
        """
        try:
            stats = self.semantic_memory.index_project(force_full=False)
            if self.config.debug_mode:
                print(
                    f"[MemoryManager] Project indexed: "
                    f"{stats['files_scanned']} files, "
                    f"{stats['embedding_calls']} embeddings generated"
                )
        except Exception as e:
            print(f"[MemoryManager] WARNING: Indexing failed: {e}. "
                  "Semantic retrieval will be unavailable.")

    def _process_explicit_file_writes(
        self,
        file_writes: Dict[str, str],
        turn: ConversationTurn,
        user_intent: Optional[str],
    ) -> List[FileChange]:
        """
        Processes file changes from explicit file_writes dict.

        Reads existing file content from disk (if it exists) to generate
        a proper before/after diff. Files that don't exist yet are treated
        as CREATE operations.
        """
        changes = []
        for rel_path, new_content in file_writes.items():
            abs_path = self.project_root / rel_path
            old_content = None

            if abs_path.exists():
                try:
                    old_content = abs_path.read_text(
                        encoding="utf-8", errors="replace"
                    )
                except (IOError, OSError):
                    old_content = None

            change = self.record_file_change(
                file_path=rel_path,
                new_content=new_content,
                old_content=old_content,
                user_intent=user_intent or turn.user_intent_text,
                turn_id=turn.id,
            )
            if change:
                changes.append(change)

        return changes

    def _process_snapshot_diff(
        self,
        turn: ConversationTurn,
        user_intent: Optional[str],
    ) -> List[FileChange]:
        """
        Detects file changes by diffing pre-turn and post-turn snapshots.
        Used when AI writes files directly to disk.
        """
        if self._pre_turn_snapshot is None:
            return []

        try:
            post_snapshot = self.change_tracker.take_snapshot(
                label=f"after_{turn.id[:8]}",
                project_id=self.project_id,
            )
            return self.change_tracker.diff_snapshots(
                before=self._pre_turn_snapshot,
                after=post_snapshot,
                session_id=self._session_id,
                project_id=self.project_id,
                turn_id=turn.id,
                user_intent=user_intent or turn.user_intent_text or "",
            )
        except Exception as e:
            if self.config.debug_mode:
                print(f"[MemoryManager] Snapshot diff failed: {e}")
            return []

    def _reindex_file_from_change(self, change: FileChange) -> None:
        """
        Re-indexes a file after it was modified.
        Reads the file from disk for re-indexing.
        """
        abs_path = self.project_root / change.file_path
        try:
            new_content = abs_path.read_text(encoding="utf-8", errors="replace")
            self.semantic_memory.update_file(change.file_path, new_content)
        except (IOError, OSError):
            pass
