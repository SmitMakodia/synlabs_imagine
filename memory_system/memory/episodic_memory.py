# memory/episodic_memory.py
"""
L2: Episodic Memory — compressed history + change log.

Episodic memory serves two distinct but complementary functions:

FUNCTION 1 — Compressed History (Session Summaries):
When the WorkingMemory evicts old turns, the resulting EpisodicSummaries
land here. These summaries preserve the essence of what happened in older
parts of the session without consuming the large token budget that full 
turns would require.

A typical session might have:
  - 60 total turns (30 user + 30 assistant)
  - 40 turns compressed into 4-6 EpisodicSummaries
  - 20 turns live in WorkingMemory (L1)
  - Total token cost of summaries: ~800 tokens
  - Token cost if stored in full: ~18,000 tokens
  - SAVINGS: ~17,200 tokens every single LLM call

FUNCTION 2 — File Change Log:
Every FileChange record lives here. This is the chronological audit trail
of every file modification the AI has ever made on this project.

When a user says "undo what you did to the sidebar" or "what changed in 
auth.py last time?", the EpisodicMemory layer answers by:
1. Searching the change log by file path and recency
2. Returning the relevant FileChange records with their diffs
3. These diffs can be applied in reverse to undo, or shown to the user,
   or injected into context so the AI understands what it previously did

Cross-Session Recall:
Unlike WorkingMemory (which is session-scoped), EpisodicMemory can also
retrieve summaries and changes from PREVIOUS sessions. This is what enables
the system to answer "what did we build last week?" even though that session
is long closed. The summaries from all sessions are kept indefinitely.
"""

from typing import List, Optional, Dict, Tuple
from datetime import datetime, timedelta
from pathlib import Path

from models import (
    EpisodicSummary, FileChange, ConversationTurn, ChangeType
)
from storage.db import MemoryDatabase
from config import MemorySystemConfig


class EpisodicMemory:
    """
    Manages L2 memory: compressed episode summaries and the file change log.
    
    The EpisodicMemory is read-mostly: the WorkingMemory writes to it 
    (via eviction), and the ContextBuilder reads from it (to assemble 
    context). Direct writes from other components also happen when 
    file changes are recorded.
    """

    def __init__(
        self,
        session_id: str,
        project_id: str,
        db: MemoryDatabase,
        config: Optional[MemorySystemConfig] = None,
    ):
        self.session_id = session_id
        self.project_id = project_id
        self.db = db
        self.config = config or MemorySystemConfig()

        # Cache for current session summaries and changes
        # These are small enough to hold fully in memory
        self._session_summaries: Optional[List[EpisodicSummary]] = None
        self._change_cache: Optional[List[FileChange]] = None

    # ─── Summary Management ───────────────────────────────────────────────────

    def add_summary(self, summary: EpisodicSummary) -> None:
        """
        Adds a new EpisodicSummary to the database.
        
        Called by WorkingMemory after each eviction batch.
        Invalidates the in-memory cache so the next read is fresh.
        """
        self.db.save_episodic_summary(summary)
        self._session_summaries = None  # Invalidate cache

    def get_current_session_summaries(self) -> List[EpisodicSummary]:
        """
        Returns all EpisodicSummaries for the current session.
        
        These represent the "what happened earlier this session" portion
        of the episodic context. They are presented to the LLM in 
        chronological order so it has a narrative timeline.
        
        Results are cached after first load — eviction events invalidate 
        the cache (see add_summary()).
        """
        if self._session_summaries is None:
            self._session_summaries = self.db.get_session_summaries(
                self.session_id
            )
        return self._session_summaries

    def get_cross_session_summaries(
        self,
        max_sessions: int = 3,
        max_summaries: int = 5,
    ) -> List[EpisodicSummary]:
        """
        Returns summaries from the most recent PREVIOUS sessions of this project.
        
        This is the cross-session recall mechanism — it answers questions about
        work done in earlier sessions ("last week we added the payment flow").
        
        Args:
            max_sessions:  Look back at most this many past sessions
            max_summaries: Return at most this many summaries total
        
        Returns:
            List of EpisodicSummary objects from past sessions,
            in chronological order (oldest first, so narrative reads naturally)
        
        Note: We exclude the current session here — its summaries are 
        returned separately by get_current_session_summaries().
        """
        recent_sessions = self.db.get_recent_sessions(
            self.project_id, limit=max_sessions + 1  # +1 to exclude current
        )
        # Exclude the current session
        past_sessions = [
            s for s in recent_sessions
            if s["id"] != self.session_id
        ][:max_sessions]

        summaries = []
        for session in past_sessions:
            session_summaries = self.db.get_session_summaries(session["id"])
            summaries.extend(session_summaries)
            if len(summaries) >= max_summaries:
                break

        return summaries[:max_summaries]

    def format_summaries_for_context(
        self,
        include_cross_session: bool = True,
    ) -> str:
        """
        Formats all relevant episodic summaries into a single text block
        ready for injection into the LLM context window.
        
        The format differentiates between current-session and past-session
        summaries so the LLM understands the temporal context:
        
        Format:
        
            [Earlier this session]
            **SUMMARY:** We implemented JWT authentication...
            **FILES CHANGED:** • auth.py: Added login endpoint...
            
            ---
            
            [Previous session - 2026-02-22]
            **SUMMARY:** Set up the database schema...
            **FILES CHANGED:** • models.py: Created User, Post tables...
        
        Args:
            include_cross_session: Whether to include past session summaries
                                   (set False if you want current session only)
        
        Returns:
            Formatted string for direct injection into context.
            Returns empty string if no summaries exist yet.
        """
        all_text_parts = []

        # Current session summaries
        current = self.get_current_session_summaries()
        if current:
            all_text_parts.append("[Earlier this session]")
            for summary in current:
                all_text_parts.append(summary.summary_text)
                all_text_parts.append("")  # Blank line between summaries

        # Cross-session summaries
        if include_cross_session:
            past = self.get_cross_session_summaries()
            if past:
                all_text_parts.append("---")
                for summary in past:
                    date_str = summary.timestamp.strftime("%Y-%m-%d")
                    all_text_parts.append(f"[Previous session - {date_str}]")
                    all_text_parts.append(summary.summary_text)
                    all_text_parts.append("")

        return "\n".join(all_text_parts).strip()

    # ─── Change Log Management ────────────────────────────────────────────────

    def record_file_change(self, change: FileChange) -> None:
        """
        Records a new file change to the episodic change log.
        
        Called by the ChangeTracker (or directly by the MemoryManager)
        immediately after the AI modifies a file.
        
        This is the most time-critical write in the system — it should be
        called as soon as possible after a file change so that:
        1. If the process crashes, we still have a record of what changed
        2. If the user immediately asks about the change, it's findable
        """
        self.db.save_file_change(change)
        self._change_cache = None  # Invalidate cache

    def record_file_changes_batch(self, changes: List[FileChange]) -> None:
        """Records multiple file changes at once (more efficient than loop)."""
        for change in changes:
            self.db.save_file_change(change)
        self._change_cache = None

    def get_recent_changes(
        self,
        limit: int = 20,
        filter_files: Optional[List[str]] = None,
    ) -> List[FileChange]:
        """
        Returns recent file changes, optionally filtered to specific files.
        
        Args:
            limit:        Maximum number of changes to return
            filter_files: If provided, only return changes to these file paths.
                         Used when the user's intent targets specific files.
        
        Returns:
            List of FileChange objects, most recent first.
        """
        if filter_files:
            # Per-file queries for targeted retrieval
            changes = []
            for fp in filter_files[:5]:  # Limit to 5 files to avoid n+1 explosion
                file_history = self.db.get_file_change_history(
                    self.project_id, fp, limit=limit // len(filter_files) + 2
                )
                changes.extend(file_history)
            # Re-sort by timestamp descending
            changes.sort(key=lambda c: c.timestamp, reverse=True)
            return changes[:limit]
        else:
            return self.db.get_recent_changes(self.project_id, limit=limit)

    def get_file_history(
        self, file_path: str, limit: int = 10
    ) -> List[FileChange]:
        """
        Returns the complete change history for a specific file.
        
        This is what powers the "what did you change in X file?" query.
        Returns changes with full diff strings — these can be shown to the 
        user or injected into context for the AI to understand past work.
        """
        return self.db.get_file_change_history(
            self.project_id, file_path, limit=limit
        )

    def find_change_by_description(
        self, query: str, limit: int = 5
    ) -> List[FileChange]:
        """
        Fuzzy-searches recent changes by description text.
        
        Used when user refers to a past change by its description:
        "undo the login validation change" → search for changes whose 
        description contains "login" or "validation"
        
        This is a SIMPLE keyword search (no vector embeddings) because:
        - Change descriptions are short (< 100 chars)
        - File path matching is often sufficient  
        - The overhead of embedding change descriptions is not justified
          for the frequency of this query type
        
        Args:
            query: Keywords to search for in change descriptions
            limit: Maximum results to return
        
        Returns:
            Matching FileChange objects sorted by timestamp desc.
        """
        recent = self.db.get_recent_changes(self.project_id, limit=100)
        query_lower = query.lower()
        query_words = set(query_lower.split())

        scored: List[Tuple[float, FileChange]] = []
        for change in recent:
            score = 0.0
            description_lower = (change.description or "").lower()
            file_lower = change.file_path.lower()
            intent_lower = (change.user_intent or "").lower()

            for word in query_words:
                if word in description_lower:
                    score += 2.0
                if word in file_lower:
                    score += 1.5
                if word in intent_lower:
                    score += 1.0

            if score > 0:
                scored.append((score, change))

        scored.sort(key=lambda x: (x[0], x[1].timestamp), reverse=True)
        return [change for _, change in scored[:limit]]

    def format_change_log_for_context(
        self,
        limit: int = 10,
        filter_files: Optional[List[str]] = None,
        include_diffs: bool = False,
    ) -> str:
        """
        Formats the recent change log into a compact text block for 
        injection into the LLM context window.
        
        The format is designed to give the AI a clear, scannable picture
        of what was recently done to the codebase:
        
        Format (include_diffs=False):
            [MODIFY] auth/login.py
              When: 2026-02-23 14:22 UTC
              What: Added JWT token validation in login handler
              Why:  user wanted secure authentication
              Diff: +12 lines / -3 lines
            
            [CREATE] components/Sidebar.tsx
              When: 2026-02-23 14:35 UTC
              What: Created Sidebar component with collapse functionality
              Why:  user wanted collapsible navigation
              Diff: +87 lines / -0 lines
        
        With include_diffs=True, the actual unified diff is appended below
        each entry. This is only used when the user explicitly asks to 
        review changes — it's too verbose for routine context injection.
        
        Args:
            limit:         How many changes to include
            filter_files:  Only include changes to these files
            include_diffs: Whether to include the actual diff text
        
        Returns:
            Formatted change log string for context injection.
            Returns empty string if no changes recorded.
        """
        changes = self.get_recent_changes(
            limit=limit, filter_files=filter_files
        )

        if not changes:
            return ""

        parts = []
        for change in changes:
            entry = change.format_for_context()
            parts.append(entry)
            if include_diffs and change.diff:
                parts.append("  Diff:")
                # Indent diff lines for readability in context
                indented_diff = "\n".join(
                    "    " + line for line in change.diff.splitlines()[:30]
                )
                parts.append(indented_diff)
                if change.diff.count("\n") > 30:
                    parts.append("    ...[diff truncated]...")
            parts.append("")  # Blank line between entries

        return "\n".join(parts).strip()

    # ─── Undo/Revert Support ──────────────────────────────────────────────────

    def get_revert_patch(
        self,
        file_path: str,
        n_changes_back: int = 1,
    ) -> Optional[Tuple[str, str]]:
        """
        Returns the content needed to revert a file by N changes.
        
        This is what powers the "undo" functionality. Given a file path
        and how many changes back to go, it returns:
        - (before_content, description_of_change_being_reverted)
        
        The caller can then write `before_content` back to the file,
        creating a new FileChange record of type MODIFY that undoes
        the previous change.
        
        Args:
            file_path:     Relative path of the file to revert
            n_changes_back: How many changes back to revert to (1 = undo last)
        
        Returns:
            Tuple of (content_to_restore, description) or None if
            no prior version exists.
        
        Note: This only works if before_content was stored in the FileChange
        record. For large files, you may choose not to store full content 
        (only the diff) to save DB space — in that case, apply the diff 
        in reverse to compute the before state.
        """
        history = self.db.get_file_change_history(
            self.project_id, file_path, limit=n_changes_back + 1
        )

        if len(history) < n_changes_back:
            return None  # Not enough history

        # The N-th most recent change has the before_content we want
        target_change = history[n_changes_back - 1]

        if target_change.before_hash is not None:
            description = (
                f"Reverting: {target_change.description} "
                f"(change from {target_change.timestamp.strftime('%H:%M')})"
            )
            return (target_change.before_hash, description)

        return None

    # ─── Session Summary Generation ───────────────────────────────────────────

    def generate_session_closing_summary(
        self,
        active_turns: List[ConversationTurn],
    ) -> dict:
        """
        Generates a high-level summary when a session is closed.
        
        This provides a cross-session "what was this session about?" 
        summary that is stored with the session record and shown to the 
        user when they return to the project.
        
        Unlike the eviction compression (which is turn-batch level), this
        is a session-level summary: it reads all the episodic summaries 
        from the current session and distills them into a single paragraph.
        
        Returns a dict suitable for storing in sessions.summary.
        """
        summaries = self.get_current_session_summaries()
        all_changes = self.db.get_changes_for_session(self.session_id)

        files_touched = list(dict.fromkeys(
            [c.file_path for c in all_changes]
        ))

        all_decisions = []
        for s in summaries:
            all_decisions.extend(s.decisions_made)

        total_lines_added = sum(c.lines_added for c in all_changes)
        total_lines_removed = sum(c.lines_removed for c in all_changes)

        return {
            "files_modified_count": len(files_touched),
            "files_modified": files_touched[:15],
            "total_turns": (
                self.db.get_uncompressed_turns_count(self.session_id)
                + sum(len(s.turn_ids_covered) for s in summaries)
            ),
            "total_file_changes": len(all_changes),
            "net_lines_added": total_lines_added - total_lines_removed,
            "key_decisions": list(dict.fromkeys(all_decisions))[:10],
            "session_id": self.session_id,
            "project_id": self.project_id,
        }

    # ─── Cache Management ─────────────────────────────────────────────────────

    def invalidate_cache(self) -> None:
        """Forces re-load of cached data on next access."""
        self._session_summaries = None
        self._change_cache = None
