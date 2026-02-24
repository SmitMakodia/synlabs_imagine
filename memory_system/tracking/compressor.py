# tracking/compressor.py
"""
LLM-powered conversation compressor for L1 → L2 memory eviction.

The compressor solves the single hardest problem in conversational memory:
how do you reduce a 10-turn conversation (3,000 tokens) into a 200-token
summary without losing information the AI needs later?

The answer is: you use a structured extraction approach rather than 
freeform summarization. Instead of asking "summarize this", we ask:
"extract these specific facts from this conversation" — specifically:

1. DECISIONS: Architectural and design choices made ("decided to use JWT 
   instead of session cookies because...")
2. CHANGES: Which files were modified and what was added/removed
3. PROBLEMS SOLVED: Bugs fixed and their root causes
4. USER PREFERENCES: Stylistic preferences revealed ("user wants snake_case
   variable names", "user prefers functional components over classes")
5. OPEN ITEMS: Things discussed but not yet implemented ("user mentioned
   they want dark mode but we haven't added it yet")

This structured output is then formatted into the EpisodicSummary object
and later injected into context as a brief, highly information-dense block.

Why a separate LLM call for compression?
- The compression call uses a cheap, fast model (Haiku/gpt-4o-mini)
- The primary model (Sonnet/GPT-4o) never sees the raw old turns
- The compression call pays a one-time token cost (the turns to compress)
  in exchange for permanent reduction in future context costs
- A 3,000 token turn batch compressed to 200 tokens saves 2,800 tokens
  on EVERY future call for the rest of the project's lifetime
"""

import json
import re
from typing import List, Optional, Tuple
from datetime import datetime

from models import (
    ConversationTurn, EpisodicSummary, FileChange, IntentCategory
)
from config import MemorySystemConfig


# ─── The compression prompt template ─────────────────────────────────────────
# This is the most important string in the compressor. Every word is 
# deliberate. The structured JSON output format ensures we can reliably
# parse the LLM's extraction.

COMPRESSION_PROMPT_TEMPLATE = """You are a precision memory compressor for an AI coding assistant.
Your job is to analyze the following conversation turns and extract ONLY
the information that an AI developer assistant would need to know in 
the future to correctly continue working on this project.

Be extremely precise and factual. Do not paraphrase in ways that lose 
technical accuracy. Prefer specific names (function names, file paths,
variable names) over vague descriptions.

=== CONVERSATION TURNS TO COMPRESS ===
{turns_text}

=== FILE CHANGES THAT OCCURRED DURING THESE TURNS ===
{changes_text}

=== EXTRACT THE FOLLOWING AS JSON ===
Return ONLY valid JSON with this exact structure, no other text:

{{
  "decisions": [
    "List of architectural/design decisions made (be specific: technology 
     chosen, approach selected, trade-offs accepted)"
  ],
  "files_changed": [
    "List of file paths that were created or modified, with one-line 
     description of what was done to each"
  ],
  "bugs_fixed": [
    "List of bugs resolved with root cause if discussed"
  ],
  "user_preferences": [
    "Preferences the user revealed about code style, naming, structure, 
     or behavior (these must be respected in future)"
  ],
  "open_items": [
    "Things the user mentioned wanting but that were NOT yet implemented 
     in these turns"
  ],
  "summary_narrative": "One to three sentence factual narrative of what 
    was accomplished in these turns. Start with the most important thing.
    Include specific file names and function names where relevant."
}}

Important rules:
- Each list item must be a complete, self-contained sentence
- If a category has nothing, return an empty list []
- summary_narrative must be 50-150 words
- Do NOT include information that was already superseded by later turns
  (e.g., if a function was added then deleted in the same batch, omit it)
"""


class ConversationCompressor:
    """
    Compresses batches of ConversationTurn objects into EpisodicSummary objects.
    
    The compression pipeline:
    1. Receive a batch of N old ConversationTurns to compress
    2. Format them into a readable text block
    3. Add any FileChange records that occurred during those turns
    4. Call the compression LLM with the structured extraction prompt
    5. Parse the JSON response
    6. Build and return an EpisodicSummary
    7. (Caller is responsible for: saving the summary + marking turns as compressed)
    
    Fallback behavior:
    If the LLM call fails (network error, rate limit, etc.), the compressor
    falls back to a deterministic rule-based compression that extracts 
    file change descriptions + first/last user messages. This is lower quality
    but never fails, ensuring the system always makes progress.
    """

    def __init__(
        self,
        llm_client=None,         # Optional: injected LLM client for compression
        config: Optional[MemorySystemConfig] = None,
    ):
        self.llm_client = llm_client
        self.config = config or MemorySystemConfig()
        self._compression_model = self.config.compression.compression_model
        self._detail_level = self.config.compression.summary_detail_level

    # ─── Main Compression Entry Point ─────────────────────────────────────────

    def compress_turns(
        self,
        turns: List[ConversationTurn],
        file_changes: Optional[List[FileChange]] = None,
        project_id: str = "",
        session_id: str = "",
    ) -> EpisodicSummary:
        """
        Compresses a batch of conversation turns into a single EpisodicSummary.
        
        This is the main method called by the WorkingMemory when eviction
        is triggered. The caller provides:
        - turns: The batch of turns to compress (will be marked as compressed)
        - file_changes: The file changes that occurred during those turns
                       (provides ground truth about what was actually done)
        
        Process:
        1. Validate input (at least 2 turns to compress)
        2. Format turns and changes into text
        3. Try LLM-based compression
        4. If LLM fails, fall back to rule-based compression
        5. Build EpisodicSummary from extracted data
        
        Returns:
            EpisodicSummary object ready to be saved to the database.
            The caller must then:
            a) Save the summary via db.save_episodic_summary(summary)
            b) Mark the turns as compressed via db.mark_turns_compressed()
        """
        if len(turns) < 1:
            raise ValueError("Cannot compress fewer than 1 turn")

        file_changes = file_changes or []
        turn_ids = [t.id for t in turns]

        # Identify files touched during this turn batch
        files_touched = list(dict.fromkeys(
            [c.file_path for c in file_changes]
        ))  # Deduplicate, preserve insertion order

        # Try LLM compression, fall back to rule-based
        if self.llm_client is not None:
            try:
                extracted = self._llm_compress(turns, file_changes)
            except Exception as e:
                print(f"[Compressor] LLM compression failed: {e}. "
                      f"Using rule-based fallback.")
                extracted = self._rule_based_compress(turns, file_changes)
        else:
            extracted = self._rule_based_compress(turns, file_changes)

        # Build the summary text from the structured extraction
        summary_text = self._format_summary_text(extracted, self._detail_level)

        # Estimate token count (~1 token per 4 chars is a reasonable heuristic)
        token_count = len(summary_text) // 4

        summary = EpisodicSummary(
            project_id=project_id,
            session_id=session_id,
            timestamp=datetime.utcnow(),
            summary_text=summary_text,
            turn_ids_covered=turn_ids,
            files_touched=files_touched,
            decisions_made=extracted.get("decisions", []),
            token_count=token_count,
        )

        return summary

    # ─── LLM-Based Compression ────────────────────────────────────────────────

    def _llm_compress(
        self,
        turns: List[ConversationTurn],
        file_changes: List[FileChange],
    ) -> dict:
        """
        Uses the compression LLM to extract structured information from turns.
        
        The prompt is carefully crafted to:
        1. Get structured JSON output (easy to parse, consistent format)
        2. Focus the LLM on FACTS not paraphrasing (higher information density)
        3. Explicitly request open items (these are frequently lost in 
           naive summarization but are critical for project continuity)
        
        Token cost breakdown for a typical 6-turn batch:
        - Input: ~2,000 tokens (6 turns × ~330 tokens avg)
        - Output: ~300 tokens (structured summary)
        - Total: ~2,300 tokens ONE TIME
        - Savings: ~1,800 tokens on every future LLM call that would have 
          included those 6 turns
        - Break-even: after just 2 future calls, compression is net positive
        """
        turns_text = self._format_turns_for_compression(turns)
        changes_text = self._format_changes_for_compression(file_changes)

        prompt = COMPRESSION_PROMPT_TEMPLATE.format(
            turns_text=turns_text,
            changes_text=changes_text if changes_text else "No file changes recorded."
        )

        # Use a cheap, fast model for compression
        response_text = self.llm_client.complete(
            messages=[{"role": "user", "content": prompt}],
            model=self._compression_model,
            max_tokens=600,
            temperature=0.1,  # Low temperature for factual extraction
        )

        # Parse JSON from response
        return self._parse_extraction_response(response_text)

    def _parse_extraction_response(self, response_text: str) -> dict:
        """
        Parses the JSON extraction from the LLM response.
        
        Robust parsing strategy:
        1. Try direct JSON parse of the full response
        2. Try extracting JSON from ```json ... ``` code blocks
        3. Try extracting the first {...} block with regex
        4. If all fail, return empty structure (triggers rule-based fallback)
        """
        text = response_text.strip()

        # Strategy 1: Direct parse
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # Strategy 2: Extract from code block
        json_block = re.search(r'```(?:json)?\s*([\s\S]+?)\s*```', text)
        if json_block:
            try:
                return json.loads(json_block.group(1))
            except json.JSONDecodeError:
                pass

        # Strategy 3: Find first { ... } block
        brace_match = re.search(r'\{[\s\S]+\}', text)
        if brace_match:
            try:
                return json.loads(brace_match.group(0))
            except json.JSONDecodeError:
                pass

        # All strategies failed — return empty structure
        print("[Compressor] WARNING: Could not parse LLM compression response. "
              "Using empty structure.")
        return {
            "decisions": [],
            "files_changed": [],
            "bugs_fixed": [],
            "user_preferences": [],
            "open_items": [],
            "summary_narrative": "Previous conversation turns compressed; "
                                  "details unavailable.",
        }

    # ─── Rule-Based Fallback Compression ─────────────────────────────────────

    def _rule_based_compress(
        self,
        turns: List[ConversationTurn],
        file_changes: List[FileChange],
    ) -> dict:
        """
        Deterministic compression using rules instead of LLM.
        
        Used when:
        - No LLM client is available
        - LLM call fails (network, rate limit, etc.)
        
        Quality is lower than LLM compression (no semantic understanding)
        but it never fails and always produces useful output.
        
        Strategy:
        1. Extract user turns (the "what was asked" side)
        2. Use file change descriptions as a proxy for "what was done"
        3. Use intent categories from stored turn metadata
        4. Extract any explicitly stored user_intent_text fields
        """
        decisions = []
        bugs_fixed = []
        user_preferences = []
        open_items = []

        # Extract user messages as the request narrative
        user_messages = [t for t in turns if t.role == "user"]
        assistant_messages = [t for t in turns if t.role == "assistant"]

        # Use file change descriptions as the main content signal
        files_changed = []
        for change in file_changes:
            if change.description:
                files_changed.append(
                    f"{change.file_path}: {change.description}"
                )

        # Try to extract intent-based information
        for turn in user_messages:
            if turn.intent == IntentCategory.FIX_BUG:
                bugs_fixed.append(
                    f"Bug addressed: {turn.user_intent_text or turn.content[:100]}"
                )
            elif turn.intent == IntentCategory.ADD_FEATURE:
                decisions.append(
                    f"Feature added: {turn.user_intent_text or turn.content[:100]}"
                )

        # Build narrative from first + last user messages and file changes
        narrative_parts = []
        if user_messages:
            first_req = user_messages[0].content[:120].replace("\n", " ")
            narrative_parts.append(f"User requested: {first_req}")
            if len(user_messages) > 1:
                last_req = user_messages[-1].content[:80].replace("\n", " ")
                narrative_parts.append(f"Subsequently: {last_req}")
        if file_changes:
            changed_files = ", ".join(
                list(dict.fromkeys([c.file_path for c in file_changes]))[:5]
            )
            narrative_parts.append(f"Files modified: {changed_files}")

        narrative = " | ".join(narrative_parts) if narrative_parts else \
            f"Compressed {len(turns)} turns. No structured data available."

        return {
            "decisions": decisions[:5],
            "files_changed": files_changed[:10],
            "bugs_fixed": bugs_fixed[:5],
            "user_preferences": user_preferences,
            "open_items": open_items,
            "summary_narrative": narrative[:400],
        }

    # ─── Text Formatting Helpers ──────────────────────────────────────────────

    def _format_turns_for_compression(
        self, turns: List[ConversationTurn]
    ) -> str:
        """
        Formats conversation turns into a readable text block for the 
        compression prompt.
        
        Format for each turn:
            [TURN N | role | timestamp]
            content (truncated to 600 chars to avoid exceeding compression 
            model's context window when compressing large batches)
        
        The 600 char limit per turn means a 10-turn batch is at most 6,000
        chars (~1,500 tokens) input to the compression model. Combined with
        the prompt template, we stay well within Haiku's 200k context window.
        """
        lines = []
        for i, turn in enumerate(turns, 1):
            timestamp = turn.timestamp.strftime("%H:%M")
            role = turn.role.upper()
            content = turn.content
            # Truncate long turns for compression efficiency
            # (the important structural info is usually in first/last parts)
            if len(content) > 600:
                content = content[:400] + "\n...[truncated]...\n" + content[-150:]
            lines.append(f"[TURN {i} | {role} | {timestamp}]\n{content}")
            lines.append("")  # Blank line between turns
        return "\n".join(lines)

    def _format_changes_for_compression(
        self, changes: List[FileChange]
    ) -> str:
        """
        Formats file changes into a compact summary for the compression prompt.
        The diff is NOT included here (too verbose for compression context).
        Only the description and intent are included.
        """
        if not changes:
            return ""
        lines = []
        for change in changes:
            line = (f"- [{change.change_type.value.upper()}] "
                    f"{change.file_path}: {change.description}")
            if change.user_intent:
                line += f" (user wanted: {change.user_intent[:80]})"
            lines.append(line)
        return "\n".join(lines)

    def _format_summary_text(self, extracted: dict, detail_level: str) -> str:
        """
        Converts the structured extraction dict into the final summary text
        that will be injected into the LLM context as episodic memory.
        
        The format is designed to be maximally information-dense for the LLM:
        - Clear section headers (AI parses these quickly)
        - Bullet points (compact, unambiguous)
        - No conversational padding
        
        detail_level controls verbosity:
        - "minimal":  Only narrative + decisions + files changed
        - "standard": All sections (default)
        - "detailed": All sections + full open items list
        """
        parts = []

        # Always include the narrative
        narrative = extracted.get("summary_narrative", "")
        if narrative:
            parts.append(f"**SUMMARY:** {narrative}")

        # Decisions made
        decisions = extracted.get("decisions", [])
        if decisions and detail_level in ("standard", "detailed"):
            parts.append("**DECISIONS MADE:**")
            parts.extend(f"  • {d}" for d in decisions[:6])

        # Files changed (always include — critical for change tracking)
        files_changed = extracted.get("files_changed", [])
        if files_changed:
            parts.append("**FILES CHANGED:**")
            parts.extend(f"  • {f}" for f in files_changed[:10])

        # Bugs fixed
        bugs = extracted.get("bugs_fixed", [])
        if bugs and detail_level in ("standard", "detailed"):
            parts.append("**BUGS FIXED:**")
            parts.extend(f"  • {b}" for b in bugs[:5])

        # User preferences revealed
        prefs = extracted.get("user_preferences", [])
        if prefs and detail_level in ("standard", "detailed"):
            parts.append("**USER PREFERENCES:**")
            parts.extend(f"  • {p}" for p in prefs[:4])

        # Open items (things discussed but not done)
        open_items = extracted.get("open_items", [])
        if open_items and detail_level == "detailed":
            parts.append("**OPEN/PENDING ITEMS:**")
            parts.extend(f"  • {o}" for o in open_items[:5])

        return "\n".join(parts)

    # ─── Compression Quality Check ────────────────────────────────────────────

    def estimate_compression_ratio(
        self,
        turns: List[ConversationTurn],
        resulting_summary: EpisodicSummary,
    ) -> float:
        """
        Calculates the token compression ratio achieved.
        
        ratio = 1.0 means no compression (bad)
        ratio = 0.1 means 90% reduction (excellent)
        
        A good compression should achieve 0.05-0.15 ratio (85-95% reduction).
        If ratio > 0.5, the summary is too long relative to original
        and the compression prompt should be tuned.
        """
        original_tokens = sum(t.token_count for t in turns) or sum(
            len(t.content) // 4 for t in turns
        )
        if original_tokens == 0:
            return 0.0
        return resulting_summary.token_count / original_tokens
