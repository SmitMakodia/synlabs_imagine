# tracking/change_tracker.py
"""
Tracks file-level changes in the project directory.

The ChangeTracker solves a core problem: when an LLM modifies multiple files
in a single response, we need to know EXACTLY which files changed and HOW.
This is what populates the episodic memory change log.

Architecture:
- Snapshot-based detection: take a snapshot before LLM action, another after,
  diff the two snapshots to find changes
- Unified diff generation: standard format that's readable both by humans 
  and by the LLM itself (if you want to inject diffs into context)
- AST-level metadata: for Python/JS files, parse the AST to identify WHICH 
  functions/classes were added, removed, or modified

Why this matters for memory:
- When a user says "undo the sidebar change", we can find the exact FileChange
  records, retrieve the before_content, and restore it
- When injecting "Recent Changes" into context, we show diffs, not full files,
  saving massive token budget
- The AI can see its own previous work's exact impact, preventing the "I think
  I added that route but I'm not sure" problem
"""

import os
import ast
import hashlib
import difflib
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple
from datetime import datetime
from dataclasses import dataclass, field

from models import FileChange, ChangeType
from config import MemorySystemConfig


@dataclass
class FileSnapshot:
    """
    Represents the state of a single file at a point in time.
    Used by ChangeTracker to detect what changed between two points.
    
    file_hash is the MD5 of the file content — fast to compute and compare.
    content is the actual text — needed to generate diffs.
    ast_summary is a brief description of top-level code structures
    extracted from AST parsing (only for .py/.js files).
    """
    path: str                          # Relative path from project root
    file_hash: str                     # MD5 hex digest of content
    content: str                       # Full file text
    size_bytes: int                    # File size in bytes
    modified_time: float               # os.stat().st_mtime
    ast_summary: Optional[str] = None  # e.g., "functions: login, logout; classes: AuthManager"
    exists: bool = True


@dataclass
class ProjectSnapshot:
    """
    A complete snapshot of all tracked files in a project at a moment in time.
    
    ChangeTracker.take_snapshot() produces this. Two snapshots are diffed 
    to produce a list of FileChange records.
    
    The files dict maps relative_path → FileSnapshot.
    """
    project_id: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    files: Dict[str, FileSnapshot] = field(default_factory=dict)
    label: str = ""    # Optional label, e.g., "before_turn_42"


class ChangeTracker:
    """
    Monitors a project directory and records all file modifications.
    
    Typical usage flow in an AI coding session:
    
        # 1. Before LLM acts:
        before = tracker.take_snapshot(label="before")
        
        # 2. LLM generates code and writes files
        ai_response = llm.generate(prompt)
        write_files_from_response(ai_response)
        
        # 3. After LLM acts:
        after = tracker.take_snapshot(label="after")
        
        # 4. Detect and record what changed:
        changes = tracker.diff_snapshots(
            before, after, 
            session_id=session_id, 
            project_id=project_id,
            turn_id=turn_id,
            user_intent="Add login form validation"
        )
        for change in changes:
            db.save_file_change(change)
    """

    def __init__(
        self,
        project_root: str,
        config: Optional[MemorySystemConfig] = None,
    ):
        self.project_root = Path(project_root).resolve()
        self.config = config or MemorySystemConfig()

        # File extensions to track (all others are silently ignored)
        self._tracked_extensions: Set[str] = set(
            self.config.semantic_memory.indexed_extensions
        )
        # Directories to always ignore
        self._excluded_dirs: Set[str] = set(
            self.config.semantic_memory.excluded_dirs
        )
        # Max file size to read into memory (skip huge binary-ish files)
        self._max_file_size_bytes: int = 512 * 1024  # 512 KB

    # ─── Snapshot Operations ──────────────────────────────────────────────────

    def take_snapshot(self, label: str = "", project_id: str = "") -> ProjectSnapshot:
        """
        Walks the project directory and creates a snapshot of all tracked files.
        
        Walk strategy:
        1. os.walk() recursively through project_root
        2. Skip excluded directories (node_modules, .git, etc.)
        3. Skip files with non-tracked extensions
        4. Skip files larger than max_file_size_bytes
        5. For each eligible file, create a FileSnapshot with hash + content
        
        This is O(n_files) in disk reads but each read is cheap because we
        only compute MD5 hash + read content once per file per snapshot.
        """
        snapshot = ProjectSnapshot(
            project_id=project_id,
            timestamp=datetime.utcnow(),
            label=label
        )

        for dirpath, dirnames, filenames in os.walk(self.project_root):
            dir_path = Path(dirpath)

            # Prune excluded directories in-place (modifying dirnames affects 
            # os.walk's traversal — this is the correct way to skip subtrees)
            dirnames[:] = [
                d for d in dirnames
                if d not in self._excluded_dirs
                and not d.startswith(".")
            ]

            for filename in filenames:
                file_path = dir_path / filename

                # Skip non-tracked extensions
                if file_path.suffix not in self._tracked_extensions:
                    continue

                # Skip very large files
                try:
                    stat = file_path.stat()
                    if stat.st_size > self._max_file_size_bytes:
                        continue
                except OSError:
                    continue

                # Compute relative path for stable cross-machine references
                try:
                    rel_path = str(file_path.relative_to(self.project_root))
                except ValueError:
                    rel_path = str(file_path)

                # Read content and compute hash
                try:
                    content = file_path.read_text(encoding="utf-8", errors="replace")
                    file_hash = hashlib.md5(content.encode()).hexdigest()
                    ast_summary = self._extract_ast_summary(content, file_path.suffix)
                    snapshot.files[rel_path] = FileSnapshot(
                        path=rel_path,
                        file_hash=file_hash,
                        content=content,
                        size_bytes=stat.st_size,
                        modified_time=stat.st_mtime,
                        ast_summary=ast_summary,
                        exists=True,
                    )
                except (IOError, OSError, UnicodeDecodeError):
                    continue

        return snapshot

    # ─── Diff Operations ─────────────────────────────────────────────────────

    def diff_snapshots(
        self,
        before: ProjectSnapshot,
        after: ProjectSnapshot,
        session_id: str,
        project_id: str,
        turn_id: str = "",
        user_intent: str = "",
    ) -> List[FileChange]:
        """
        Compares two snapshots and produces a list of FileChange records.
        
        Change detection logic:
        - File in 'after' but not 'before' → ChangeType.CREATE
        - File in 'before' but not 'after' → ChangeType.DELETE
        - File in both but different hash → ChangeType.MODIFY
        - File in both, same hash → no change, not recorded
        
        For MODIFY changes, a unified diff is generated showing exactly 
        which lines were added/removed. This diff is stored in FileChange.diff
        and is crucial for the "Recent Changes" episodic memory injection.
        
        Args:
            before:      Snapshot taken before LLM acted
            after:       Snapshot taken after LLM acted
            session_id:  Current session ID
            project_id:  Current project ID
            turn_id:     The conversation turn that triggered LLM action
            user_intent: What the user asked for (stored with each FileChange)
        
        Returns:
            List of FileChange objects, one per modified/created/deleted file
        """
        changes: List[FileChange] = []
        all_paths = set(before.files.keys()) | set(after.files.keys())

        for rel_path in sorted(all_paths):
            before_file = before.files.get(rel_path)
            after_file = after.files.get(rel_path)

            # ── Determine change type ──────────────────────────────────────
            if before_file is None and after_file is not None:
                change_type = ChangeType.CREATE
            elif before_file is not None and after_file is None:
                change_type = ChangeType.DELETE
            elif (before_file is not None and after_file is not None and
                  before_file.file_hash != after_file.file_hash):
                change_type = ChangeType.MODIFY
            else:
                continue  # File unchanged — skip

            # ── Generate diff ──────────────────────────────────────────────
            before_content = (before_file.content if before_file else "")
            after_content = (after_file.content if after_file else "")
            diff, lines_added, lines_removed = self._generate_diff(
                before_content, after_content, rel_path
            )

            # ── Generate AI description ────────────────────────────────────
            # This is a local (non-LLM) heuristic description.
            # In the full system, the LLM generates this post-hoc.
            description = self._generate_local_description(
                change_type, rel_path, before_content, after_content,
                lines_added, lines_removed,
                before_ast=before_file.ast_summary if before_file else None,
                after_ast=after_file.ast_summary if after_file else None,
            )

            change = FileChange(
                project_id=project_id,
                session_id=session_id,
                turn_id=turn_id,
                timestamp=datetime.utcnow(),
                file_path=rel_path,
                change_type=change_type,
                before_hash=before_file.file_hash if before_file else None,
                after_hash=after_file.file_hash if after_file else None,
                diff=diff,
                lines_added=lines_added,
                lines_removed=lines_removed,
                description=description,
                user_intent=user_intent,
            )
            changes.append(change)

        return changes

    # ─── Diff Generation ──────────────────────────────────────────────────────

    def _generate_diff(
        self,
        before: str,
        after: str,
        file_path: str,
        context_lines: int = 3,
    ) -> Tuple[str, int, int]:
        """
        Generates a unified diff string and counts added/removed lines.
        
        The unified diff format (standard `diff -u` output) is used because:
        1. It is universally understood by developers
        2. The LLM was trained on enormous amounts of unified diffs (GitHub PRs)
           so injecting diffs into context is something it handles extremely well
        3. Diffs are dramatically more token-efficient than full file contents
           when injected into context (a 200-line file with 5-line change 
           produces a ~20-line diff vs 200 lines for full content)
        
        Args:
            before:        Content before the change
            after:         Content after the change
            file_path:     Used as the filename in the diff header
            context_lines: How many surrounding lines to include for readability
        
        Returns:
            Tuple of (diff_string, lines_added_count, lines_removed_count)
        """
        before_lines = before.splitlines(keepends=True)
        after_lines = after.splitlines(keepends=True)

        diff_lines = list(difflib.unified_diff(
            before_lines,
            after_lines,
            fromfile=f"a/{file_path}",
            tofile=f"b/{file_path}",
            n=context_lines,
        ))

        diff_str = "".join(diff_lines)
        lines_added = sum(1 for l in diff_lines if l.startswith("+") 
                          and not l.startswith("+++"))
        lines_removed = sum(1 for l in diff_lines if l.startswith("-") 
                            and not l.startswith("---"))

        return diff_str, lines_added, lines_removed

    # ─── AST Parsing ─────────────────────────────────────────────────────────

    def _extract_ast_summary(
        self, content: str, extension: str
    ) -> Optional[str]:
        """
        Parses a Python file's AST and returns a brief structural summary.
        
        This summary is stored with each FileSnapshot and used to generate 
        more accurate change descriptions. For example:
        - Before: "functions: login; classes: AuthManager"
        - After:  "functions: login, logout, validate_token; classes: AuthManager"
        - Diff description: "Added functions: logout, validate_token"
        
        Only implemented for .py files. For JS/TS, you'd need a JS parser 
        (esprima, tree-sitter, etc.) — stub is provided.
        
        Returns None on parse failure (malformed code, non-Python file, etc.)
        """
        if extension == ".py":
            return self._parse_python_ast(content)
        elif extension in (".js", ".ts", ".jsx", ".tsx"):
            return self._parse_js_stub(content)
        return None

    def _parse_python_ast(self, content: str) -> Optional[str]:
        """
        Extracts top-level function names, class names, and import aliases
        from a Python source file using Python's built-in `ast` module.
        
        This is purely structural analysis — no execution, no imports,
        completely safe to run on any Python code.
        """
        try:
            tree = ast.parse(content)
        except SyntaxError:
            return None  # Incomplete/broken code is common during AI generation

        functions = []
        classes = []
        imports = []

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.col_offset == 0:
                # Only top-level functions (col_offset == 0 means no indentation)
                functions.append(node.name)
            elif isinstance(node, ast.AsyncFunctionDef) and node.col_offset == 0:
                functions.append(f"async:{node.name}")
            elif isinstance(node, ast.ClassDef) and node.col_offset == 0:
                classes.append(node.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.asname or alias.name)
            elif isinstance(node, ast.ImportFrom):
                imports.append(node.module or "?")

        parts = []
        if functions:
            parts.append(f"functions: {', '.join(functions)}")
        if classes:
            parts.append(f"classes: {', '.join(classes)}")
        if imports:
            # Only include first 5 imports to keep summary brief
            parts.append(f"imports: {', '.join(imports[:5])}")

        return "; ".join(parts) if parts else "empty module"

    def _parse_js_stub(self, content: str) -> Optional[str]:
        """
        Simple regex-based JS/TS structure extraction.
        Not as accurate as a proper AST parser but works for common patterns.
        Production version should use tree-sitter-javascript.
        """
        import re
        functions = re.findall(
            r'(?:function\s+(\w+)|const\s+(\w+)\s*=\s*(?:async\s*)?\()',
            content
        )
        func_names = [g1 or g2 for g1, g2 in functions if g1 or g2]
        classes = re.findall(r'class\s+(\w+)', content)
        parts = []
        if func_names[:8]:
            parts.append(f"functions: {', '.join(func_names[:8])}")
        if classes:
            parts.append(f"classes: {', '.join(classes)}")
        return "; ".join(parts) if parts else None

    # ─── Description Generation ───────────────────────────────────────────────

    def _generate_local_description(
        self,
        change_type: ChangeType,
        file_path: str,
        before_content: str,
        after_content: str,
        lines_added: int,
        lines_removed: int,
        before_ast: Optional[str] = None,
        after_ast: Optional[str] = None,
    ) -> str:
        """
        Generates a human-readable description of the change WITHOUT calling
        an LLM. This is a fast, heuristic description stored immediately.
        
        The MemoryManager optionally calls the LLM to generate a richer 
        description post-hoc and updates the FileChange record.
        
        Logic:
        - CREATE: List new structures from AST summary
        - DELETE: State that the file was removed
        - MODIFY: Diff the AST summaries to identify structural changes,
                  fall back to line count description if AST unavailable
        """
        filename = Path(file_path).name

        if change_type == ChangeType.CREATE:
            if after_ast:
                return f"Created {filename} with {after_ast}"
            return f"Created new file {filename} ({lines_added} lines)"

        if change_type == ChangeType.DELETE:
            return f"Deleted {filename}"

        # MODIFY
        if before_ast and after_ast and before_ast != after_ast:
            # Try to identify structural difference
            added_parts = self._diff_ast_summaries(before_ast, after_ast)
            if added_parts:
                return f"Modified {filename}: {added_parts}"

        if lines_added > 0 and lines_removed > 0:
            return (f"Modified {filename}: "
                    f"+{lines_added} lines, -{lines_removed} lines")
        elif lines_added > 0:
            return f"Modified {filename}: added {lines_added} lines"
        elif lines_removed > 0:
            return f"Modified {filename}: removed {lines_removed} lines"
        return f"Modified {filename}"

    def _diff_ast_summaries(self, before: str, after: str) -> str:
        """
        Compares two AST summary strings and returns a description of 
        what was structurally added/removed.
        
        Example:
            before: "functions: login; classes: AuthManager"
            after:  "functions: login, logout, validate_token; classes: AuthManager"
            result: "added functions: logout, validate_token"
        """
        def parse_summary(s: str) -> Dict[str, Set[str]]:
            """Parse 'functions: a, b; classes: C' into {'functions': {'a','b'}}"""
            result = {}
            for part in s.split(";"):
                part = part.strip()
                if ":" in part:
                    key, values = part.split(":", 1)
                    result[key.strip()] = {
                        v.strip() for v in values.split(",") if v.strip()
                    }
            return result

        before_parsed = parse_summary(before)
        after_parsed = parse_summary(after)

        added_descriptions = []
        removed_descriptions = []

        for key in set(before_parsed) | set(after_parsed):
            before_set = before_parsed.get(key, set())
            after_set = after_parsed.get(key, set())
            added = after_set - before_set
            removed = before_set - after_set
            if added:
                added_descriptions.append(f"added {key}: {', '.join(sorted(added))}")
            if removed:
                removed_descriptions.append(
                    f"removed {key}: {', '.join(sorted(removed))}"
                )

        parts = added_descriptions + removed_descriptions
        return "; ".join(parts) if parts else ""

    # ─── Convenience: Single File Diff ───────────────────────────────────────

    def diff_single_file(
        self,
        file_path: str,
        before_content: str,
        after_content: str,
        session_id: str,
        project_id: str,
        turn_id: str = "",
        user_intent: str = "",
    ) -> Optional[FileChange]:
        """
        Creates a FileChange for a single known file update.
        Useful when the AI's file output is parsed directly rather than
        using snapshot diffing.
        
        This is the simpler path when you have explicit before/after:
        you know which file changed, you have both versions.
        """
        if before_content == after_content:
            return None  # No actual change

        diff, lines_added, lines_removed = self._generate_diff(
            before_content, after_content, file_path
        )
        before_hash = hashlib.md5(before_content.encode()).hexdigest()
        after_hash = hashlib.md5(after_content.encode()).hexdigest()

        ext = Path(file_path).suffix
        before_ast = self._extract_ast_summary(before_content, ext)
        after_ast = self._extract_ast_summary(after_content, ext)

        description = self._generate_local_description(
            ChangeType.MODIFY, file_path,
            before_content, after_content,
            lines_added, lines_removed,
            before_ast, after_ast,
        )

        return FileChange(
            project_id=project_id,
            session_id=session_id,
            turn_id=turn_id,
            file_path=file_path,
            change_type=ChangeType.MODIFY,
            before_hash=before_hash,
            after_hash=after_hash,
            diff=diff,
            lines_added=lines_added,
            lines_removed=lines_removed,
            description=description,
            user_intent=user_intent,
        )
