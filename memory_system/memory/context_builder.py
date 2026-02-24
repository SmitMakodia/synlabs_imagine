# memory/context_builder.py
"""
Context Builder — assembles the final LLM context from all 4 memory layers.

The ContextBuilder is the "last mile" of the memory system. After all four
layers have been queried, the ContextBuilder:

1. Reads from all four layers in the correct sequence
2. Applies token budget constraints to each layer's contribution
3. Formats each layer's content into the correct injection format
4. Assembles the AssembledContext object
5. Generates the system prompt (incorporating rules + project state)

THE ASSEMBLY SEQUENCE (critical — order matters):

  Layer 4 (Procedural/Rules)     → System prompt header
       ↓
  Layer 2 (Episodic summaries)   → Background context block
       ↓
  Layer 2 (Recent change log)    → Background context block  
       ↓
  Layer 3 (Semantic code chunks) → Background context block
       ↓
  Layer 1 (Working memory turns) → Actual conversation messages

This order ensures that:
- Rules (L4) frame the AI's behavior before it sees anything else
- History (L2) gives temporal context before the AI sees the codebase
- Code context (L3) gives the AI the relevant code before conversation
- Conversation (L1) is the last thing the AI reads — most recent = most fresh

TOKEN BUDGET WATERFALL:

The ContextBuilder uses a strict budget waterfall:
  Total budget = 46,000 tokens (example with Claude Sonnet)
  
  Step 1: Allocate for L4 (rules) — 2,000 tokens (always honored)
  Step 2: Allocate for L1 (working memory) — up to 20,000 tokens
  Step 3: Allocate for L2 (change log) — up to 4,000 tokens
  Step 4: Allocate for L2 (summaries) — up to 6,000 tokens
  Step 5: Allocate remaining for L3 (semantic chunks)
  
  If any layer exceeds its allocation, its content is trimmed
  from the bottom (lowest priority content removed first).

SYSTEM PROMPT STRUCTURE:

  You are an expert AI coding assistant for [project name].
  
  ## PROJECT RULES & CONVENTIONS
  [L4 content]
  
  ## YOUR CURRENT TASK CONTEXT
  You are working on a [description] project.
  Current session started at [time].
  [Project state summary]
  
  When implementing changes:
  - Read the provided context carefully before writing any code
  - Make changes precisely where indicated, don't rewrite unrelated code
  - If you're unsure about something, check the provided code context first
"""

from typing import List, Optional, Dict
from datetime import datetime

from models import (
    AssembledContext, ParsedIntent, ConversationTurn,
    CodeChunk, EpisodicSummary, ProjectRule, IntentCategory
)
from memory.working_memory import WorkingMemory
from memory.episodic_memory import EpisodicMemory
from memory.semantic_memory import SemanticMemory
from memory.procedural_memory import ProceduralMemory
from tracking.intent_analyzer import IntentAnalyzer
from config import MemorySystemConfig
from storage.db import MemoryDatabase


class ContextBuilder:
    """
    Assembles the final LLM-ready context from all four memory layers.
    
    The ContextBuilder is stateless — it takes references to all four 
    memory layers and assembles context on demand. It does not cache results
    because context must always reflect the latest memory state.
    
    Usage:
        ctx = builder.build(current_user_prompt)
        messages = ctx.to_api_messages()
        response = llm.chat(system=ctx.system_prompt, messages=messages)
    """

    def __init__(
        self,
        project_id: str,
        project_name: str,
        working_memory: WorkingMemory,
        episodic_memory: EpisodicMemory,
        semantic_memory: SemanticMemory,
        procedural_memory: ProceduralMemory,
        intent_analyzer: IntentAnalyzer,
        db: MemoryDatabase,
        config: Optional[MemorySystemConfig] = None,
    ):
        self.project_id = project_id
        self.project_name = project_name
        self.wm = working_memory
        self.em = episodic_memory
        self.sm = semantic_memory
        self.pm = procedural_memory
        self.intent_analyzer = intent_analyzer
        self.db = db
        self.config = config or MemorySystemConfig()
        self._budgets = self.config.token_budgets

    # ─── Main Assembly Method ─────────────────────────────────────────────────

    def build(
        self,
        current_user_prompt: str,
        force_include_files: Optional[List[str]] = None,
        include_diffs: bool = False,
    ) -> AssembledContext:
        """
        Assembles the complete context for the next LLM call.
        
        This is the primary method. Call it immediately before making an 
        LLM API call, passing the user's current prompt.
        
        Process:
        Step 1: Analyze intent (what does the user want to do?)
        Step 2: Get retrieval strategy (how hard to query each layer?)
        Step 3: Assemble L4 — rules → system prompt
        Step 4: Assemble L3 — semantic code chunks (intent-driven)
        Step 5: Assemble L2 — change log (intent-filtered)
        Step 6: Assemble L2 — episodic summaries
        Step 7: Assemble L1 — working memory turns (full, recent)
        Step 8: Generate system prompt
        Step 9: Build and return AssembledContext
        
        Args:
            current_user_prompt: The user's latest message
            force_include_files: Additional files to always include in context
                                regardless of semantic relevance
            include_diffs:       Whether to include actual diff text in 
                                change log (verbose but useful for debugging)
        
        Returns:
            AssembledContext ready for to_api_messages() call
        """
        assembly_start = datetime.utcnow()

        # ── Step 1: Intent Analysis ─────────────────────────────────────────
        intent = self.intent_analyzer.analyze(current_user_prompt)
        strategy = self.intent_analyzer.get_retrieval_strategy(intent)

        # Merge explicit file includes from caller
        if force_include_files:
            intent.target_files.extend(force_include_files)

        if self.config.debug_mode:
            print(
                f"[ContextBuilder] Intent: {intent.intent_category.value} "
                f"(confidence={intent.confidence:.2f}), "
                f"query: '{intent.search_query}'"
            )

        # ── Step 2: Retrieve from L4 (Procedural Rules) ────────────────────
        # Rules are ALWAYS included in full up to their budget
        rules_text = self.pm.format_rules_for_context(
            token_budget=self._budgets.procedural_rules,
            group_by_category=True,
        )
        injected_rules = self.pm.get_active_rules()

        # ── Step 3: Retrieve from L3 (Semantic Memory) ─────────────────────
        # Only retrieve semantic chunks if the strategy calls for it
        semantic_chunks = []
        if strategy["semantic_top_k"] > 0:
            semantic_chunks = self.sm.retrieve(
                intent=intent,
                top_k=strategy["semantic_top_k"],
                similarity_threshold=strategy["semantic_threshold"],
                token_budget=self._budgets.semantic_chunks,
            )

        if self.config.debug_mode and semantic_chunks:
            print(
                f"[ContextBuilder] Semantic: retrieved {len(semantic_chunks)} "
                f"chunks from {len(set(c.file_path for c in semantic_chunks))} files"
            )

        # ── Step 4: Retrieve from L2 (Change Log) ──────────────────────────
        change_log_text = ""
        if strategy["change_log_limit"] > 0:
            filter_files = (
                strategy["change_log_filter_files"]
                if strategy["change_log_filter_files"]
                else None
            )
            change_log_text = self.em.format_change_log_for_context(
                limit=strategy["change_log_limit"],
                filter_files=filter_files,
                include_diffs=include_diffs,
            )
            # Trim to budget
            change_log_text = self._trim_text_to_tokens(
                change_log_text,
                self._budgets.change_log
            )

        # ── Step 5: Retrieve from L2 (Episodic Summaries) ──────────────────
        episodic_text = ""
        if strategy["include_episodic"]:
            episodic_text = self.em.format_summaries_for_context(
                include_cross_session=(
                    intent.intent_category in (
                        IntentCategory.REVERT,
                        IntentCategory.FIX_BUG,
                        IntentCategory.QUESTION,
                    )
                )
            )
            episodic_text = self._trim_text_to_tokens(
                episodic_text,
                self._budgets.episodic_summary
            )

        # ── Step 6: Retrieve from L1 (Working Memory) ──────────────────────
        active_turns = self.wm.get_active_turns()
        # Trim working memory to budget
        active_turns = self._trim_turns_to_budget(
            active_turns,
            self._budgets.working_memory
        )

        # ── Step 7: Assemble system prompt ─────────────────────────────────
        system_prompt = self._build_system_prompt(
            rules_text=rules_text,
            intent=intent,
            project_stats=self.db.get_project_stats(self.project_id),
        )

        # ── Step 8: Estimate total token usage ─────────────────────────────
        total_tokens = (
            len(system_prompt) // 4
            + len(episodic_text) // 4
            + len(change_log_text) // 4
            + sum(len(c.content) // 4 for c in semantic_chunks)
            + sum(t.token_count for t in active_turns)
        )

        # ── Step 9: Build AssembledContext ──────────────────────────────────
        assembly_duration = (
            datetime.utcnow() - assembly_start
        ).total_seconds()

        context = AssembledContext(
            system_prompt=system_prompt,
            injected_rules=injected_rules,
            recent_changes_text=change_log_text,
            episodic_summaries_text=episodic_text,
            semantic_chunks=semantic_chunks,
            working_memory_turns=active_turns,
            total_token_estimate=total_tokens,
            assembly_metadata={
                "intent_category": intent.intent_category.value,
                "intent_confidence": intent.confidence,
                "search_query": intent.search_query,
                "target_files": intent.target_files,
                "target_components": intent.target_components,
                "semantic_chunks_count": len(semantic_chunks),
                "active_turns_count": len(active_turns),
                "assembly_duration_sec": round(assembly_duration, 3),
                "has_episodic_summaries": bool(episodic_text),
                "has_change_log": bool(change_log_text),
            }
        )

        if self.config.debug_mode:
            self._print_assembly_report(context)

        return context

    # ─── System Prompt Generation ─────────────────────────────────────────────

    def _build_system_prompt(
        self,
        rules_text: str,
        intent: ParsedIntent,
        project_stats: dict,
    ) -> str:
        """
        Builds the complete system prompt for the LLM.
        
        The system prompt is the most important piece of context — it 
        frames everything else the LLM receives. It has four sections:
        
        1. Role declaration: What the AI is and its core responsibility
        2. Project rules: L4 procedural memory (conventions, constraints)
        3. Current context awareness: What to do with the provided context
        4. Behavioral instructions: How to handle changes and uncertainty
        
        The behavioral instructions section is critical for reducing 
        the "breaks something when fixing something else" problem. It 
        explicitly instructs the AI to:
        a) Make ONLY the requested change
        b) Check the provided code context before assuming
        c) State explicitly what it changed and why
        d) Flag if it's uncertain about scope of change
        """
        stats_summary = ""
        if project_stats:
            changes = project_stats.get("total_file_changes", 0)
            turns = project_stats.get("total_turns", 0)
            chunks = project_stats.get("indexed_code_chunks", 0)
            stats_summary = (
                f"Project history: {turns} conversation turns, "
                f"{changes} file changes, "
                f"{chunks} indexed code chunks."
            )

        # Intent-specific behavioral instruction
        intent_instruction = self._get_intent_specific_instruction(intent)

        parts = [
            f"You are an expert AI coding assistant for the project "
            f"'{self.project_name}'.",
            "",
            "Your responsibility is to implement EXACTLY what the user requests, "
            "no more and no less. You have access to the project's full context "
            "including history, recent changes, and relevant code.",
            "",
        ]

        if rules_text:
            parts.append(rules_text)
            parts.append("")

        parts.extend([
            "## HOW TO USE THE PROVIDED CONTEXT",
            "You will receive context in this order before the conversation:",
            "1. HISTORY SUMMARY — What was accomplished in earlier turns",
            "2. RECENT FILE CHANGES — The last N files that were modified",
            "3. RELEVANT CODE CONTEXT — Code chunks most relevant to current task",
            "",
            "Read ALL provided context before generating any code.",
            "The code context shows the CURRENT state of the codebase.",
            "The change log shows WHAT WAS RECENTLY MODIFIED.",
            "",
        ])

        if stats_summary:
            parts.append(stats_summary)
            parts.append("")

        parts.extend([
            "## BEHAVIORAL RULES",
            "1. SURGICAL CHANGES: Modify ONLY what the user requested. "
               "Do not refactor, rename, or restructure anything else.",
            "2. VERIFY BEFORE WRITING: If the user says 'the X component', "
               "find it in the provided code context before assuming its structure.",
            "3. PRESERVE FUNCTIONALITY: If you modify a function, preserve "
               "all its existing behavior unless told otherwise.",
            "4. STATE WHAT YOU CHANGED: After each response, briefly list "
               "which files were modified and what was changed in each.",
            "5. FLAG UNCERTAINTY: If you are unsure about scope, ask ONE "
               "clarifying question rather than guessing and changing too much.",
        ])

        if intent_instruction:
            parts.append("")
            parts.append(f"## CURRENT TASK GUIDANCE")
            parts.append(intent_instruction)

        return "\n".join(parts)

    def _get_intent_specific_instruction(
        self, intent: ParsedIntent
    ) -> str:
        """
        Returns additional behavioral instruction specific to the detected intent.
        
        These instructions are injected only when relevant — they add
        extra behavioral constraints for the specific type of action
        the user is about to request.
        """
        instructions = {
            IntentCategory.FIX_BUG: (
                "You are fixing a bug. Focus on the minimal change that resolves "
                "the issue. Check the change log to see if this was already "
                "attempted before. Do not change unrelated code while fixing."
            ),
            IntentCategory.REVERT: (
                "The user wants to undo a previous change. Check the RECENT "
                "FILE CHANGES section carefully to identify exactly what was "
                "changed and restore the previous state. Confirm with the user "
                "before reverting if the scope is ambiguous."
            ),
            IntentCategory.ADD_FEATURE: (
                "You are adding a new feature. Check the RELEVANT CODE CONTEXT "
                "to understand existing patterns and follow them consistently. "
                "Do not modify existing functionality — only add new code."
            ),
            IntentCategory.REFACTOR: (
                "You are refactoring code. The external behavior must be identical "
                "after your changes. Tests (if any) should still pass. "
                "Document what changed and why."
            ),
            IntentCategory.MODIFY_EXISTING: (
                "You are modifying existing functionality. Find the relevant "
                "code in the RELEVANT CODE CONTEXT section first, then make "
                "the minimum change needed. Preserve all other behavior."
            ),
        }
        return instructions.get(intent.intent_category, "")

    # ─── Token Budget Enforcement ─────────────────────────────────────────────

    def _trim_turns_to_budget(
        self,
        turns: List[ConversationTurn],
        token_budget: int,
    ) -> List[ConversationTurn]:
        """
        Trims the working memory turns to fit within the token budget.
        
        Trimming strategy:
        - Always keep the MOST RECENT turns (they're most relevant)
        - Remove oldest turns first when over budget
        - Never remove the user's current (last) turn
        
        This is a secondary safety net — ideally WorkingMemory already 
        manages the window size, but budget enforcement here catches edge
        cases where very long turns individually exceed the budget.
        """
        if not turns:
            return []

        used = 0
        result = []

        # Iterate from most recent to oldest
        for turn in reversed(turns):
            turn_tokens = turn.token_count or (len(turn.content) // 4)
            if used + turn_tokens <= token_budget:
                result.insert(0, turn)  # Prepend to maintain chronological order
                used += turn_tokens
            else:
                if not result:
                    # Budget is so tight we can't even fit the most recent turn
                    # Include it anyway — it's the current conversation context
                    result.insert(0, turn)
                # Older turns that don't fit are simply omitted
                # They should be in episodic memory anyway

        return result

    def _trim_text_to_tokens(
        self, text: str, token_budget: int
    ) -> str:
        """
        Trims a text string to fit within a token budget.
        
        For multi-section text (like change logs or episodic summaries),
        this trim removes WHOLE SECTIONS from the bottom rather than 
        cutting mid-sentence. A section is identified by double-newline
        separation.
        
        This produces much cleaner truncation than a raw character slice.
        Example:
            Input (3 sections, 500 token budget exceeded):
                [Section 1: 200 tokens] ← kept
                [Section 2: 200 tokens] ← kept  
                [Section 3: 200 tokens] ← removed (budget: 400)
            
            Output: Section 1 + Section 2
        """
        if not text:
            return ""

        estimated_tokens = len(text) // 4
        if estimated_tokens <= token_budget:
            return text  # Already fits

        # Try section-level trimming first
        sections = text.split("\n\n")
        result_sections = []
        used_tokens = 0

        for section in sections:
            section_tokens = len(section) // 4
            if used_tokens + section_tokens <= token_budget:
                result_sections.append(section)
                used_tokens += section_tokens
            else:
                # Remaining sections won't fit — stop here
                if result_sections:
                    result_sections.append(
                        "[... earlier history truncated due to context limit ...]"
                    )
                break

        if result_sections:
            return "\n\n".join(result_sections)

        # Fallback: hard character slice
        max_chars = token_budget * 4
        return text[:max_chars] + "\n[... truncated ...]"

    # ─── Debug Reporting ──────────────────────────────────────────────────────

    def _print_assembly_report(self, ctx: AssembledContext) -> None:
        """
        Prints a detailed breakdown of the assembled context for debugging.
        Shows exactly how many tokens each layer contributed.
        """
        m = ctx.assembly_metadata
        sp_tokens = len(ctx.system_prompt) // 4
        ep_tokens = len(ctx.episodic_summaries_text) // 4
        cl_tokens = len(ctx.recent_changes_text) // 4
        sc_tokens = sum(len(c.content) // 4 for c in ctx.semantic_chunks)
        wm_tokens = sum(t.token_count for t in ctx.working_memory_turns)

        print("\n[ContextBuilder] ══ Assembly Report ══")
        print(f"  Intent:           {m['intent_category']} "
              f"(conf={m['intent_confidence']:.2f})")
        print(f"  Target files:     {m['target_files']}")
        print(f"  Target components:{m['target_components']}")
        print(f"  Search query:     '{m['search_query']}'")
        print(f"  ─────────────────────────────────")
        print(f"  L4 System prompt: {sp_tokens:>6} tokens")
        print(f"  L2 Episodic:      {ep_tokens:>6} tokens")
        print(f"  L2 Change log:    {cl_tokens:>6} tokens")
        print(f"  L3 Semantic:      {sc_tokens:>6} tokens "
              f"({m['semantic_chunks_count']} chunks)")
        print(f"  L1 Working mem:   {wm_tokens:>6} tokens "
              f"({m['active_turns_count']} turns)")
        print(f"  ─────────────────────────────────")
        print(f"  TOTAL ESTIMATE:   {ctx.total_token_estimate:>6} tokens")
        print(f"  Assembly time:    {m['assembly_duration_sec']}s")
        print("═══════════════════════════════════\n")

    def get_context_preview(
        self, current_user_prompt: str
    ) -> dict:
        """
        Returns a preview of what context would be assembled WITHOUT
        actually making any database queries (uses cached/estimated data).
        
        Useful for showing the user "here's what the AI will know" before
        a potentially expensive operation. Also used in tests to verify 
        the context assembly logic without needing a full project.
        """
        intent = self.intent_analyzer.analyze(current_user_prompt)
        strategy = self.intent_analyzer.get_retrieval_strategy(intent)
        wm_stats = self.wm.get_window_stats()

        return {
            "detected_intent": intent.intent_category.value,
            "confidence": intent.confidence,
            "will_search_semantic": strategy["semantic_top_k"] > 0,
            "semantic_k": strategy["semantic_top_k"],
            "will_include_change_log": strategy["change_log_limit"] > 0,
            "change_log_limit": strategy["change_log_limit"],
            "will_include_episodic": strategy["include_episodic"],
            "target_files": intent.target_files,
            "target_components": intent.target_components,
            "search_query": intent.search_query,
            "working_memory_state": wm_stats,
        }
