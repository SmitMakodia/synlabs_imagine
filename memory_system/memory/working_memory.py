# memory/working_memory.py
"""
L1: Working Memory — the hot context window for active conversations.

Working memory is the most frequently accessed layer. Every single LLM 
call reads from it, and every response writes to it. Its job is deceptively
simple: keep the last N turns in full detail, while ensuring the total
token budget of those turns never exceeds the configured limit.

The complexity lies in EVICTION:
- When the window is full (too many turns or too many tokens), we can't 
  just delete the oldest turns — that would lose information forever
- Instead, we COMPRESS the oldest batch into an EpisodicSummary (L2) 
  BEFORE evicting it from L1
- This is the handoff mechanism: L1 → L2

Sliding Window Mechanics:
┌──────────────────────────────────────────────────────────────────┐
│                    Working Memory Window                         │
│                                                                  │
│  [COMPRESSED → L2]  [COMPRESSED → L2]  [T15][T16][T17][T18][T19]│
│  ← older turns (evicted, summarized)   recent turns (full) →    │
│                                                                  │
│  When T20 arrives and window > max_turns:                        │
│  → Compress [T15, T16, T17] → EpisodicSummary                   │
│  → Mark T15, T16, T17 as is_compressed=True in DB               │
│  → Window now contains [T18][T19][T20] (plus T15-17 placeholders)│
└──────────────────────────────────────────────────────────────────┘

Token Budget Enforcement:
Beyond max_turns, there's also a TOKEN budget. Even if you have only 
5 turns, if a single assistant turn contains 8,000 tokens of generated 
code, it alone consumes 40% of the working memory budget. The token 
check runs AFTER the turn count check, as a secondary safety net.
"""

from typing import List, Optional, Tuple
from datetime import datetime

from models import ConversationTurn, EpisodicSummary, FileChange, IntentCategory
from storage.db import MemoryDatabase
from tracking.compressor import ConversationCompressor
from tracking.intent_analyzer import IntentAnalyzer
from config import MemorySystemConfig, WorkingMemoryConfig


class WorkingMemory:
    """
    Manages the L1 sliding window of conversation turns.
    
    Responsibilities:
    1. Add new turns (user messages + assistant responses)
    2. Retrieve the current active window for context assembly
    3. Monitor token budget and trigger eviction when needed
    4. Coordinate with Compressor for L1 → L2 handoff
    5. Annotate turns with extracted intent and referenced files
    
    The WorkingMemory is stateful: it maintains an in-memory list of 
    active turns (self._active_turns) as a cache, backed by the database.
    On initialization, it restores the active turns from the DB so that 
    a process restart doesn't lose context.
    """

    def __init__(
        self,
        session_id: str,
        project_id: str,
        db: MemoryDatabase,
        compressor: ConversationCompressor,
        intent_analyzer: IntentAnalyzer,
        config: Optional[MemorySystemConfig] = None,
    ):
        self.session_id = session_id
        self.project_id = project_id
        self.db = db
        self.compressor = compressor
        self.intent_analyzer = intent_analyzer
        self.config = config or MemorySystemConfig()
        self.wm_config: WorkingMemoryConfig = self.config.working_memory

        # ── In-memory cache of active (uncompressed) turns ─────────────────
        # This is the authoritative "live" window.
        # It is always a strict subset of what's in the DB for this session:
        # specifically, only the turns where is_compressed=False.
        self._active_turns: List[ConversationTurn] = []

        # ── Token tracking ─────────────────────────────────────────────────
        # We maintain a running total of token counts for budget checking.
        # Re-summing on every call would be O(n) — tracking incrementally
        # keeps it O(1).
        self._total_token_count: int = 0

        # Restore from database on startup
        self._restore_from_db()

    # ─── Initialization ───────────────────────────────────────────────────────

    def _restore_from_db(self) -> None:
        """
        Restores active turns from the database on initialization.
        
        This handles the case where the process crashed or was restarted:
        the DB is the source of truth, and we rebuild the in-memory cache
        from the DB's uncompressed turns for this session.
        
        Only uncompressed turns are loaded — compressed turns are handled
        entirely by the EpisodicMemory layer (L2).
        """
        db_turns = self.db.get_session_turns(
            self.session_id, include_compressed=False
        )
        self._active_turns = db_turns
        self._total_token_count = sum(t.token_count for t in db_turns)

    # ─── Turn Management ──────────────────────────────────────────────────────

    def add_turn(
        self,
        role: str,
        content: str,
        file_changes: Optional[List[FileChange]] = None,
    ) -> ConversationTurn:
        """
        Adds a new turn to working memory.
        
        This is called twice per conversation exchange:
        1. When the user sends a message (role="user")
        2. When the AI responds (role="assistant")
        
        Process:
        1. Estimate token count for budget tracking
        2. Create the ConversationTurn object
        3. For user turns: extract intent and referenced files
        4. Save to database (persistent)
        5. Append to in-memory active turns cache
        6. Update running token count
        7. Check if eviction is needed — if so, trigger it
        8. Return the turn object (caller needs the ID for file change linking)
        
        Args:
            role:         "user" or "assistant"
            content:      The full message text
            file_changes: File changes produced by this turn 
                         (only passed for assistant turns that modified files)
        
        Returns:
            The created ConversationTurn object with assigned ID
        """
        # Step 1: Estimate token count
        # Rough heuristic: 1 token ≈ 4 characters for code/text mix
        # For production, use tiktoken for exact counts
        token_count = self._estimate_tokens(content)

        # Step 2: Create the turn
        turn = ConversationTurn(
            session_id=self.session_id,
            project_id=self.project_id,
            role=role,
            content=content,
            token_count=token_count,
            timestamp=datetime.utcnow(),
        )

        # Step 3: Enrich user turns with intent extraction
        if role == "user":
            parsed_intent = self.intent_analyzer.analyze(content)
            turn.intent = parsed_intent.intent_category
            turn.referenced_files = parsed_intent.target_files
            turn.user_intent_text = self._summarize_user_intent(
                parsed_intent, content
            )

        # Step 4: Persist to database
        self.db.save_turn(turn)

        # Step 5: Add to in-memory cache
        self._active_turns.append(turn)

        # Step 6: Update running token count
        self._total_token_count += token_count

        # Step 7: Check eviction conditions
        self._check_and_evict(file_changes=file_changes or [])

        return turn

    def add_user_turn(self, content: str) -> ConversationTurn:
        """Convenience method for adding a user message."""
        return self.add_turn(role="user", content=content)

    def add_assistant_turn(
        self,
        content: str,
        file_changes: Optional[List[FileChange]] = None,
    ) -> ConversationTurn:
        """
        Convenience method for adding an AI response.
        
        The file_changes parameter is critical here: assistant turns are 
        often paired with file modifications. Passing them ensures the 
        compressor has ground truth about what the AI actually did when
        it eventually compresses these turns.
        """
        return self.add_turn(
            role="assistant", content=content, file_changes=file_changes
        )

    # ─── Retrieval ────────────────────────────────────────────────────────────

    def get_active_turns(self) -> List[ConversationTurn]:
        """
        Returns the current active (uncompressed) window of turns.
        
        These are the turns that will be included in full in the assembled 
        context sent to the primary LLM. They represent the "hot" recent 
        conversation history.
        
        Returns:
            List of ConversationTurn objects in chronological order (oldest first)
        """
        return list(self._active_turns)

    def get_recent_turns(self, n: int) -> List[ConversationTurn]:
        """Returns the N most recent active turns."""
        return self._active_turns[-n:] if n > 0 else []

    def get_last_user_intent(self) -> Optional[ConversationTurn]:
        """
        Returns the most recent user turn with a non-UNKNOWN intent.
        Used by the ContextBuilder to understand what the user is 
        currently trying to accomplish.
        """
        for turn in reversed(self._active_turns):
            if turn.role == "user" and turn.intent != IntentCategory.UNKNOWN:
                return turn
        return None

    def get_token_count(self) -> int:
        """Returns total token count of all active turns."""
        return self._total_token_count

    def get_window_stats(self) -> dict:
        """Returns current state of the working memory window."""
        return {
            "active_turns": len(self._active_turns),
            "total_tokens": self._total_token_count,
            "max_turns": self.wm_config.max_turns,
            "token_budget": self.config.token_budgets.working_memory,
            "utilization_pct": round(
                self._total_token_count / 
                max(self.config.token_budgets.working_memory, 1) * 100, 1
            ),
        }

    # ─── Eviction Logic ───────────────────────────────────────────────────────

    def _check_and_evict(
        self, file_changes: List[FileChange]
    ) -> Optional[EpisodicSummary]:
        """
        Checks whether eviction conditions are met and triggers compression
        if necessary.
        
        Two eviction conditions (either triggers eviction):
        
        Condition 1 — Turn count exceeded:
            len(active_turns) > max_turns
            Example: max_turns=20, current=21 → evict oldest 6 turns
        
        Condition 2 — Token budget exceeded:
            total_token_count > token_threshold
            Example: budget=15,000 tokens, current=16,200 → evict oldest 6 turns
        
        After eviction, the minimum of min_preserve_turns turns are always
        retained in full to maintain immediate conversational continuity.
        
        Critical invariant: we NEVER evict the most recent min_preserve_turns
        turns. This ensures the AI always has immediate conversational context
        no matter how aggressively the window is being managed.
        """
        should_evict = (
            len(self._active_turns) > self.wm_config.max_turns
            or self._total_token_count > self.config.compression.token_threshold
        )

        if not should_evict:
            return None

        # Determine how many turns to evict
        # Never evict the N most recent turns
        preserved = self.wm_config.min_preserve_turns
        evictable_count = len(self._active_turns) - preserved

        if evictable_count <= 0:
            # All turns are in the "preserve" zone — can't evict
            # This can happen if preserve_count >= max_turns (misconfiguration)
            return None

        batch_size = min(
            self.wm_config.eviction_batch_size,
            evictable_count
        )

        if batch_size <= 0:
            return None

        return self._evict_batch(batch_size, file_changes)

    def _evict_batch(
        self,
        batch_size: int,
        available_file_changes: List[FileChange],
    ) -> EpisodicSummary:
        """
        Evicts the oldest `batch_size` turns from working memory.
        
        The eviction process is a 5-step pipeline:
        
        Step 1 — Select eviction candidates:
            Take the `batch_size` oldest turns from _active_turns.
            These are the turns that have been in memory longest and are
            least likely to be needed for immediate context.
        
        Step 2 — Gather associated file changes:
            Look up which file changes occurred during the turns being evicted.
            These are passed to the compressor so it has ground truth about
            what was done (not just what was discussed).
        
        Step 3 — Compress to EpisodicSummary:
            Call the Compressor with the eviction candidates.
            The Compressor returns a structured EpisodicSummary.
        
        Step 4 — Persist:
            Save the EpisodicSummary to the DB.
            Mark the evicted turns as is_compressed=True in the DB.
            (Their content is replaced with a placeholder in the DB)
        
        Step 5 — Update in-memory cache:
            Remove the evicted turns from _active_turns.
            Subtract their token counts from _total_token_count.
        
        Returns the created EpisodicSummary.
        """
        # Step 1: Select eviction candidates
        to_evict = self._active_turns[:batch_size]
        to_evict_ids = {t.id for t in to_evict}

        # Step 2: Gather file changes for the turns being evicted
        eviction_changes = [
            fc for fc in available_file_changes
            if fc.turn_id in to_evict_ids
        ]

        # Step 3: Compress
        summary = self.compressor.compress_turns(
            turns=to_evict,
            file_changes=eviction_changes,
            project_id=self.project_id,
            session_id=self.session_id,
        )

        # Step 4: Persist
        self.db.save_episodic_summary(summary)
        self.db.mark_turns_compressed(
            turn_ids=[t.id for t in to_evict],
            summary_id=summary.id,
        )

        # Step 5: Update in-memory cache
        evicted_tokens = sum(t.token_count for t in to_evict)
        self._active_turns = self._active_turns[batch_size:]
        self._total_token_count -= evicted_tokens

        # Log eviction for debugging
        if self.config.debug_mode:
            ratio = self.compressor.estimate_compression_ratio(to_evict, summary)
            print(
                f"[WorkingMemory] Evicted {batch_size} turns → "
                f"EpisodicSummary ({summary.token_count} tokens, "
                f"ratio={ratio:.2f}). "
                f"Window now: {len(self._active_turns)} turns, "
                f"{self._total_token_count} tokens."
            )

        return summary

    # ─── Manual Eviction (for testing / explicit control) ─────────────────────

    def force_evict(
        self,
        n_turns: Optional[int] = None,
        file_changes: Optional[List[FileChange]] = None,
    ) -> Optional[EpisodicSummary]:
        """
        Manually triggers eviction of the oldest N turns.
        
        Useful for:
        - Testing: verify compression produces expected output
        - User-triggered: "summarize our earlier conversation and clear it"
        - Pre-emptive: compress before a large code generation task that 
          will produce a long assistant response
        
        Args:
            n_turns: Number of turns to evict (default: eviction_batch_size)
            file_changes: File changes to associate (usually empty for manual)
        """
        preserved = self.wm_config.min_preserve_turns
        evictable = len(self._active_turns) - preserved

        if evictable <= 0:
            return None

        batch = min(
            n_turns or self.wm_config.eviction_batch_size,
            evictable
        )
        return self._evict_batch(batch, file_changes or [])

    # ─── Token Estimation ─────────────────────────────────────────────────────

    def _estimate_tokens(self, text: str) -> int:
        """
        Estimates token count for a text string.
        
        Heuristic: 1 token ≈ 4 characters for mixed English/code text.
        This is accurate to within ±15% for typical conversational text.
        
        For production, replace with tiktoken:
            import tiktoken
            enc = tiktoken.encoding_for_model("claude-3-sonnet")
            return len(enc.encode(text))
        
        We use the heuristic to avoid adding a hard dependency on tiktoken
        and to keep the estimation cost at O(1) (len() is O(n) in Python
        but computed by the string object, not us).
        """
        # Add a small base cost per turn for the role/timestamp overhead
        BASE_OVERHEAD = 10
        return (len(text) // 4) + BASE_OVERHEAD

    # ─── Intent Summarization ─────────────────────────────────────────────────

    def _summarize_user_intent(
        self, parsed_intent, raw_content: str
    ) -> str:
        """
        Creates a short, stored representation of the user's intent.
        This is stored in turn.user_intent_text and used when this turn
        gets compressed — it ensures the compressor knows what the user 
        actually wanted even if the full content gets truncated.
        
        Format: "CATEGORY: [action keywords] [component names] [files]"
        Example: "MODIFY_EXISTING: update sidebar component in Sidebar.tsx"
        """
        parts = [parsed_intent.intent_category.value.replace("_", " ")]
        if parsed_intent.action_keywords:
            parts.append(" ".join(parsed_intent.action_keywords[:3]))
        if parsed_intent.target_components:
            parts.append(" ".join(parsed_intent.target_components[:3]))
        if parsed_intent.target_files:
            parts.append("in " + ", ".join(parsed_intent.target_files[:3]))
        return ": ".join(parts[:1]) + " - " + " ".join(parts[1:])
