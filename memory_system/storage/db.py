# storage/db.py
"""
SQLite persistence layer for all memory tiers.

Design decisions:
- Single-file SQLite for simplicity and portability (no external DB server)
- check_same_thread=False with WAL mode for concurrent reads
- row_factory=sqlite3.Row for dict-like column access by name
- All schema creation is idempotent (IF NOT EXISTS) — safe to call on startup
- No ORM — raw SQL for transparency and performance control
- All IDs are TEXT (UUID strings), never INTEGER auto-increment, 
  so records can be safely merged or exported without ID collision
"""

import sqlite3
import json
import os
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from models import (
    ConversationTurn, FileChange, CodeChunk, ProjectRule, 
    EpisodicSummary, ChangeType, IntentCategory, RulePriority
)


class MemoryDatabase:
    """
    Manages all SQLite tables for the memory system.
    
    Usage:
        db = MemoryDatabase(data_dir=".memory_store")
        db.save_turn(turn)
        turns = db.get_session_turns(session_id)
    """

    def __init__(self, data_dir: str = ".memory_store"):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        
        db_path = self.data_dir / "memory.db"
        self.conn = sqlite3.connect(
            str(db_path),
            check_same_thread=False,    # Allow cross-thread access
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        # WAL mode: faster writes, allows concurrent reads during writes
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.row_factory = sqlite3.Row
        self._create_schema()

    # ─── Schema Creation ──────────────────────────────────────────────────────

    def _create_schema(self) -> None:
        """
        Creates all required tables. 
        Safe to call on every startup — all statements use IF NOT EXISTS.
        
        Tables:
        - projects:             Top-level project metadata
        - sessions:             Conversation sessions (groups of turns)
        - conversation_turns:   Every user/AI message
        - file_changes:         Every file modification event
        - code_chunks:          Semantic code units for vector search
        - project_rules:        Persistent procedural rules
        - episodic_summaries:   Compressed turn batches from L1→L2 eviction
        """
        self.conn.executescript("""
            -- ── Projects ─────────────────────────────────────────────────────
            CREATE TABLE IF NOT EXISTS projects (
                id           TEXT PRIMARY KEY,
                name         TEXT NOT NULL,
                description  TEXT DEFAULT '',
                root_path    TEXT NOT NULL,
                created_at   TEXT NOT NULL,
                metadata     TEXT DEFAULT '{}'
            );

            -- ── Sessions ──────────────────────────────────────────────────────
            -- A session is one continuous period of user interaction.
            -- Sessions end when user closes the app or explicitly ends them.
            CREATE TABLE IF NOT EXISTS sessions (
                id           TEXT PRIMARY KEY,
                project_id   TEXT NOT NULL,
                started_at   TEXT NOT NULL,
                ended_at     TEXT,
                summary      TEXT,
                FOREIGN KEY (project_id) REFERENCES projects(id)
            );

            -- ── Conversation Turns ────────────────────────────────────────────
            -- Every message exchanged in either direction.
            -- is_compressed: 1 means this turn was evicted from L1 to L2.
            --   When compressed, content is replaced with a placeholder,
            --   and the actual substance lives in the episodic_summaries table.
            CREATE TABLE IF NOT EXISTS conversation_turns (
                id                  TEXT PRIMARY KEY,
                session_id          TEXT NOT NULL,
                project_id          TEXT NOT NULL,
                timestamp           TEXT NOT NULL,
                role                TEXT NOT NULL CHECK(role IN ('user','assistant')),
                content             TEXT NOT NULL,
                intent              TEXT,
                referenced_files    TEXT DEFAULT '[]',   -- JSON array
                user_intent_text    TEXT,
                token_count         INTEGER DEFAULT 0,
                is_compressed       INTEGER DEFAULT 0,
                compression_summary TEXT,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            );

            -- ── File Changes ──────────────────────────────────────────────────
            -- Every time the AI creates/modifies/deletes a file.
            -- The diff column stores a standard unified diff string.
            CREATE TABLE IF NOT EXISTS file_changes (
                id             TEXT PRIMARY KEY,
                project_id     TEXT NOT NULL,
                session_id     TEXT NOT NULL,
                turn_id        TEXT,
                timestamp      TEXT NOT NULL,
                file_path      TEXT NOT NULL,
                change_type    TEXT NOT NULL,
                before_hash    TEXT,
                after_hash     TEXT,
                diff           TEXT,
                lines_added    INTEGER DEFAULT 0,
                lines_removed  INTEGER DEFAULT 0,
                description    TEXT DEFAULT '',
                user_intent    TEXT,
                FOREIGN KEY (turn_id) REFERENCES conversation_turns(id)
            );

            -- ── Code Chunks ───────────────────────────────────────────────────
            -- Semantic units of code extracted from project files.
            -- chunk_hash is used for delta-detection during re-indexing.
            -- embedding_json stores the vector as a JSON-encoded float list.
            -- Actual fast vector search uses the FAISS index (vector_store.py),
            -- this table is the persistent backup / metadata store.
            CREATE TABLE IF NOT EXISTS code_chunks (
                id             TEXT PRIMARY KEY,
                project_id     TEXT NOT NULL,
                file_path      TEXT NOT NULL,
                chunk_type     TEXT,
                name           TEXT,
                content        TEXT NOT NULL,
                start_line     INTEGER DEFAULT 0,
                end_line       INTEGER DEFAULT 0,
                chunk_hash     TEXT NOT NULL,
                embedding_json TEXT,            -- JSON float array
                last_indexed   TEXT NOT NULL,
                metadata_json  TEXT DEFAULT '{}'
            );

            -- ── Project Rules ─────────────────────────────────────────────────
            -- Persistent instructions that are always injected into context.
            -- auto_generated=1 means the rule was extracted from conversation,
            -- auto_generated=0 means it was manually written.
            CREATE TABLE IF NOT EXISTS project_rules (
                id              TEXT PRIMARY KEY,
                project_id      TEXT NOT NULL,
                category        TEXT NOT NULL,
                title           TEXT NOT NULL,
                content         TEXT NOT NULL,
                priority        INTEGER DEFAULT 2,  -- RulePriority.IMPORTANT
                active          INTEGER DEFAULT 1,
                created_at      TEXT NOT NULL,
                auto_generated  INTEGER DEFAULT 0,
                source_turn_id  TEXT,
                FOREIGN KEY (project_id) REFERENCES projects(id)
            );

            -- ── Episodic Summaries ────────────────────────────────────────────
            -- Compressed narrative summaries of old conversation turn batches.
            -- files_touched_json and decisions_json are JSON-encoded lists.
            CREATE TABLE IF NOT EXISTS episodic_summaries (
                id                  TEXT PRIMARY KEY,
                project_id          TEXT NOT NULL,
                session_id          TEXT NOT NULL,
                timestamp           TEXT NOT NULL,
                summary_text        TEXT NOT NULL,
                turn_ids_json       TEXT DEFAULT '[]',  -- JSON array of turn IDs covered
                files_touched_json  TEXT DEFAULT '[]',
                decisions_json      TEXT DEFAULT '[]',
                token_count         INTEGER DEFAULT 0,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            );

            -- ── Indexes ───────────────────────────────────────────────────────
            -- Critical for query performance as project data grows
            CREATE INDEX IF NOT EXISTS idx_turns_session    ON conversation_turns(session_id, timestamp);
            CREATE INDEX IF NOT EXISTS idx_turns_project    ON conversation_turns(project_id, timestamp);
            CREATE INDEX IF NOT EXISTS idx_turns_compressed ON conversation_turns(is_compressed);
            CREATE INDEX IF NOT EXISTS idx_changes_project  ON file_changes(project_id, timestamp);
            CREATE INDEX IF NOT EXISTS idx_changes_file     ON file_changes(project_id, file_path);
            CREATE INDEX IF NOT EXISTS idx_chunks_file      ON code_chunks(project_id, file_path);
            CREATE INDEX IF NOT EXISTS idx_chunks_hash      ON code_chunks(chunk_hash);
            CREATE INDEX IF NOT EXISTS idx_rules_project    ON project_rules(project_id, active, priority);
            CREATE INDEX IF NOT EXISTS idx_summaries_session ON episodic_summaries(session_id, timestamp);
        """)
        self.conn.commit()

    # ─── Project Operations ───────────────────────────────────────────────────

    def upsert_project(self, project_id: str, name: str, 
                       root_path: str, description: str = "") -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO projects (id, name, description, root_path, created_at)"
            " VALUES (?,?,?,?,?)",
            (project_id, name, description, root_path, 
             datetime.utcnow().isoformat())
        )
        self.conn.commit()

    def get_project(self, project_id: str) -> Optional[Dict]:
        row = self.conn.execute(
            "SELECT * FROM projects WHERE id=?", (project_id,)
        ).fetchone()
        return dict(row) if row else None

    # ─── Session Operations ───────────────────────────────────────────────────

    def create_session(self, session_id: str, project_id: str) -> None:
        self.conn.execute(
            "INSERT INTO sessions (id, project_id, started_at) VALUES (?,?,?)",
            (session_id, project_id, datetime.utcnow().isoformat())
        )
        self.conn.commit()

    def close_session(self, session_id: str, summary: str = "") -> None:
        self.conn.execute(
            "UPDATE sessions SET ended_at=?, summary=? WHERE id=?",
            (datetime.utcnow().isoformat(), summary, session_id)
        )
        self.conn.commit()

    def get_recent_sessions(self, project_id: str, 
                             limit: int = 5) -> List[Dict]:
        rows = self.conn.execute(
            "SELECT * FROM sessions WHERE project_id=? "
            "ORDER BY started_at DESC LIMIT ?",
            (project_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]

    # ─── Conversation Turn Operations ─────────────────────────────────────────

    def save_turn(self, turn: ConversationTurn) -> None:
        self.conn.execute(
            """INSERT INTO conversation_turns
               (id, session_id, project_id, timestamp, role, content,
                intent, referenced_files, user_intent_text, token_count,
                is_compressed, compression_summary)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                turn.id, turn.session_id, turn.project_id,
                turn.timestamp.isoformat(), turn.role, turn.content,
                turn.intent.value if turn.intent else None,
                json.dumps(turn.referenced_files),
                turn.user_intent_text, turn.token_count,
                int(turn.is_compressed), turn.compression_summary
            )
        )
        self.conn.commit()

    def get_session_turns(self, session_id: str,
                          include_compressed: bool = True) -> List[ConversationTurn]:
        """
        Retrieves all turns for a session in chronological order.
        
        Args:
            session_id: The session to query
            include_compressed: If False, skips turns that have been 
                              evicted to episodic memory (saves memory but
                              loses full turn content)
        """
        query = "SELECT * FROM conversation_turns WHERE session_id=?"
        params = [session_id]
        if not include_compressed:
            query += " AND is_compressed=0"
        query += " ORDER BY timestamp ASC"
        rows = self.conn.execute(query, params).fetchall()
        return [self._row_to_turn(r) for r in rows]

    def get_uncompressed_turns_count(self, session_id: str) -> int:
        """Returns how many raw (uncompressed) turns exist in the session."""
        result = self.conn.execute(
            "SELECT COUNT(*) FROM conversation_turns "
            "WHERE session_id=? AND is_compressed=0",
            (session_id,)
        ).fetchone()
        return result[0] if result else 0

    def get_oldest_uncompressed_turns(self, session_id: str, 
                                       n: int) -> List[ConversationTurn]:
        """
        Retrieves the N oldest uncompressed turns from a session.
        Used by the Compressor to select the eviction batch.
        """
        rows = self.conn.execute(
            "SELECT * FROM conversation_turns "
            "WHERE session_id=? AND is_compressed=0 "
            "ORDER BY timestamp ASC LIMIT ?",
            (session_id, n)
        ).fetchall()
        return [self._row_to_turn(r) for r in rows]

    def mark_turns_compressed(self, turn_ids: List[str], 
                               summary_id: str) -> None:
        """
        Marks a batch of turns as compressed.
        Their content is replaced with a placeholder; the actual 
        substance is in the episodic_summaries table.
        """
        placeholder = f"[COMPRESSED → see episodic summary {summary_id}]"
        for turn_id in turn_ids:
            self.conn.execute(
                "UPDATE conversation_turns "
                "SET is_compressed=1, compression_summary=?, content=? "
                "WHERE id=?",
                (f"Summary ID: {summary_id}", placeholder, turn_id)
            )
        self.conn.commit()

    def _row_to_turn(self, row) -> ConversationTurn:
        return ConversationTurn(
            id=row["id"],
            session_id=row["session_id"],
            project_id=row["project_id"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            role=row["role"],
            content=row["content"],
            intent=IntentCategory(row["intent"]) if row["intent"] else None,
            referenced_files=json.loads(row["referenced_files"] or "[]"),
            user_intent_text=row["user_intent_text"],
            token_count=row["token_count"] or 0,
            is_compressed=bool(row["is_compressed"]),
            compression_summary=row["compression_summary"],
        )

    # ─── File Change Operations ───────────────────────────────────────────────

    def save_file_change(self, change: FileChange) -> None:
        self.conn.execute(
            """INSERT INTO file_changes
               (id, project_id, session_id, turn_id, timestamp, file_path,
                change_type, before_hash, after_hash, diff, lines_added,
                lines_removed, description, user_intent)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                change.id, change.project_id, change.session_id,
                change.turn_id, change.timestamp.isoformat(),
                change.file_path, change.change_type.value,
                change.before_hash, change.after_hash, change.diff,
                change.lines_added, change.lines_removed,
                change.description, change.user_intent
            )
        )
        self.conn.commit()

    def get_file_change_history(self, project_id: str, 
                                 file_path: str,
                                 limit: int = 10) -> List[FileChange]:
        """Returns the N most recent changes to a specific file."""
        rows = self.conn.execute(
            "SELECT * FROM file_changes WHERE project_id=? AND file_path=? "
            "ORDER BY timestamp DESC LIMIT ?",
            (project_id, file_path, limit)
        ).fetchall()
        return [self._row_to_change(r) for r in rows]

    def get_recent_changes(self, project_id: str, 
                            limit: int = 20) -> List[FileChange]:
        """Returns the N most recent changes across all files."""
        rows = self.conn.execute(
            "SELECT * FROM file_changes WHERE project_id=? "
            "ORDER BY timestamp DESC LIMIT ?",
            (project_id, limit)
        ).fetchall()
        return [self._row_to_change(r) for r in rows]

    def get_changes_for_session(self, session_id: str) -> List[FileChange]:
        rows = self.conn.execute(
            "SELECT * FROM file_changes WHERE session_id=? "
            "ORDER BY timestamp ASC",
            (session_id,)
        ).fetchall()
        return [self._row_to_change(r) for r in rows]

    def _row_to_change(self, row) -> FileChange:
        return FileChange(
            id=row["id"], project_id=row["project_id"],
            session_id=row["session_id"], turn_id=row["turn_id"] or "",
            timestamp=datetime.fromisoformat(row["timestamp"]),
            file_path=row["file_path"],
            change_type=ChangeType(row["change_type"]),
            before_hash=row["before_hash"], after_hash=row["after_hash"],
            diff=row["diff"], lines_added=row["lines_added"] or 0,
            lines_removed=row["lines_removed"] or 0,
            description=row["description"] or "",
            user_intent=row["user_intent"],
        )

    # ─── Code Chunk Operations ────────────────────────────────────────────────

    def upsert_code_chunk(self, chunk: CodeChunk) -> None:
        """
        Insert or replace a code chunk. The chunk_hash-based logic means
        if the same code hasn't changed, it won't be re-inserted (we check
        externally and only call this if the hash has changed).
        """
        self.conn.execute(
            """INSERT OR REPLACE INTO code_chunks
               (id, project_id, file_path, chunk_type, name, content,
                start_line, end_line, chunk_hash, embedding_json, 
                last_indexed, metadata_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                chunk.id, chunk.project_id, chunk.file_path,
                chunk.chunk_type, chunk.name, chunk.content,
                chunk.start_line, chunk.end_line, chunk.chunk_hash,
                json.dumps(chunk.embedding) if chunk.embedding else None,
                chunk.last_indexed.isoformat(),
                json.dumps(chunk.metadata)
            )
        )
        self.conn.commit()

    def get_chunks_for_file(self, project_id: str, 
                             file_path: str) -> List[CodeChunk]:
        rows = self.conn.execute(
            "SELECT * FROM code_chunks WHERE project_id=? AND file_path=? "
            "ORDER BY start_line ASC",
            (project_id, file_path)
        ).fetchall()
        return [self._row_to_chunk(r) for r in rows]

    def get_chunk_hashes(self, project_id: str) -> Dict[str, str]:
        """
        Returns a dict of {chunk_id: chunk_hash} for all chunks in a project.
        Used during re-indexing to identify which chunks have changed
        (Merkle-style delta detection without a full Merkle tree).
        """
        rows = self.conn.execute(
            "SELECT id, chunk_hash FROM code_chunks WHERE project_id=?",
            (project_id,)
        ).fetchall()
        return {r["id"]: r["chunk_hash"] for r in rows}

    def delete_chunks_for_file(self, project_id: str, 
                                file_path: str) -> None:
        """Called when a file is deleted — removes all its indexed chunks."""
        self.conn.execute(
            "DELETE FROM code_chunks WHERE project_id=? AND file_path=?",
            (project_id, file_path)
        )
        self.conn.commit()

    def _row_to_chunk(self, row) -> CodeChunk:
        embedding_data = row["embedding_json"]
        return CodeChunk(
            id=row["id"], project_id=row["project_id"],
            file_path=row["file_path"], chunk_type=row["chunk_type"] or "",
            name=row["name"] or "", content=row["content"],
            start_line=row["start_line"] or 0,
            end_line=row["end_line"] or 0,
            chunk_hash=row["chunk_hash"],
            embedding=json.loads(embedding_data) if embedding_data else None,
            last_indexed=datetime.fromisoformat(row["last_indexed"]),
            metadata=json.loads(row["metadata_json"] or "{}"),
        )

    # ─── Project Rules Operations ─────────────────────────────────────────────

    def save_rule(self, rule: ProjectRule) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO project_rules
               (id, project_id, category, title, content, priority, active,
                created_at, auto_generated, source_turn_id)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                rule.id, rule.project_id, rule.category,
                rule.title, rule.content, rule.priority.value,
                int(rule.active), rule.created_at.isoformat(),
                int(rule.auto_generated), rule.source_turn_id
            )
        )
        self.conn.commit()

    def get_active_rules(self, project_id: str) -> List[ProjectRule]:
        """Returns all active rules, sorted by priority (CRITICAL first)."""
        rows = self.conn.execute(
            "SELECT * FROM project_rules WHERE project_id=? AND active=1 "
            "ORDER BY priority ASC, created_at ASC",
            (project_id,)
        ).fetchall()
        return [self._row_to_rule(r) for r in rows]

    def deactivate_rule(self, rule_id: str) -> None:
        self.conn.execute(
            "UPDATE project_rules SET active=0 WHERE id=?", (rule_id,)
        )
        self.conn.commit()

    def _row_to_rule(self, row) -> ProjectRule:
        return ProjectRule(
            id=row["id"], project_id=row["project_id"],
            category=row["category"], title=row["title"],
            content=row["content"],
            priority=RulePriority(row["priority"]),
            active=bool(row["active"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            auto_generated=bool(row["auto_generated"]),
            source_turn_id=row["source_turn_id"],
        )

    # ─── Episodic Summary Operations ──────────────────────────────────────────

    def save_episodic_summary(self, summary: EpisodicSummary) -> None:
        self.conn.execute(
            """INSERT INTO episodic_summaries
               (id, project_id, session_id, timestamp, summary_text,
                turn_ids_json, files_touched_json, decisions_json, token_count)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                summary.id, summary.project_id, summary.session_id,
                summary.timestamp.isoformat(), summary.summary_text,
                json.dumps(summary.turn_ids_covered),
                json.dumps(summary.files_touched),
                json.dumps(summary.decisions_made),
                summary.token_count
            )
        )
        self.conn.commit()

    def get_session_summaries(self, session_id: str) -> List[EpisodicSummary]:
        rows = self.conn.execute(
            "SELECT * FROM episodic_summaries WHERE session_id=? "
            "ORDER BY timestamp ASC",
            (session_id,)
        ).fetchall()
        return [self._row_to_summary(r) for r in rows]

    def get_recent_project_summaries(self, project_id: str, 
                                      limit: int = 5) -> List[EpisodicSummary]:
        """Retrieves summaries from the most recent sessions of a project."""
        rows = self.conn.execute(
            "SELECT * FROM episodic_summaries WHERE project_id=? "
            "ORDER BY timestamp DESC LIMIT ?",
            (project_id, limit)
        ).fetchall()
        return list(reversed([self._row_to_summary(r) for r in rows]))

    def _row_to_summary(self, row) -> EpisodicSummary:
        return EpisodicSummary(
            id=row["id"], project_id=row["project_id"],
            session_id=row["session_id"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            summary_text=row["summary_text"],
            turn_ids_covered=json.loads(row["turn_ids_json"] or "[]"),
            files_touched=json.loads(row["files_touched_json"] or "[]"),
            decisions_made=json.loads(row["decisions_json"] or "[]"),
            token_count=row["token_count"] or 0,
        )

    # ─── Utility Operations ───────────────────────────────────────────────────

    def get_project_stats(self, project_id: str) -> Dict[str, Any]:
        """Returns a summary of how much data is stored for a project."""
        turns = self.conn.execute(
            "SELECT COUNT(*), SUM(token_count) FROM conversation_turns "
            "WHERE project_id=?", (project_id,)
        ).fetchone()
        changes = self.conn.execute(
            "SELECT COUNT(*) FROM file_changes WHERE project_id=?", 
            (project_id,)
        ).fetchone()
        chunks = self.conn.execute(
            "SELECT COUNT(*) FROM code_chunks WHERE project_id=?", 
            (project_id,)
        ).fetchone()
        rules = self.conn.execute(
            "SELECT COUNT(*) FROM project_rules WHERE project_id=? AND active=1",
            (project_id,)
        ).fetchone()
        return {
            "total_turns": turns[0] or 0,
            "total_tokens_in_turns": turns[1] or 0,
            "total_file_changes": changes[0] or 0,
            "indexed_code_chunks": chunks[0] or 0,
            "active_rules": rules[0] or 0,
        }

    def close(self) -> None:
        """Close the database connection cleanly."""
        if self.conn:
            self.conn.close()
