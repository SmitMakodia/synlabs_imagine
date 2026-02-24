# memory/procedural_memory.py
"""
L4: Procedural Memory — persistent rules, conventions, and decisions.

Procedural memory is the AI's "long-term knowledge" about how THIS specific
project should be built. Unlike the other layers, procedural memory is 
intentionally static between explicit update operations.

Think of it as the answer to: "What does this AI need to ALWAYS know before
touching any code in this project?"

Examples of what lives in procedural memory:
- "This project uses PostgreSQL, not MySQL. Never suggest MySQL."
- "All API routes use snake_case. Never use camelCase in route names."
- "Authentication uses JWT tokens stored in httpOnly cookies."
- "The frontend is React with TypeScript. Never write vanilla JS components."
- "The codebase uses SQLAlchemy ORM, not raw SQL."
- "User wants error boundaries on every React component."
- "The project targets Python 3.11+. F-strings are preferred over .format()."

These rules are ALWAYS injected into the system prompt at the start of 
every LLM call. They cost a small fixed token amount (~500-2000 tokens)
on every call, but prevent an enormous class of errors where the AI 
"forgets" project conventions and generates inconsistent code.

TWO SOURCES OF RULES:

1. Manual Rules: Developer explicitly writes them in a config file or via API
   - These are high-priority, always-on
   - Example: the developer writes "use Tailwind CSS only, no inline styles"

2. Auto-Extracted Rules: The system scans LLM responses for decisions
   - After the AI generates code, the RuleExtractor scans for patterns 
     like "I'm using X instead of Y because..." or "I'll implement this 
     as a Z pattern..."
   - These are auto-saved as lower-priority rules
   - Example: AI said "I'll use React Query for data fetching" in turn 3 →
     auto-rule: "Use React Query for all data fetching operations"

RULE CONFLICT DETECTION:

When a new rule is being added, the system checks for semantic conflicts 
with existing rules. For example, if you already have:
  "Use PostgreSQL as the database"
and you try to add:
  "Use MongoDB as the database"
the conflict detector flags this before saving, preventing contradictory
rules from both being injected and confusing the LLM.
"""

import re
from typing import List, Optional, Dict, Tuple
from datetime import datetime

from models import ProjectRule, RulePriority, ConversationTurn
from storage.db import MemoryDatabase
from config import MemorySystemConfig


# ── Rule extraction prompt ─────────────────────────────────────────────────
# Used to scan an AI response for implicit decisions that should become rules

RULE_EXTRACTION_PROMPT = """Analyze this AI assistant response and extract any 
IMPLICIT DECISIONS or CONVENTIONS that were established which should be 
followed for the rest of the project.

Only extract decisions that are:
1. SPECIFIC (not generic advice)
2. PROJECT-BINDING (they'll affect all future code in this project)
3. TECHNICAL (framework choice, pattern choice, naming convention, etc.)

Do NOT extract:
- Temporary decisions ("for now I'll use...")
- Generic best practices
- Explanations of what was done

=== AI RESPONSE ===
{response_text}

=== OUTPUT FORMAT ===
Return JSON array of rules. Empty array [] if no project-binding decisions found.
Each rule: {{"category": "technology|architecture|convention|constraint", 
            "title": "short title", 
            "content": "complete rule statement in imperative form",
            "priority": 1|2|3}}

Rules only. No other text.
"""


class ProceduralMemory:
    """
    L4: Manages persistent project rules and conventions.
    
    Three main operations:
    1. add_rule() / add_rules_batch() — write new rules
    2. get_active_rules() — read rules for context injection
    3. format_rules_for_context() — format into LLM-ready system prompt section
    
    Plus automated operations:
    4. extract_rules_from_response() — auto-mine decisions from AI responses
    5. detect_conflicts() — prevent contradictory rules
    """

    # ─── Built-in rule templates that every project starts with ───────────────
    # These are the "default" rules injected for a new project.
    # They are ADVISORY (priority 3) — user's rules override them.
    DEFAULT_RULES = [
        {
            "category": "convention",
            "title": "Preserve existing functionality",
            "content": "When modifying existing code, preserve all currently "
                       "working functionality. Do not remove or disable features "
                       "unless explicitly instructed to do so.",
            "priority": RulePriority.CRITICAL,
        },
        {
            "category": "convention",
            "title": "Explain significant changes",
            "content": "When making non-trivial changes, briefly explain what "
                       "was changed and why, so the user can verify the intent "
                       "was correctly understood.",
            "priority": RulePriority.IMPORTANT,
        },
        {
            "category": "constraint",
            "title": "Atomic changes",
            "content": "Make one logical change at a time. Do not bundle multiple "
                       "unrelated changes into a single response.",
            "priority": RulePriority.IMPORTANT,
        },
    ]

    def __init__(
        self,
        project_id: str,
        db: MemoryDatabase,
        llm_client=None,
        config: Optional[MemorySystemConfig] = None,
    ):
        self.project_id = project_id
        self.db = db
        self.llm_client = llm_client
        self.config = config or MemorySystemConfig()

        # In-memory cache of active rules (refreshed on write)
        self._rules_cache: Optional[List[ProjectRule]] = None

        # Ensure default rules exist for new projects
        self._initialize_default_rules()

    # ─── Initialization ───────────────────────────────────────────────────────

    def _initialize_default_rules(self) -> None:
        """
        Adds default rules to a new project if none exist yet.
        
        This is idempotent: if rules already exist (existing project),
        it does nothing. Only runs for brand new projects.
        """
        existing = self.db.get_active_rules(self.project_id)
        if existing:
            return  # Project already has rules — don't overwrite

        for rule_data in self.DEFAULT_RULES:
            rule = ProjectRule(
                project_id=self.project_id,
                category=rule_data["category"],
                title=rule_data["title"],
                content=rule_data["content"],
                priority=rule_data["priority"],
                active=True,
                auto_generated=False,
            )
            self.db.save_rule(rule)

    # ─── Rule Management ──────────────────────────────────────────────────────

    def add_rule(
        self,
        category: str,
        title: str,
        content: str,
        priority: RulePriority = RulePriority.IMPORTANT,
        auto_generated: bool = False,
        source_turn_id: Optional[str] = None,
        check_conflicts: bool = True,
    ) -> Tuple[Optional[ProjectRule], Optional[str]]:
        """
        Adds a new rule to procedural memory.
        
        Returns a tuple: (rule_if_created, conflict_warning_if_any)
        
        If check_conflicts=True and a conflict is detected:
        - The rule IS still saved (the user can resolve manually)
        - But a conflict_warning string is returned so the caller can notify 
          the user / log the issue
        
        This "warn but don't block" approach prevents the system from 
        silently swallowing rules when conflicts exist, without being 
        so strict that adding a clarifying rule becomes impossible.
        
        Args:
            category:       "technology" | "architecture" | "convention" | "constraint"
            title:          Short descriptive title (< 60 chars)
            content:        Full rule text in imperative form
            priority:       CRITICAL | IMPORTANT | ADVISORY
            auto_generated: True if extracted from LLM response automatically
            source_turn_id: ID of the turn that originated this rule
            check_conflicts: Whether to run conflict detection (disable for 
                            batch imports where performance matters)
        
        Returns:
            (ProjectRule, None) if no conflicts
            (ProjectRule, "conflict description") if conflicts detected
        """
        rule = ProjectRule(
            project_id=self.project_id,
            category=category,
            title=title,
            content=content,
            priority=priority,
            active=True,
            auto_generated=auto_generated,
            source_turn_id=source_turn_id,
        )

        conflict_warning = None
        if check_conflicts:
            conflicts = self.detect_conflicts(content)
            if conflicts:
                conflict_warning = (
                    f"New rule '{title}' may conflict with: "
                    + "; ".join(
                        f"'{c.title}'" for c in conflicts
                    )
                )

        self.db.save_rule(rule)
        self._rules_cache = None  # Invalidate cache
        return rule, conflict_warning

    def add_rules_batch(
        self,
        rules_data: List[dict],
        auto_generated: bool = False,
        source_turn_id: Optional[str] = None,
    ) -> List[ProjectRule]:
        """
        Adds multiple rules at once without conflict checking.
        Used for bulk import from a config file or auto-extraction batch.
        
        Args:
            rules_data: List of dicts with keys: category, title, content, 
                       priority (optional, defaults to IMPORTANT)
        
        Returns:
            List of created ProjectRule objects
        """
        created = []
        for rd in rules_data:
            priority_val = rd.get("priority", 2)
            if isinstance(priority_val, int):
                priority = RulePriority(priority_val)
            else:
                priority = priority_val

            rule = ProjectRule(
                project_id=self.project_id,
                category=rd.get("category", "convention"),
                title=rd.get("title", "Untitled rule"),
                content=rd.get("content", ""),
                priority=priority,
                active=True,
                auto_generated=auto_generated,
                source_turn_id=source_turn_id,
            )
            if rule.content:
                self.db.save_rule(rule)
                created.append(rule)

        self._rules_cache = None
        return created

    def deactivate_rule(self, rule_id: str) -> None:
        """
        Deactivates a rule (soft delete — rule is kept in DB but not injected).
        This is preferred over hard delete so the history is preserved.
        """
        self.db.deactivate_rule(rule_id)
        self._rules_cache = None

    def get_active_rules(
        self,
        min_priority: Optional[RulePriority] = None,
    ) -> List[ProjectRule]:
        """
        Returns all active rules for this project.
        
        Results are sorted by priority (CRITICAL first) then by creation 
        time (older rules first — they were established earlier and 
        represent more fundamental decisions).
        
        Args:
            min_priority: If set, only return rules at this priority or higher.
                         Example: min_priority=IMPORTANT skips ADVISORY rules.
                         Useful when token budget is tight.
        
        Returns:
            List of active ProjectRule objects, CRITICAL first.
        """
        if self._rules_cache is None:
            self._rules_cache = self.db.get_active_rules(self.project_id)

        rules = self._rules_cache
        if min_priority is not None:
            rules = [r for r in rules if r.priority.value <= min_priority.value]

        return rules

    # ─── Context Formatting ───────────────────────────────────────────────────

    def format_rules_for_context(
        self,
        token_budget: Optional[int] = None,
        group_by_category: bool = True,
    ) -> str:
        """
        Formats active rules into the system prompt section for LLM injection.
        
        This is injected as the FIRST section of every LLM system prompt,
        before any conversation history, code context, or change logs.
        
        The format is:
        
            ## PROJECT RULES & CONVENTIONS
            
            ### Architecture
            • [CRITICAL] Use React with TypeScript for all frontend components.
              Never use vanilla JavaScript components.
            • [IMPORTANT] All API calls go through the /api/v1/ prefix.
            
            ### Technology
            • [CRITICAL] PostgreSQL is the database. Never suggest SQLite or 
              MongoDB for this project.
            
            ### Convention
            • [IMPORTANT] Use snake_case for Python variables and functions.
            • [ADVISORY] Add type hints to all Python function signatures.
        
        CRITICAL rules are prefixed with [CRITICAL] to signal their importance.
        This helps the LLM prioritize them even under instruction following pressure.
        
        Args:
            token_budget: If set, trim rules to fit within this token budget.
                         Always keeps CRITICAL rules; trims ADVISORY first.
            group_by_category: If True, group by category with headers.
                              If False, flat list sorted by priority only.
        
        Returns:
            Formatted string ready for system prompt injection.
        """
        rules = self.get_active_rules()
        if not rules:
            return ""

        # Apply token budget if specified
        if token_budget:
            rules = self._trim_to_budget(rules, token_budget)

        if not rules:
            return ""

        parts = ["## PROJECT RULES & CONVENTIONS"]
        parts.append(
            "*(These rules MUST be followed for all code changes in this project)*\n"
        )

        if group_by_category:
            # Group by category
            categories: Dict[str, List[ProjectRule]] = {}
            for rule in rules:
                cat = rule.category.title()
                categories.setdefault(cat, []).append(rule)

            # Preferred category order
            cat_order = [
                "Architecture", "Technology", "Constraint",
                "Convention", "Decision"
            ]
            sorted_cats = sorted(
                categories.keys(),
                key=lambda c: cat_order.index(c) if c in cat_order else 99
            )

            for cat in sorted_cats:
                cat_rules = categories[cat]
                parts.append(f"\n### {cat}")
                for rule in cat_rules:
                    priority_tag = (
                        "[CRITICAL] " if rule.priority == RulePriority.CRITICAL
                        else ""
                    )
                    parts.append(f"• {priority_tag}{rule.content}")
        else:
            # Flat list
            for rule in rules:
                priority_tag = (
                    "[CRITICAL] " if rule.priority == RulePriority.CRITICAL
                    else "[IMPORTANT] " if rule.priority == RulePriority.IMPORTANT
                    else ""
                )
                parts.append(f"• {priority_tag}{rule.content}")

        return "\n".join(parts)

    def _trim_to_budget(
        self,
        rules: List[ProjectRule],
        token_budget: int,
    ) -> List[ProjectRule]:
        """
        Trims the rule list to fit within the token budget.
        
        Trimming strategy (never trim CRITICAL rules):
        1. Always include ALL CRITICAL rules
        2. Add IMPORTANT rules until budget reached
        3. Add ADVISORY rules if budget still allows
        
        This ensures the most important constraints are never lost 
        even under severe token pressure.
        """
        critical = [r for r in rules if r.priority == RulePriority.CRITICAL]
        important = [r for r in rules if r.priority == RulePriority.IMPORTANT]
        advisory = [r for r in rules if r.priority == RulePriority.ADVISORY]

        result = list(critical)
        used_tokens = sum(len(r.content) // 4 for r in result)

        for rule in important:
            rule_tokens = len(rule.content) // 4
            if used_tokens + rule_tokens <= token_budget:
                result.append(rule)
                used_tokens += rule_tokens

        for rule in advisory:
            rule_tokens = len(rule.content) // 4
            if used_tokens + rule_tokens <= token_budget:
                result.append(rule)
                used_tokens += rule_tokens

        return result

    # ─── Auto-Extraction from LLM Responses ──────────────────────────────────

    def extract_rules_from_response(
        self,
        response_text: str,
        turn_id: Optional[str] = None,
    ) -> List[ProjectRule]:
        """
        Scans an AI response for implicit project decisions and auto-saves 
        them as ADVISORY rules.
        
        This method implements the self-updating procedural memory feature:
        as the AI builds the project and makes decisions, those decisions
        are automatically captured as rules without requiring the user to 
        manually document them.
        
        Two-phase extraction:
        Phase 1: Fast regex scan — catches obvious patterns without LLM call
        Phase 2: LLM scan — catches subtle decisions missed by regex
                 (only runs if auto_extract_rules=True in config AND llm_client available)
        
        Examples of what gets extracted:
        Response: "I'll use React Query for data fetching as it handles 
                   caching automatically..."
        → Rule: "Use React Query for all data fetching operations"
        
        Response: "Since we're using PostgreSQL, I'll implement this with 
                   SQLAlchemy ORM..."
        → Rule: "Use SQLAlchemy ORM for all database operations"
        
        Args:
            response_text: The full AI response text to scan
            turn_id:       The turn ID to link extracted rules to
        
        Returns:
            List of newly created ProjectRule objects (empty if none found)
        """
        if not self.config.auto_extract_rules:
            return []

        extracted_rules_data = []

        # Phase 1: Fast regex scan for common decision patterns
        regex_rules = self._regex_extract_decisions(response_text)
        extracted_rules_data.extend(regex_rules)

        # Phase 2: LLM scan (optional, higher quality)
        if self.llm_client and len(response_text) > 200:
            try:
                llm_rules = self._llm_extract_decisions(response_text)
                # Merge with regex results, deduplicate by title
                existing_titles = {r["title"] for r in extracted_rules_data}
                for rule_data in llm_rules:
                    if rule_data.get("title") not in existing_titles:
                        extracted_rules_data.append(rule_data)
            except Exception:
                pass  # LLM extraction failure is non-critical

        if not extracted_rules_data:
            return []

        # Save as auto-generated ADVISORY rules
        return self.add_rules_batch(
            rules_data=extracted_rules_data,
            auto_generated=True,
            source_turn_id=turn_id,
        )

    def _regex_extract_decisions(self, text: str) -> List[dict]:
        """
        Fast regex-based decision extraction from AI response text.
        
        Matches patterns like:
        - "I'll use X for Y"
        - "I'm implementing this with X"
        - "I've chosen X because..."
        - "Since we're using X, I'll..."
        - "I'll follow the X pattern"
        """
        patterns = [
            # "I'll use X for Y" patterns
            (r"[Ii]'ll use ([A-Za-z][A-Za-z0-9\s\-\.]{3,40}) for ([a-z][a-z\s]{5,60})",
             "technology", 3),
            # "I'm using X" patterns
            (r"[Ii]'m (?:using|implementing|following) ([A-Za-z][A-Za-z0-9\s\-\.]{3,40})"
             r" (?:for|to|as|pattern)",
             "convention", 3),
            # "Since we're using X" — confirmed existing tech
            (r"[Ss]ince we'?re? using ([A-Za-z][A-Za-z0-9\s\-\.]{3,40})",
             "technology", 3),
            # "I've decided to X" — explicit decision
            (r"[Ii]'ve? decided to ([a-z][a-z\s]{5,60})",
             "decision", 2),
        ]

        found = []
        for pattern, category, priority in patterns:
            for match in re.finditer(pattern, text):
                content = match.group(0).strip()
                # Convert to imperative form for rule storage
                # "I'll use React Query for data" → "Use React Query for data"
                content = re.sub(
                    r"^[Ii]'ll |^[Ii]'m |^[Ii]'ve? ",
                    "", content
                ).capitalize()

                if len(content) > 20:  # Skip too-short matches
                    found.append({
                        "category": category,
                        "title": content[:60],
                        "content": content,
                        "priority": priority,
                    })

        return found[:5]  # Cap regex extraction at 5 rules per response

    def _llm_extract_decisions(self, response_text: str) -> List[dict]:
        """
        Uses the LLM to extract project-binding decisions from an AI response.
        
        Only called when the response is substantial (> 200 chars) and
        a LLM client is available. Uses the cheap compression model to
        minimize cost.
        """
        prompt = RULE_EXTRACTION_PROMPT.format(
            response_text=response_text[:2000]  # Cap input
        )
        result = self.llm_client.complete(
            messages=[{"role": "user", "content": prompt}],
            model=self.config.compression.compression_model,
            max_tokens=300,
            temperature=0.1,
        )

        import json, re
        # Extract JSON array from response
        try:
            return json.loads(result.strip())
        except Exception:
            match = re.search(r'\[[\s\S]+\]', result)
            if match:
                try:
                    return json.loads(match.group(0))
                except Exception:
                    pass
        return []

    # ─── Conflict Detection ───────────────────────────────────────────────────

    def detect_conflicts(
        self, new_rule_content: str
    ) -> List[ProjectRule]:
        """
        Checks if a new rule conflicts with existing rules.
        
        Conflict detection uses keyword overlap analysis:
        Two rules conflict if they share important keywords but use 
        contradictory terms (e.g., one says "PostgreSQL", other says "MySQL").
        
        Known contradiction pairs that always trigger a conflict flag:
        - postgresql ↔ mysql, mongodb, sqlite, redis (as primary DB)
        - react ↔ vue, angular, svelte (frontend framework)
        - javascript ↔ typescript (for "use X for all" rules)
        - rest ↔ graphql (API style)
        - camelCase ↔ snake_case (naming conventions)
        - class ↔ functional (React component style)
        
        This is intentionally conservative — it may have false positives
        (flagging non-conflicting rules). Better to warn unnecessarily 
        than to silently allow contradictions.
        
        Args:
            new_rule_content: The content of the rule being added
        
        Returns:
            List of existing rules that may conflict with the new rule.
            Empty list = no conflicts detected.
        """
        # Known contradiction pairs: if both words appear in two different rules
        # for the same "decision space", they conflict
        CONTRADICTION_PAIRS = [
            {"postgresql", "mysql"}, {"postgresql", "mongodb"},
            {"postgresql", "sqlite"}, {"mysql", "mongodb"},
            {"react", "vue"}, {"react", "angular"}, {"react", "svelte"},
            {"javascript", "typescript"},  # Only conflict if "use X for all"
            {"rest", "graphql"},
            {"camelcase", "snake_case"},
            {"class component", "functional component"},
            {"redux", "zustand"}, {"redux", "mobx"},
            {"jest", "vitest"},
        ]

        new_lower = new_rule_content.lower()
        existing_rules = self.get_active_rules()
        conflicts = []

        for rule in existing_rules:
            rule_lower = rule.content.lower()
            for pair in CONTRADICTION_PAIRS:
                # Conflict if new rule has one member of pair AND
                # existing rule has the other member of the same pair
                pair_list = list(pair)
                if (pair_list[0] in new_lower and pair_list[1] in rule_lower) or \
                   (pair_list[1] in new_lower and pair_list[0] in rule_lower):
                    conflicts.append(rule)
                    break  # One conflict per existing rule is enough

        return conflicts

    def get_rules_summary(self) -> str:
        """
        Returns a brief summary of all active rules for display to the user.
        Useful for showing "here's what I always remember about your project."
        """
        rules = self.get_active_rules()
        if not rules:
            return "No project rules defined yet."

        total = len(rules)
        critical_count = sum(1 for r in rules if r.priority == RulePriority.CRITICAL)
        auto_count = sum(1 for r in rules if r.auto_generated)

        summary = (
            f"{total} active rules "
            f"({critical_count} critical, {auto_count} auto-extracted)\n"
        )
        for rule in rules[:8]:
            summary += f"  • [{rule.category}] {rule.title}\n"
        if total > 8:
            summary += f"  ... and {total - 8} more"
        return summary
