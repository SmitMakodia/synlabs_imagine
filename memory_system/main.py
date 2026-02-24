# main.py
"""
Full end-to-end demonstration of the Dynamic Memory Management System.

This demo simulates a realistic AI coding assistant workflow across
TWO SESSIONS to demonstrate cross-session memory, change tracking,
intent-driven context assembly, and the full 4-layer memory pipeline.

SESSION 1: Build a Flask authentication API
  Turn 1: "Build a Flask API with user authentication using JWT"
  Turn 2: "Add a /register endpoint that validates email and password"
  Turn 3: "The login endpoint should return refresh tokens too"
  Turn 4: "Add rate limiting to the login endpoint"
  → Demonstrates: intent extraction, file change tracking, L1 eviction → L2

SESSION 2 (new session, simulates returning next day):
  Turn 1: "Add a /profile endpoint to get the current user's details"
  Turn 2: "The login endpoint we built, it's not handling wrong passwords correctly"
  Turn 3: "Undo the rate limiting change we made earlier"
  → Demonstrates: cross-session recall, change-log-driven retrieval,
                  REVERT intent, semantic code retrieval

Run with: python main.py
Prerequisites: pip install -r requirements.txt
Optional (for LLM calls): set ANTHROPIC_API_KEY environment variable
"""

import os
import json
import time
from pathlib import Path
from typing import Dict, Optional

from config import MemorySystemConfig, TokenBudgets, WorkingMemoryConfig
from memory.memory_manager import MemoryManager
from models import RulePriority


# ═══════════════════════════════════════════════════════════════════════════
# DEMO CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════

PROJECT_ID = "demo-flask-auth-api"
PROJECT_NAME = "Flask Authentication API"
PROJECT_ROOT = "./demo_project"       # Simulated project directory


def create_demo_config() -> MemorySystemConfig:
    """
    Creates a demo-friendly config with smaller windows for visible eviction.

    In production you'd use the defaults (20 turns, 15k token threshold).
    Here we use small values so the demo shows eviction happening quickly.
    """
    return MemorySystemConfig(
        data_dir=".demo_memory_store",
        primary_model="claude-3-5-sonnet-20241022",
        auto_extract_rules=True,
        debug_mode=True,
        token_budgets=TokenBudgets(
            procedural_rules=1_500,
            working_memory=8_000,       # Smaller window for demo
            episodic_summary=3_000,
            change_log=2_000,
            semantic_chunks=6_000,
        ),
        working_memory=WorkingMemoryConfig(
            max_turns=6,                # Evict after 6 turns (small for demo)
            eviction_batch_size=2,      # Compress 2 turns at a time
            min_preserve_turns=2,       # Always keep last 2
        ),
    )


# ═══════════════════════════════════════════════════════════════════════════
# SIMULATED FILE SYSTEM
# The demo uses an in-memory dict to simulate AI-generated file changes.
# Replace with actual file writes + LLM calls in production.
# ═══════════════════════════════════════════════════════════════════════════

SIMULATED_PROJECT_FILES: Dict[str, str] = {}


def simulate_file_write(path: str, content: str) -> None:
    """Writes to both the simulated FS dict and actual disk."""
    SIMULATED_PROJECT_FILES[path] = content
    abs_path = Path(PROJECT_ROOT) / path
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    abs_path.write_text(content, encoding="utf-8")


def get_file(path: str) -> Optional[str]:
    return SIMULATED_PROJECT_FILES.get(path)


# ═══════════════════════════════════════════════════════════════════════════
# DEMO HELPER: Simulated AI response generator
# In production, this is replaced by your actual LLM API call.
# ═══════════════════════════════════════════════════════════════════════════

class SimulatedLLM:
    """
    Simulates LLM responses for demo purposes.
    Generates realistic-looking code responses without actual API calls.
    When ANTHROPIC_API_KEY is set, use the real API instead.
    """

    RESPONSES = {
        "build flask api": {
            "text": (
                "I'll build a Flask API with JWT authentication. "
                "I'm using Flask-JWT-Extended for token management "
                "and bcrypt for password hashing.\n\n"
                "Key decisions:\n"
                "- JWT tokens stored in Authorization header (Bearer scheme)\n"
                "- Passwords hashed with bcrypt (12 rounds)\n"
                "- Access tokens expire in 15 minutes\n"
                "- I'll use SQLAlchemy for the database layer"
            ),
            "files": {
                "app.py": '''"""Flask Authentication API"""
from flask import Flask
from flask_jwt_extended import JWTManager
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
app.config["JWT_SECRET_KEY"] = "your-secret-key-here"
app.config["SQLALCHEMY_DATABASE_URI"] = "postgresql://localhost/auth_db"

db = SQLAlchemy(app)
jwt = JWTManager(app)

from routes import auth_routes
app.register_blueprint(auth_routes, url_prefix="/api/v1/auth")

if __name__ == "__main__":
    app.run(debug=True)
''',
                "models.py": '''"""Database models"""
from app import db
from datetime import datetime

class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    
    def __repr__(self):
        return f"<User {self.email}>"
''',
                "routes/auth_routes.py": '''"""Authentication routes"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token
from models import User, db
import bcrypt

auth_routes = Blueprint("auth", __name__)

@auth_routes.route("/login", methods=["POST"])
def login():
    """Authenticate user and return JWT access token."""
    data = request.get_json()
    email = data.get("email")
    password = data.get("password")
    
    user = User.query.filter_by(email=email, is_active=True).first()
    if not user:
        return jsonify({"error": "Invalid credentials"}), 401
    
    if not bcrypt.checkpw(password.encode(), user.password_hash.encode()):
        return jsonify({"error": "Invalid credentials"}), 401
    
    access_token = create_access_token(identity=user.id)
    return jsonify({"access_token": access_token}), 200
''',
            }
        },
        "register endpoint": {
            "text": (
                "I'll add a /register endpoint with email and password validation. "
                "Following the existing pattern in auth_routes.py."
            ),
            "files": {
                "routes/auth_routes.py": '''"""Authentication routes"""
from flask import Blueprint, request, jsonify
from flask_jwt_extended import create_access_token
from models import User, db
import bcrypt
import re

auth_routes = Blueprint("auth", __name__)

def validate_email(email: str) -> bool:
    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$"
    return bool(re.match(pattern, email))

def validate_password(password: str) -> bool:
    """Password must be 8+ chars, contain uppercase, lowercase, digit."""
    return (
        len(password) >= 8
        and any(c.isupper() for c in password)
        and any(c.islower() for c in password)
        and any(c.isdigit() for c in password)
    )

@auth_routes.route("/register", methods=["POST"])
def register():
    """Register a new user with email/password validation."""
    data = request.get_json()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    
    if not validate_email(email):
        return jsonify({"error": "Invalid email format"}), 400
    if not validate_password(password):
        return jsonify({
            "error": "Password must be 8+ chars with uppercase, lowercase, and digit"
        }), 400
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Email already registered"}), 409
    
    password_hash = bcrypt.hashpw(
        password.encode(), bcrypt.gensalt(rounds=12)
    ).decode()
    
    user = User(email=email, password_hash=password_hash)
    db.session.add(user)
    db.session.commit()
    
    return jsonify({"message": "User registered successfully", "id": user.id}), 201

@auth_routes.route("/login", methods=["POST"])
def login():
    """Authenticate user and return JWT access token."""
    data = request.get_json()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    
    user = User.query.filter_by(email=email, is_active=True).first()
    if not user or not bcrypt.checkpw(password.encode(), user.password_hash.encode()):
        return jsonify({"error": "Invalid credentials"}), 401
    
    access_token = create_access_token(identity=user.id)
    return jsonify({"access_token": access_token}), 200
'''
            }
        },
        "refresh tokens": {
            "text": (
                "I'll update the login endpoint to return both access and "
                "refresh tokens. I'm using flask_jwt_extended's "
                "create_refresh_token() for this. Refresh tokens expire in 30 days."
            ),
            "files": {
                "routes/auth_routes.py": get_file("routes/auth_routes.py") or
                "# [login route updated to return refresh_token too]"
            }
        },
        "rate limiting": {
            "text": (
                "I'll add rate limiting to the login endpoint using Flask-Limiter. "
                "Setting a limit of 5 login attempts per minute per IP address. "
                "I'll use memory storage for the rate limit counters."
            ),
            "files": {
                "routes/auth_routes.py": "# [rate limiting added to login endpoint]",
                "extensions.py": '''"""Flask extensions"""
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["200 per day", "50 per hour"]
)
''',
            }
        },
    }

    def generate(self, prompt: str, context_summary: str = "") -> dict:
        """Match prompt to a simulated response."""
        prompt_lower = prompt.lower()
        for key, response in self.RESPONSES.items():
            if any(word in prompt_lower for word in key.split()):
                return response
        # Default response
        return {
            "text": f"I understand you want to: {prompt[:100]}. "
                    "Let me implement that based on the current codebase context.",
            "files": {}
        }


# ═══════════════════════════════════════════════════════════════════════════
# SESSION 1: Build the initial API
# ═══════════════════════════════════════════════════════════════════════════

def run_session_1(manager: MemoryManager, llm: SimulatedLLM) -> str:
    """
    Session 1: Building the Flask authentication API from scratch.

    Demonstrates:
    - Project rule auto-extraction from AI responses
    - File change tracking with diffs
    - L1 working memory turn recording
    - Automatic L1 → L2 eviction when max_turns is reached
    - Episodic compression with the Compressor
    """
    print("\n" + "═" * 65)
    print("SESSION 1: Building Flask Authentication API")
    print("═" * 65)

    session_id = manager.start_session()
    print(f"Session ID: {session_id}")

    # ── Add initial project rules manually ────────────────────────────────
    print("\n[Setup] Adding project rules...")
    manager.add_rule(
        category="technology",
        title="Database choice",
        content="Use PostgreSQL for all database operations via SQLAlchemy ORM.",
        priority=RulePriority.CRITICAL,
    )
    manager.add_rule(
        category="technology",
        title="Authentication library",
        content="Use Flask-JWT-Extended for JWT token management. "
                "Access tokens expire in 15 minutes.",
        priority=RulePriority.CRITICAL,
    )
    manager.add_rule(
        category="convention",
        title="API versioning",
        content="All API routes use the /api/v1/ prefix.",
        priority=RulePriority.IMPORTANT,
    )
    manager.add_rule(
        category="convention",
        title="Error responses",
        content="All error responses return JSON with an 'error' key. "
                "Never return plain text error messages.",
        priority=RulePriority.IMPORTANT,
    )

    print(manager.get_rules_summary())

    # ── TURN 1: Build the initial API ─────────────────────────────────────
    print("\n" + "─" * 50)
    print("TURN 1: 'Build a Flask API with JWT authentication'")
    print("─" * 50)

    user_prompt_1 = "Build a Flask API with user authentication using JWT tokens"

    # Show context preview BEFORE building (demonstrates intent analysis)
    preview = manager.get_context_preview(user_prompt_1)
    print(f"\n[Context Preview]")
    print(f"  Detected intent:   {preview['detected_intent']}")
    print(f"  Semantic search:   {preview['will_search_semantic']} (k={preview['semantic_k']})")
    print(f"  Change log:        {preview['will_include_change_log']}")
    print(f"  Search query:      '{preview['search_query']}'")

    # Record user turn
    user_turn_1 = manager.record_user_turn(user_prompt_1)

    # Build full context for LLM
    context_1 = manager.build_context(user_prompt_1)
    print(f"\n[Context Assembled] {context_1.total_token_estimate} tokens total")
    print(f"  System prompt:     {len(context_1.system_prompt) // 4} tokens")
    print(f"  Semantic chunks:   {len(context_1.semantic_chunks)} chunks")
    print(f"  Working memory:    {len(context_1.working_memory_turns)} turns")

    # Simulate LLM response
    sim_response = llm.generate(user_prompt_1)
    ai_text = sim_response["text"]
    ai_files = sim_response["files"]

    print(f"\n[AI Response] Generated {len(ai_files)} files")
    for fp in ai_files:
        print(f"  → {fp}")

    # Write simulated files to disk
    for fp, content in ai_files.items():
        simulate_file_write(fp, content)

    # Record assistant turn WITH the file changes
    _, changes_1 = manager.record_assistant_turn(
        content=ai_text,
        file_writes=ai_files,
        user_intent=user_prompt_1,
    )
    print(f"[Recorded] {len(changes_1)} file changes in episodic memory")

    # ── TURN 2: Add register endpoint ─────────────────────────────────────
    print("\n" + "─" * 50)
    print("TURN 2: 'Add register endpoint with email validation'")
    print("─" * 50)

    user_prompt_2 = (
        "Add a /register endpoint that validates email format "
        "and password strength (min 8 chars, uppercase, digit)"
    )

    context_2 = manager.build_context(user_prompt_2)
    print(f"\n[Context] {context_2.total_token_estimate} tokens, "
          f"{len(context_2.semantic_chunks)} semantic chunks retrieved")

    # Semantic chunks show what was retrieved
    if context_2.semantic_chunks:
        print("[Semantic Retrieval] Relevant code found:")
        for chunk in context_2.semantic_chunks[:3]:
            print(f"  → {chunk.file_path}: {chunk.name} (lines {chunk.start_line}-{chunk.end_line})")

    manager.record_user_turn(user_prompt_2)
    sim_response_2 = llm.generate(user_prompt_2)

    for fp, content in sim_response_2["files"].items():
        simulate_file_write(fp, content)

    _, changes_2 = manager.record_assistant_turn(
        content=sim_response_2["text"],
        file_writes=sim_response_2["files"],
        user_intent=user_prompt_2,
    )
    print(f"[Recorded] {len(changes_2)} file changes. "
          f"Working memory: {manager._working_memory.get_window_stats()['active_turns']} turns")

    # ── TURN 3: Add refresh tokens ─────────────────────────────────────────
    print("\n" + "─" * 50)
    print("TURN 3: 'Login endpoint should return refresh tokens too'")
    print("─" * 50)

    user_prompt_3 = (
        "The login endpoint we built should also return a refresh token "
        "alongside the access token. Refresh tokens should expire in 30 days."
    )

    # This is a MODIFY_EXISTING intent — context builder should retrieve
    # the login endpoint code from semantic memory
    preview_3 = manager.get_context_preview(user_prompt_3)
    print(f"\n[Context Preview] Intent: {preview_3['detected_intent']}, "
          f"Components: {preview_3['target_components']}")

    context_3 = manager.build_context(user_prompt_3)
    print(f"[Context] Episodic summaries: {bool(context_3.episodic_summaries_text)}, "
          f"Change log: {bool(context_3.recent_changes_text)}")

    manager.record_user_turn(user_prompt_3)
    sim_response_3 = llm.generate(user_prompt_3)

    refresh_file = sim_response_3["files"].get(
        "routes/auth_routes.py",
        get_file("routes/auth_routes.py") or ""
    )
    # Simulate the update
    updated_routes = refresh_file + "\n# refresh_token added to login response"
    simulate_file_write("routes/auth_routes.py", updated_routes)

    _, changes_3 = manager.record_assistant_turn(
        content=sim_response_3["text"],
        file_writes={"routes/auth_routes.py": updated_routes},
        user_intent=user_prompt_3,
    )
    print(f"[Recorded] {len(changes_3)} changes. "
          f"Window: {manager._working_memory.get_window_stats()}")

    # ── TURN 4: Rate limiting (this may trigger eviction!) ─────────────────
    print("\n" + "─" * 50)
    print("TURN 4: 'Add rate limiting to login endpoint'")
    print("─" * 50)

    user_prompt_4 = (
        "Add rate limiting to the login endpoint — max 5 attempts per minute "
        "per IP address to prevent brute force attacks"
    )

    wm_stats = manager._working_memory.get_window_stats()
    print(f"\n[Working Memory Before Turn 4] "
          f"{wm_stats['active_turns']} turns, "
          f"{wm_stats['total_tokens']} tokens "
          f"({wm_stats['utilization_pct']}% of budget)")

    manager.record_user_turn(user_prompt_4)
    sim_response_4 = llm.generate(user_prompt_4)

    rate_limit_content = """@auth_routes.route("/login", methods=["POST"])
@limiter.limit("5 per minute")
def login():
    # rate limited login endpoint
    pass
"""
    simulate_file_write("routes/auth_routes.py", rate_limit_content)
    simulate_file_write("extensions.py", sim_response_4["files"].get(
        "extensions.py", "# limiter setup"
    ))

    _, changes_4 = manager.record_assistant_turn(
        content=sim_response_4["text"],
        file_writes={
            "routes/auth_routes.py": rate_limit_content,
            "extensions.py": sim_response_4["files"].get("extensions.py", ""),
        },
        user_intent=user_prompt_4,
    )

    wm_stats_after = manager._working_memory.get_window_stats()
    print(f"\n[Working Memory After Turn 4] "
          f"{wm_stats_after['active_turns']} turns "
          f"(eviction {'triggered ✓' if wm_stats_after['active_turns'] < 8 else 'not triggered'})")

    # Show episodic summaries
    summaries = manager._episodic_memory.get_current_session_summaries()
    if summaries:
        print(f"\n[Episodic Memory] {len(summaries)} summary(ies) created:")
        for i, s in enumerate(summaries, 1):
            print(f"\n  Summary {i} ({s.token_count} tokens):")
            # Show first 400 chars of summary
            print("  " + s.summary_text[:400].replace("\n", "\n  "))

    # Show change log
    print(f"\n[Change Log] Total file changes recorded: "
          f"{len(manager.get_recent_changes(50))}")
    for change in manager.get_recent_changes(6):
        print(f"  [{change.change_type.value.upper()}] {change.file_path} "
              f"(+{change.lines_added}/-{change.lines_removed}): "
              f"{change.description[:60]}")

    # End session
    print("\n[Ending Session 1]")
    session_summary = manager.end_session()
    print(f"Session 1 Summary:")
    print(f"  Files modified:  {session_summary['files_modified_count']}")
    print(f"  Total changes:   {session_summary['total_file_changes']}")
    print(f"  Net lines added: {session_summary['net_lines_added']}")

    return session_id


# ═══════════════════════════════════════════════════════════════════════════
# SESSION 2: Continue development + undo a previous change
# ═══════════════════════════════════════════════════════════════════════════

def run_session_2(manager: MemoryManager, llm: SimulatedLLM) -> None:
    """
    Session 2: Continuing development the "next day".

    Demonstrates:
    - Cross-session context recall (episodic summaries from Session 1)
    - REVERT intent detection + change log search
    - FIX_BUG intent with semantic code retrieval
    - The system "remembering" what was built in Session 1
      even though the LLM has never seen those turns
    """
    print("\n\n" + "═" * 65)
    print("SESSION 2: Next day — continuing development")
    print("═" * 65)
    print("(Simulates user returning after closing the browser)")
    print("(The LLM has NO memory of Session 1 — only our system does)")

    session_id = manager.start_session()
    print(f"New Session ID: {session_id}")

    # ── TURN 1: Add profile endpoint ──────────────────────────────────────
    print("\n" + "─" * 50)
    print("TURN 1: 'Add /profile endpoint'")
    print("─" * 50)

    user_prompt_5 = (
        "Add a /profile endpoint to get the current user's details. "
        "It should be protected and require a valid JWT token."
    )

    # This is an ADD_FEATURE intent — should retrieve architectural context
    # from semantic memory + cross-session episodic summaries
    context_5 = manager.build_context(user_prompt_5)

    print(f"\n[Context Assembled] {context_5.total_token_estimate} tokens")
    print(f"[Cross-session recall] Episodic summaries included: "
          f"{bool(context_5.episodic_summaries_text)}")

    if context_5.episodic_summaries_text:
        print("\n[What the AI now knows from Session 1 (via episodic memory)]:")
        preview_text = context_5.episodic_summaries_text[:600]
        print("  " + preview_text.replace("\n", "\n  "))
        print("  ...")

    if context_5.semantic_chunks:
        print(f"\n[Semantic retrieval] Found {len(context_5.semantic_chunks)} "
              f"relevant chunks from previous session's code:")
        for chunk in context_5.semantic_chunks[:4]:
            print(f"  → {chunk.name} in {chunk.file_path}")

    manager.record_user_turn(user_prompt_5)

    profile_code = '''@auth_routes.route("/profile", methods=["GET"])
@jwt_required()
def get_profile():
    """Get current authenticated user\'s profile."""
    from flask_jwt_extended import get_jwt_identity
    user_id = get_jwt_identity()
    user = User.query.get_or_404(user_id)
    return jsonify({
        "id": user.id,
        "email": user.email,
        "created_at": user.created_at.isoformat(),
        "is_active": user.is_active,
    }), 200
'''
    simulate_file_write("routes/profile_routes.py", profile_code)

    _, changes_5 = manager.record_assistant_turn(
        content=(
            "I've added the /profile endpoint in a new file routes/profile_routes.py. "
            "It uses @jwt_required() from Flask-JWT-Extended "
            "(following the existing auth pattern from auth_routes.py) "
            "and returns the user details in JSON format."
        ),
        file_writes={"routes/profile_routes.py": profile_code},
        user_intent=user_prompt_5,
    )
    print(f"\n[Recorded] {len(changes_5)} file change(s)")

    # ── TURN 2: Fix bug in login endpoint ─────────────────────────────────
    print("\n" + "─" * 50)
    print("TURN 2: 'Login endpoint not handling wrong passwords correctly'")
    print("─" * 50)

    user_prompt_6 = (
        "The login endpoint we built is not handling wrong passwords correctly — "
        "it seems to crash instead of returning a 401. Can you fix it?"
    )

    # FIX_BUG intent — should cast wider semantic search net
    preview_6 = manager.get_context_preview(user_prompt_6)
    print(f"\n[Context Preview]")
    print(f"  Intent:          {preview_6['detected_intent']}")
    print(f"  Semantic k:      {preview_6['semantic_k']} (higher for bug fixes)")
    print(f"  Change log limit:{preview_6['change_log_limit']}")

    context_6 = manager.build_context(user_prompt_6)
    print(f"\n[Context] {context_6.total_token_estimate} tokens")
    print(f"[Change log retrieved]:\n"
          f"  {context_6.recent_changes_text[:300] if context_6.recent_changes_text else 'none'}...")

    manager.record_user_turn(user_prompt_6)

    fixed_login = '''@auth_routes.route("/login", methods=["POST"])
@limiter.limit("5 per minute")
def login():
    """Authenticate user - fixed null password handling."""
    data = request.get_json() or {}
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")
    
    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400
    
    user = User.query.filter_by(email=email, is_active=True).first()
    if not user:
        return jsonify({"error": "Invalid credentials"}), 401
    
    try:
        password_valid = bcrypt.checkpw(
            password.encode("utf-8"),
            user.password_hash.encode("utf-8")
        )
    except Exception:
        return jsonify({"error": "Invalid credentials"}), 401
    
    if not password_valid:
        return jsonify({"error": "Invalid credentials"}), 401
    
    access_token = create_access_token(identity=user.id)
    refresh_token = create_refresh_token(identity=user.id)
    return jsonify({
        "access_token": access_token,
        "refresh_token": refresh_token,
    }), 200
'''
    simulate_file_write("routes/auth_routes.py", fixed_login)

    _, changes_6 = manager.record_assistant_turn(
        content=(
            "Bug fixed: The crash was caused by missing null-check on the "
            "password value before calling bcrypt.checkpw(). "
            "If password is None or empty, bcrypt raises an exception. "
            "I added explicit empty field validation at the start of the "
            "login handler and wrapped the bcrypt call in a try/except. "
            "Also added .encode('utf-8') explicitly to both strings "
            "to prevent encoding errors.\n\n"
            "Files changed: routes/auth_routes.py"
        ),
        file_writes={"routes/auth_routes.py": fixed_login},
        user_intent=user_prompt_6,
    )
    print(f"\n[Recorded] Bug fix: {changes_6[0].description if changes_6 else 'none'}")

    # ── TURN 3: REVERT the rate limiting change ───────────────────────────
    print("\n" + "─" * 50)
    print("TURN 3: 'Undo the rate limiting change we made earlier'")
    print("─" * 50)
    print("(This references a change from SESSION 1 — cross-session recall!)")

    user_prompt_7 = (
        "Undo the rate limiting change we made earlier to the login endpoint. "
        "The Flask-Limiter is causing issues in our test environment."
    )

    # REVERT intent — should search change log deeply for rate limiting change
    preview_7 = manager.get_context_preview(user_prompt_7)
    print(f"\n[Context Preview]")
    print(f"  Intent:          {preview_7['detected_intent']} ← REVERT detected!")
    print(f"  Change log limit:{preview_7['change_log_limit']} (deep search for REVERT)")

    # Search the change log for the rate limiting change
    print("\n[Searching change log for 'rate limiting'...]")
    rate_limit_changes = manager.search_changes("rate limiting")
    if rate_limit_changes:
        print(f"  Found {len(rate_limit_changes)} matching change(s):")
        for c in rate_limit_changes:
            print(
                f"    [{c.timestamp.strftime('%H:%M')}] "
                f"{c.file_path}: {c.description}"
            )
    else:
        print("  No matching changes found in change log")

    context_7 = manager.build_context(user_prompt_7)
    print(f"\n[Context] {context_7.total_token_estimate} tokens assembled")
    print(f"  Change log in context: {bool(context_7.recent_changes_text)}")

    manager.record_user_turn(user_prompt_7)

    # Undo: restore the non-rate-limited version
    reverted_login = fixed_login.replace("@limiter.limit(\"5 per minute\")\n", "")
    simulate_file_write("routes/auth_routes.py", reverted_login)

    # Also remove extensions.py limiter setup
    simulate_file_write("extensions.py", "# Flask-Limiter removed per user request")

    _, changes_7 = manager.record_assistant_turn(
        content=(
            "I've reverted the rate limiting change. Removed:\n"
            "1. The @limiter.limit('5 per minute') decorator from the login route\n"
            "2. The Limiter setup from extensions.py\n\n"
            "The login endpoint now works without rate limiting. "
            "If you need rate limiting in the future, it can be re-added "
            "without the Flask-Limiter extension using a Redis-based approach instead."
        ),
        file_writes={
            "routes/auth_routes.py": reverted_login,
            "extensions.py": "# Flask-Limiter removed per user request",
        },
        user_intent=user_prompt_7,
    )
    print(f"\n[Recorded] Revert complete. "
          f"{len(changes_7)} file(s) updated.")

    # ── Final Statistics ───────────────────────────────────────────────────
    print("\n" + "─" * 50)
    print("SESSION 2 COMPLETE — Final Memory System Statistics")
    print("─" * 50)

    stats = manager.get_project_stats()
    print(f"\nProject Memory Statistics:")
    print(f"  Total conversation turns:  {stats['total_turns']}")
    print(f"  Total file changes:        {stats['total_file_changes']}")
    print(f"  Indexed code chunks:       {stats['indexed_code_chunks']}")
    print(f"  Active rules:              {stats['active_rules']}")

    if "working_memory" in stats:
        wm = stats["working_memory"]
        print(f"\nWorking Memory (L1):")
        print(f"  Active turns:   {wm['active_turns']} / {wm['max_turns']}")
        print(f"  Token usage:    {wm['total_tokens']} / {wm['token_budget']}")
        print(f"  Utilization:    {wm['utilization_pct']}%")

    if "semantic_index" in stats:
        si = stats["semantic_index"]
        print(f"\nSemantic Index (L3):")
        print(f"  Total vectors:  {si['total_vectors']}")
        print(f"  Active chunks:  {si['active_chunks']}")
        print(f"  FAISS available:{si['faiss_available']}")

    print(f"\nAll Rules in Procedural Memory (L4):")
    print(manager.get_rules_summary())

    session_summary = manager.end_session()
    print(f"\nSession 2 Summary:")
    print(f"  Files modified: {session_summary['files_modified_count']}")
    print(f"  Net lines added:{session_summary['net_lines_added']}")


# ═══════════════════════════════════════════════════════════════════════════
# MAIN ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════

def main():
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║   Dynamic Memory Management System — POC Demo               ║")
    print("║   4-Layer Memory: Working → Episodic → Semantic → Procedural║")
    print("╚══════════════════════════════════════════════════════════════╝")

    # Set up project directory
    Path(PROJECT_ROOT).mkdir(parents=True, exist_ok=True)

    # Check for real API key
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if api_key:
        print("\n✓ ANTHROPIC_API_KEY found — will use real Claude API")
    else:
        print("\n⚠ No ANTHROPIC_API_KEY — using simulated LLM responses")
        print("  Set ANTHROPIC_API_KEY env var to use real Claude")

    # Initialize the memory system
    print("\n[Initializing Memory System...]")
    config = create_demo_config()
    manager = MemoryManager.create(
        project_id=PROJECT_ID,
        project_name=PROJECT_NAME,
        project_root=PROJECT_ROOT,
        llm_api_key=api_key,
        llm_provider="anthropic",
        config=config,
    )

    # Initialize simulated LLM
    llm = SimulatedLLM()

    # Run both sessions
    run_session_1(manager, llm)
    time.sleep(0.5)  # Brief pause between sessions
    run_session_2(manager, llm)

    print("\n" + "═" * 65)
    print("POC DEMO COMPLETE")
    print("═" * 65)
    print("\nMemory store persisted to: .demo_memory_store/")
    print("  memory.db         ← SQLite database (all turns, changes, rules)")
    print("  chunks.index      ← FAISS vector index (code embeddings)")
    print("  chunks_meta.json  ← Vector store metadata")
    print("\nTo inspect: sqlite3 .demo_memory_store/memory.db")
    print("  .tables")
    print("  SELECT file_path, description FROM file_changes;")
    print("  SELECT title, content FROM project_rules;")
    print("  SELECT summary_text FROM episodic_summaries;")


if __name__ == "__main__":
    main()
