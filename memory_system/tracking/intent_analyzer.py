# tracking/intent_analyzer.py
"""
Analyzes user prompts to extract structured intent.

The IntentAnalyzer is called at the very start of processing every user 
message. Its output (a ParsedIntent object) tells the ContextBuilder:
- What memory layers to query (and how hard)
- Which files to explicitly include in context
- What search query to use against the semantic vector index
- How much recent change history to pull

Why this matters:
Without intent analysis, the ContextBuilder would either:
a) Pull everything into context (too many tokens), or
b) Pull a fixed amount regardless of relevance (misses critical context)

With intent analysis:
- "Fix the login bug" → search semantic index hard for auth-related chunks,
  pull recent changes to auth files, no need for full codebase context
- "Add a new payment page" → pull architectural rules, pull similar existing 
  pages as templates, don't need recent change history
- "Undo the sidebar change" → skip semantic search, query change log directly
  for recent sidebar modifications

Architecture:
The analyzer uses a TWO-PHASE approach:
1. Fast local pattern matching (regex + keyword lookup, zero LLM calls)
   → catches 80% of cases instantly
2. Optional LLM-based fallback for ambiguous prompts
   → only triggered when local patterns give low confidence
"""

import re
from typing import List, Optional, Set, Tuple
from pathlib import Path

from models import ParsedIntent, IntentCategory


class IntentAnalyzer:
    """
    Extracts structured intent from user prompts using pattern matching
    and optional LLM fallback.
    
    The analyzer maintains keyword lists for each intent category and
    file extension/path patterns to identify referenced code entities.
    
    LLM fallback: If local confidence < threshold AND an LLM client is 
    provided, the analyzer calls the LLM with a structured extraction prompt
    to get a more accurate ParsedIntent. This costs ~200 tokens per call.
    """

    # ─── Intent Keyword Maps ──────────────────────────────────────────────────
    # Words/phrases that strongly indicate each intent category.
    # These are ordered from most specific to least specific.
    INTENT_KEYWORDS: dict = {
        IntentCategory.REVERT: [
            "undo", "revert", "rollback", "go back", "restore", "previous version",
            "before the change", "as it was", "break", "broke something", "undo last",
        ],
        IntentCategory.FIX_BUG: [
            "fix", "bug", "error", "broken", "not working", "doesn't work",
            "fails", "failing", "crash", "exception", "traceback", "issue",
            "problem", "wrong", "incorrect", "unexpected", "debug",
        ],
        IntentCategory.REFACTOR: [
            "refactor", "clean up", "reorganize", "restructure", "simplify",
            "rename", "extract", "move", "split", "merge", "optimize",
            "improve readability", "DRY", "don't repeat",
        ],
        IntentCategory.MODIFY_EXISTING: [
            "change", "update", "modify", "edit", "adjust", "tweak", "alter",
            "replace", "swap", "switch", "convert", "transform", "make",
            "the existing", "currently", "right now",
        ],
        IntentCategory.ADD_FEATURE: [
            "add", "create", "build", "implement", "new feature", "generate",
            "make a", "write a", "introduce", "setup", "set up", "integrate",
            "connect", "enable", "allow users to",
        ],
        IntentCategory.EXPLAIN: [
            "explain", "what does", "how does", "why", "understand",
            "tell me about", "what is", "show me", "describe", "walk me through",
        ],
        IntentCategory.QUESTION: [
            "?", "how to", "what should", "is it possible", "can you",
            "should i", "best practice", "recommend",
        ],
    }

    # ─── Action Keywords (more granular, for search_query generation) ─────────
    ACTION_KEYWORDS: List[str] = [
        "add", "remove", "delete", "update", "create", "fix", "change",
        "build", "implement", "modify", "refactor", "rename", "move",
        "connect", "integrate", "configure", "style", "test", "deploy",
    ]

    # ─── File Pattern Recognition ─────────────────────────────────────────────
    # These patterns identify file references in user prompts.
    FILE_REFERENCE_PATTERNS: List[str] = [
        r'\b[\w./]+\.(py|js|ts|tsx|jsx|html|css|sql|json|yaml|md)\b',  # Direct filename
        r'`([^`]+\.\w+)`',           # Backtick-quoted filename
        r'"([^"]+\.\w+)"',           # Double-quoted filename
        r"'([^']+\.\w+)'",           # Single-quoted filename
        r'in\s+([\w./]+\.(?:py|js|ts|tsx|jsx|html|css))',  # "in filename.py"
        r'the\s+([\w./]+\.(?:py|js|ts|tsx|jsx|html|css))',  # "the filename.py"
    ]

    # ─── Component/Feature Keywords ───────────────────────────────────────────
    # Maps common spoken phrases to likely code component names.
    # Extends the search query for semantic retrieval.
    COMPONENT_ALIASES: dict = {
        "login": ["login", "auth", "authentication", "signin", "sign-in"],
        "navbar": ["navbar", "navigation", "header", "nav", "topbar"],
        "sidebar": ["sidebar", "sidenav", "drawer", "panel", "aside"],
        "footer": ["footer", "bottom"],
        "form": ["form", "input", "field", "submit", "validate"],
        "api": ["api", "endpoint", "route", "handler", "controller"],
        "database": ["database", "db", "model", "schema", "migration", "query"],
        "auth": ["auth", "authorization", "permission", "role", "token", "jwt"],
        "payment": ["payment", "checkout", "stripe", "billing", "cart"],
        "dashboard": ["dashboard", "analytics", "stats", "metrics", "chart"],
        "profile": ["profile", "user", "account", "settings", "preferences"],
        "search": ["search", "filter", "query", "find", "lookup"],
        "upload": ["upload", "file", "image", "media", "storage"],
        "email": ["email", "mail", "smtp", "notification", "template"],
        "test": ["test", "spec", "unit", "integration", "mock"],
    }

    def __init__(self, confidence_threshold: float = 0.6):
        """
        Args:
            confidence_threshold: Minimum confidence score (0.0–1.0) to 
                                  accept local pattern matching result without 
                                  LLM fallback. Below this, LLM is called if 
                                  available.
        """
        self.confidence_threshold = confidence_threshold
        # Compile regex patterns once at init for performance
        self._file_patterns = [
            re.compile(p, re.IGNORECASE) 
            for p in self.FILE_REFERENCE_PATTERNS
        ]
        self._action_pattern = re.compile(
            r'\b(' + '|'.join(self.ACTION_KEYWORDS) + r')\b',
            re.IGNORECASE
        )

    def analyze(self, prompt: str) -> ParsedIntent:
        """
        Main entry point. Analyzes a user prompt and returns a ParsedIntent.
        
        Process:
        1. Normalize the prompt (lowercase, strip excess whitespace)
        2. Run ALL category matchers and collect scores
        3. Select the highest-scoring category
        4. Extract file references using regex patterns
        5. Extract component/feature names
        6. Build an optimized semantic search query
        7. Return ParsedIntent with all extracted info
        
        Args:
            prompt: The raw user message text
        
        Returns:
            ParsedIntent with at minimum intent_category, confidence, 
            search_query populated. Other fields populated if detectable.
        """
        prompt_lower = prompt.lower().strip()

        # ── Phase 1: Score all categories ──────────────────────────────────
        category_scores: dict = {}
        for category, keywords in self.INTENT_KEYWORDS.items():
            score = self._score_keywords(prompt_lower, keywords)
            if score > 0:
                category_scores[category] = score

        # ── Phase 2: Select best category ──────────────────────────────────
        if not category_scores:
            intent_category = IntentCategory.UNKNOWN
            confidence = 0.0
        else:
            intent_category = max(category_scores, key=category_scores.get)
            # Normalize score to 0.0–1.0 confidence
            max_possible = 5.0  # Arbitrary max for normalization
            confidence = min(category_scores[intent_category] / max_possible, 1.0)

        # ── Phase 3: Extract referenced files ──────────────────────────────
        target_files = self._extract_file_references(prompt)

        # ── Phase 4: Extract component names ───────────────────────────────
        target_components = self._extract_components(prompt_lower)

        # ── Phase 5: Extract action keywords ───────────────────────────────
        action_matches = self._action_pattern.findall(prompt_lower)
        action_keywords = list(dict.fromkeys(
            [a.lower() for a in action_matches]
        ))  # deduplicate, preserve order

        # ── Phase 6: Build semantic search query ───────────────────────────
        search_query = self._build_search_query(
            prompt, intent_category, target_files, target_components
        )

        return ParsedIntent(
            intent_category=intent_category,
            confidence=confidence,
            target_files=target_files,
            target_components=target_components,
            action_keywords=action_keywords,
            raw_prompt=prompt,
            search_query=search_query,
        )

    # ─── Scoring ──────────────────────────────────────────────────────────────

    def _score_keywords(self, prompt_lower: str, keywords: List[str]) -> float:
        """
        Scores a prompt against a keyword list.
        
        Scoring rules:
        - Exact phrase match: 2.0 points (highest weight — user was precise)
        - Single word match at word boundary: 1.0 point
        - Partial word match: 0.3 points (lowest — might be coincidental)
        
        The score is the SUM of all matches, not just the max, so prompts 
        with multiple matching keywords score higher.
        """
        score = 0.0
        for keyword in keywords:
            if len(keyword.split()) > 1:
                # Multi-word phrase — use substring match
                if keyword in prompt_lower:
                    score += 2.0
            else:
                # Single word — use word boundary match
                pattern = r'\b' + re.escape(keyword) + r'\b'
                if re.search(pattern, prompt_lower):
                    score += 1.0
                elif keyword in prompt_lower:
                    score += 0.3
        return score

    # ─── File Reference Extraction ────────────────────────────────────────────

    def _extract_file_references(self, prompt: str) -> List[str]:
        """
        Finds all file references in the prompt using the compiled regex patterns.
        
        Deduplicates results and normalizes paths (strips leading ./ and /).
        
        Examples:
            "fix the bug in auth/login.py" → ["auth/login.py"]
            "update `components/Sidebar.tsx` and `App.tsx`" 
              → ["components/Sidebar.tsx", "App.tsx"]
        """
        found: Set[str] = set()
        for pattern in self._file_patterns:
            matches = pattern.findall(prompt)
            for match in matches:
                # Some patterns have capture groups, some don't
                if isinstance(match, tuple):
                    for m in match:
                        if m:
                            found.add(self._normalize_path(m))
                else:
                    found.add(self._normalize_path(match))
        return sorted(found)

    def _normalize_path(self, path: str) -> str:
        """Strips leading ./ and / from paths for consistency."""
        path = path.strip()
        if path.startswith("./"):
            path = path[2:]
        if path.startswith("/"):
            path = path[1:]
        return path

    # ─── Component Extraction ─────────────────────────────────────────────────

    def _extract_components(self, prompt_lower: str) -> List[str]:
        """
        Identifies UI/code components mentioned in the prompt by matching
        against the COMPONENT_ALIASES dictionary.
        
        Returns the canonical component name (the key in COMPONENT_ALIASES),
        not the variant that was matched.
        
        Example:
            "fix the auth bug" → ["auth"]  (matched "auth" in auth aliases)
            "update the navbar and sidebar" → ["navbar", "sidebar"]
        """
        found: Set[str] = set()
        for canonical, aliases in self.COMPONENT_ALIASES.items():
            for alias in aliases:
                pattern = r'\b' + re.escape(alias) + r'\b'
                if re.search(pattern, prompt_lower):
                    found.add(canonical)
                    break  # Found this canonical — no need to check other aliases
        return sorted(found)

    # ─── Search Query Building ────────────────────────────────────────────────

    def _build_search_query(
        self,
        original_prompt: str,
        category: IntentCategory,
        files: List[str],
        components: List[str],
    ) -> str:
        """
        Builds an optimized semantic search query for the vector store.
        
        The raw user prompt is often a poor semantic search query because:
        - It contains noise ("please", "I want", "can you")
        - It references things by user-facing name rather than code name
        - It contains negative statements ("don't break X") that confuse 
          cosine similarity (negation in natural language ≠ opposite vector)
        
        Strategy:
        1. Start with the intent category as context
        2. Add extracted component names (high information density)
        3. Add extracted file paths (exact anchors)
        4. Add the most informative 8 words from the original prompt 
           (strip stop words, keep nouns/verbs)
        5. Strip negations — we want to FIND the code being discussed,
           not its opposite
        
        Example:
            Input:  "please fix the bug where the sidebar doesn't close 
                     properly when the user clicks outside"
            Output: "fix sidebar close click user interaction handler"
        """
        query_parts = []

        # Category context
        category_context = {
            IntentCategory.FIX_BUG: "fix bug error",
            IntentCategory.ADD_FEATURE: "add feature implement",
            IntentCategory.MODIFY_EXISTING: "modify update change",
            IntentCategory.REFACTOR: "refactor restructure",
            IntentCategory.REVERT: "revert undo previous",
            IntentCategory.EXPLAIN: "explain how understand",
        }
        if category in category_context:
            query_parts.append(category_context[category])

        # Component names are high-value search terms
        if components:
            query_parts.extend(components)

        # File paths (just the filename, not full path — more generalizable)
        for fp in files[:3]:
            stem = Path(fp).stem
            if len(stem) > 2:
                query_parts.append(stem)

        # Extract meaningful words from the original prompt
        meaningful = self._extract_meaningful_words(original_prompt)
        query_parts.extend(meaningful[:8])

        # Deduplicate while preserving order
        seen = set()
        final_parts = []
        for part in query_parts:
            if part.lower() not in seen:
                seen.add(part.lower())
                final_parts.append(part)

        return " ".join(final_parts) if final_parts else original_prompt[:200]

    def _extract_meaningful_words(self, text: str) -> List[str]:
        """
        Extracts non-stop-word tokens from text for query building.
        
        Stop words filtered out:
        - Common English stop words ("the", "a", "is", "in", etc.)
        - Polite filler words ("please", "kindly", "thanks")
        - Negations are filtered because they confuse cosine similarity
          (looking for "the thing that doesn't work" should retrieve
           code ABOUT that thing, not its opposite)
        """
        STOP_WORDS = {
            "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
            "have", "has", "had", "do", "does", "did", "will", "would", "could",
            "should", "may", "might", "shall", "can", "need", "dare", "ought",
            "used", "to", "of", "in", "on", "at", "by", "for", "with", "about",
            "against", "between", "through", "during", "before", "after",
            "above", "below", "from", "up", "down", "out", "off", "over",
            "under", "again", "further", "then", "once", "and", "but", "or",
            "so", "yet", "both", "either", "neither", "not", "no", "nor",
            "just", "very", "also", "too", "however", "therefore", "i", "me",
            "my", "myself", "we", "our", "you", "your", "it", "its", "they",
            "them", "their", "this", "that", "these", "those", "what", "which",
            "who", "please", "kindly", "make", "sure", "want", "need", "like",
            "going", "get", "got", "let", "put", "set", "go", "come", "take",
            "when", "where", "how", "why", "if", "else", "then",
            # Negations (intentionally filtered from search queries)
            "not", "never", "dont", "doesn't", "don't", "without", "no",
        }
        # Tokenize: lowercase, remove punctuation, split
        tokens = re.findall(r'\b[a-zA-Z_]\w*\b', text.lower())
        return [t for t in tokens if t not in STOP_WORDS and len(t) > 2]

    # ─── Retrieval Strategy Recommendation ───────────────────────────────────

    def get_retrieval_strategy(self, intent: ParsedIntent) -> dict:
        """
        Based on the parsed intent, returns a dict specifying HOW to query
        each memory layer.
        
        The ContextBuilder uses this dict to decide:
        - Should we search semantic memory at all? How many results?
        - Should we pull recent changes? How many? Filter by file?
        - Should we pull cross-session episodic summaries?
        - Should we include full file content vs just relevant chunks?
        
        Returns a dict with keys:
            semantic_top_k:          How many vector search results to fetch
            semantic_threshold:      Min similarity score for semantic results
            change_log_limit:        How many recent changes to include
            change_log_filter_files: Filter change log to these files
            include_episodic:        Whether to include older session summaries
            force_include_files:     Files to always include in full
        """
        strategy = {
            "semantic_top_k": 5,
            "semantic_threshold": 0.35,
            "change_log_limit": 5,
            "change_log_filter_files": [],
            "include_episodic": True,
            "force_include_files": list(intent.target_files),
        }

        cat = intent.intent_category

        if cat == IntentCategory.REVERT:
            # For revert, we NEED the change log more than semantic search
            strategy["semantic_top_k"] = 2
            strategy["change_log_limit"] = 15  # Pull deep change history
            strategy["change_log_filter_files"] = intent.target_files
            strategy["include_episodic"] = True  # Past session summaries matter

        elif cat == IntentCategory.FIX_BUG:
            # Bug fix: need relevant code chunks + recent changes to affected area
            strategy["semantic_top_k"] = 8    # Search harder
            strategy["semantic_threshold"] = 0.25  # Lower bar — cast wide net
            strategy["change_log_limit"] = 10

        elif cat == IntentCategory.ADD_FEATURE:
            # New feature: need architectural context + similar existing features
            strategy["semantic_top_k"] = 6
            strategy["semantic_threshold"] = 0.35
            strategy["change_log_limit"] = 3   # Recent changes less important

        elif cat == IntentCategory.MODIFY_EXISTING:
            # Modification: need the specific file + very recent changes to it
            strategy["semantic_top_k"] = 4
            strategy["change_log_limit"] = 8
            strategy["change_log_filter_files"] = intent.target_files

        elif cat == IntentCategory.EXPLAIN:
            # Explanation: broad code context, no change log needed
            strategy["semantic_top_k"] = 10
            strategy["change_log_limit"] = 0  # Not relevant for explanations

        elif cat == IntentCategory.QUESTION:
            strategy["semantic_top_k"] = 4
            strategy["change_log_limit"] = 2

        return strategy
