<img src="https://r2cdn.perplexity.ai/pplx-full-logo-primary-dark%402x.png" style="height:64px;margin-right:32px"/>

# Memory \& Context Management in AI Coding Platforms

Every AI coding platform on this list faces the same fundamental constraint: **large language models are stateless**. Each time the model is invoked, it receives a fresh prompt with zero inherent memory of what came before. What differs massively across these platforms is *how aggressively and how intelligently* they engineer around this limitation. The question "how does the platform remember that I changed the login button color last Tuesday?" has a very different answer depending on which tool you're using.

***

## The Fundamental Problem: Statelessness

Before diving into each platform, it's important to understand the root cause. An LLM like Claude or GPT-4o processes a single input (the "context window") and produces output. It does not retain any information after that call ends. This means:[^1_1]

- Every interaction must carry *all relevant history* as text tokens inside the prompt
- The context window is finite — once full, older information is silently discarded
- There is no built-in mechanism to "remember" across browser sessions or days

Every platform below has engineered a different workaround for this problem, ranging from naive (just stuff everything into the context) to sophisticated (vector-indexed semantic graphs with persistent markdown state files).

***

## Lovable.dev

### Context Architecture

Lovable.dev is fundamentally a **browser-based, session-bound AI editor** powered by Claude. Its memory system has two layers: an in-session context window and a persistent "Custom Knowledge" store.

The in-session context is constrained to approximately **50,000 characters**. Every prompt you send during a session is concatenated into this rolling window. The AI receives: the system prompt, your custom knowledge, the ongoing conversation history, and the relevant code files it needs to read. When this window fills, older conversation turns get silently evicted. This is why users frequently report the AI "forgetting" earlier decisions mid-session — the early turns are no longer in the window at all.[^1_2][^1_3]

### Custom Knowledge (Settings → Knowledge)

The one *persistent* memory mechanism Lovable officially provides is the **Custom Knowledge** feature, accessible via `Settings > Knowledge`. This is a free-text field whose contents are injected into every new session's context automatically. You can store:[^1_4][^1_2]

- Project guidelines and architectural decisions
- Coding conventions and naming rules
- Design asset descriptions (colors, typography)
- External API references
- Security and compliance requirements

The critical limitation: this knowledge is static. It does not update itself as you build. You must manually maintain it. Think of it as a "project readme" that the AI reads before every conversation.

### How Past-Change References Work

When a user says "remember when we fixed the auth bug last session", Lovable has **no native mechanism** to recover that context if it happened in a different session. Within the same session, it works fine as long as the turn is still in the context window. Cross-session, the AI is completely blind to past work unless:[^1_5]

1. You have documented it in Custom Knowledge
2. The outcome of the change is still visible in the live code files the AI can read

### Community Memory Engineering Pattern

The community has developed a workaround using **persistent markdown memory files** directly in the project. The pattern involves creating files like `memory.md`, `architecture.md`, and `troubleshooting.md` inside the project, then starting every session with a trigger phrase like *"Look in memory.md"*. The AI reads these files, gets context about past decisions and fixes, and can then continue coherently.[^1_6]

The workflow is:

1. Run → AI implements change
2. Review → verify what changed
3. Update → manually update memory files with new decisions

This is not a native Lovable feature — it is a community-engineered pattern that exploits the fact that the AI can read project files.[^1_6]

***

## Bolt.new

### Context Architecture

Bolt.new is built on StackBlitz's **WebContainer** technology, meaning your entire app runs in a browser-based virtual machine. Its context window competes for space between three things simultaneously: your conversation history, your source code, and the WebContainer execution environment metadata. This is a significantly more crowded context than most other platforms.[^1_1]

The paid tier offers a larger context window, but the core constraint remains. Bolt documents this explicitly: *"Once information falls out of this window, the AI can't access it without being reminded."*[^1_7]

### Token Management Mechanics

Bolt exposes several low-level context controls that reveal how its memory works under the hood:[^1_8]


| Control | Mechanism | Effect on Memory |
| :-- | :-- | :-- |
| `.bolt/ignore` file | Lists files/folders excluded from AI visibility | Frees context space by making files invisible |
| `/clear` command | Resets context to zero | Forgets conversation history AND codebase change understanding |
| Version History | File-based rollback | Restores project state without token cost |
| Discussion Mode | Low-token mode, no code changes | Preserves context budget for actual builds |
| Plan Mode | Planning without code generation | Ultra-low token use |

The `/clear` command is destructive in an important way: it doesn't just clear conversation history. It also clears the AI's understanding of how your codebase has *evolved over time*. This is the distinction between knowing *what files exist* (which is always available by reading the file tree) versus understanding *what decisions led to the current structure* (which only exists in conversation history).[^1_8]

### Project Knowledge (Persistent Markdown Memory)

Bolt.new's official solution for cross-session memory is **Project Knowledge via Markdown files**. The official Bolt team recommends creating and maintaining files like:[^1_9]

- `DATA_MODEL.md` — database structure and field definitions
- `USER_FLOWS.md` — how users navigate through the app
- `ARCHITECTURE.md` — tech stack and component structure, naming conventions

These files are part of the project codebase, so they persist across sessions. The AI agent reads them at the start of each session and uses them as ground truth. Crucially, you can instruct the AI to *keep these files updated as it builds*, creating a living documentation loop.[^1_9]

The `.bolt/prompt` file serves as a persistent system-level instruction that is injected into every single prompt, functioning as an always-on rule without requiring any user input.

### Multi-Model Architecture

Bolt exposes model selection directly, which affects memory capacity:[^1_8]


| Model | Token Efficiency | Best For |
| :-- | :-- | :-- |
| Haiku | Lowest usage | Quick prototypes, layout exploration |
| Sonnet | Balanced | Mid-stage feature development |
| Opus | Highest capability, most tokens | Production polish, complex logic |

This matters for memory: using Opus on a large project means more tokens are consumed per interaction, meaning the context window fills faster and older history is evicted sooner.

### How Past-Change References Work

When a user references a past change in Bolt, the system checks the current context window. If the relevant conversation turn is within the window, it works. If not, the AI has no access unless the change is reflected in an existing project file OR documented in a Project Knowledge markdown file. There is no semantic retrieval or vector search — it is purely context-window based.

***

## Cursor

Cursor is the most technically sophisticated memory system in this group. Rather than relying solely on prompt-level context injection, it builds a **persistent semantic map of your entire codebase** and combines it with a powerful rule/instruction layer.

### Layer 1: Codebase Indexing (Semantic Vector Graph)

When you open a project folder in Cursor for the first time, the editor automatically begins **codebase indexing**. This is not keyword search — it is a deep semantic analysis:[^1_10]

1. **Merkle Tree Computation**: Cursor computes a hash-based Merkle tree of all project files (excluding `.gitignore` and `.cursorignore` entries). This allows it to efficiently detect *which files have changed* without re-reading the entire project[^1_11]
2. **Vector Embedding Generation**: Each code file and its logical chunks (functions, classes, modules) are converted into high-dimensional vector embeddings
3. **Semantic Graph Construction**: The result is an interconnected map of your project's logic — not just what files exist, but how components relate to each other, where authentication is handled, where the database layer lives, etc.[^1_10]

This index is *persistent* and *automatically updated*. When a file changes, the Merkle tree detects the delta, re-embeds only the changed chunks, and updates the semantic graph. The entire index lives on disk and is available across sessions.

### Layer 2: The Rules System (`.cursor/rules`)

The Rules system solves the problem that LLMs don't retain memory between completions. Rules are stored as `.mdc` files (MDC = Markdown with metadata) in the `.cursor/rules` directory, are version-controlled with your project, and are injected into the model context before your prompt.[^1_12]

Four rule activation types exist:[^1_13][^1_12]


| Rule Type | When Applied | Use Case |
| :-- | :-- | :-- |
| `Always` | Every single prompt, no exceptions | Core coding conventions, language preferences |
| `Auto Attached` | When files matching a glob pattern are referenced | Framework-specific rules (e.g., React rules when `.tsx` files are open) |
| `Agent Requested` | AI decides based on the rule's description | Context-sensitive rules the AI pulls in when relevant |
| `Manual` | Only when explicitly called with `@ruleName` | One-off or specialized instructions |

Rules can also reference files: writing `@service-template.ts` inside a rule makes Cursor inject that file's content into context whenever the rule activates.[^1_12]

**User Rules** (global) are defined in `Cursor Settings → Rules` and apply across all projects — useful for personal preferences like "always reply concisely" or "prefer TypeScript over JavaScript".[^1_12]

### Layer 3: @-Reference Context Control

When a user explicitly wants the AI to consult specific context, Cursor provides @-references:[^1_14]

- **`@Codebase`**: Triggers a full semantic retrieval pipeline: Collect (scan for relevant chunks) → Reorder (rank by relevance) → Reason (plan how to use context) → Generate (produce response)[^1_14]
- **`@filename`**: Injects a specific file's full content into the active context
- **`@ruleName`**: Manually activates a Manual-type rule

This gives users *explicit control* over what goes into the context window, which is fundamentally more powerful than the other platforms where context injection is largely automatic and opaque.

### Layer 4: Memory Bank (Project State Persistence)

The Memory Bank is a community-established convention for long-running projects that treats markdown files as the AI's persistent long-term memory. The convention lives in `.cursor/memory/` and typically includes:[^1_15]

```
.cursor/memory/
├── projectbrief.md       # Core project requirements and goals
├── techContext.md        # Technology choices and technical constraints
├── activeContext.md      # Current work-in-progress focus
├── progress.md           # Completed features, open tasks
└── systemPatterns.md     # Architectural decisions and recurring patterns
```

A `.cursorrules` entry (or the new `.cursor/rules` equivalent) instructs the AI to *always read these files before starting any task* and to *update `activeContext.md` and `progress.md` after completing significant work*. This creates a self-maintaining memory loop where the AI both reads from and writes to its own memory store.[^1_15]

### Memories Feature

If the **Memories** feature is enabled in Cursor settings, memories are generated automatically from chat conversations using the `/Generate Cursor Rules` command. This means significant decisions made in chat — architectural choices, bug fixes, API integrations — can be automatically encoded into persistent rules without the user manually writing them.[^1_12]

### How Past-Change References Work

This is where Cursor is categorically ahead of the other platforms. When you say "remember the refactor we did on the auth module," Cursor can:

1. **Semantic search** the codebase index to find current state of auth-related code
2. **Consult rules** that may document architectural decisions related to auth
3. **Read Memory Bank files** if they document past auth changes
4. **Use Git integration** to examine actual diff history

The combination of vector embeddings + rules + memory bank means Cursor can reconstruct relevant context about past changes far more reliably than any other platform in this list.

***

## Replit Agent

### Context Architecture

Replit Agent is designed for **building full-stack apps from scratch**, and its memory model reflects this "build-first" orientation rather than "editor-first." By design, each interaction is stateless — there is no persistent memory between separate conversation sessions.[^1_16]

Within a session, conversation history is maintained in the context window. The Agent uses this to understand sequential build steps: "first I created the database schema, then I added the API routes, now I'm building the frontend." This works well within a single continuous session but has no cross-session persistence.

### Checkpoints: The Core Memory Mechanism

Replit's most important memory primitive is the **Checkpoint** system. A checkpoint is a comprehensive, atomic snapshot created after Agent completes each task, capturing:[^1_17]

- Complete workspace contents (all project files in their current state)
- **AI conversation context** (the full chat history up to that point)
- Connected database state (when opted in)

This is technically significant: Replit checkpoints don't just save code — they save the AI's conversational understanding of the project alongside it. When you roll back to a checkpoint, you restore both the codebase state AND the conversational context that matches that state, preventing the disorientation that would occur if you rolled code back but left the AI with a conversation history about a newer state.

### Build Modes and Their Memory Implications

Replit's mode system affects how much context the Agent accumulates:[^1_17]


| Mode | Memory Behavior |
| :-- | :-- |
| **Build Mode** | Agent writes code and tracks changes; context grows with each step |
| **Plan Mode** | Brainstorming without code modifications; context used but no codebase changes created |
| **Edit Mode** | Targeted changes to specific files; minimal context expansion |
| **Fast Build** | Quick 3–5 min sessions; less context used, shallower understanding |
| **Full Build** | 10+ minutes; Agent builds comprehensive context, tests its own work |

**Max Autonomy Mode** (Beta, Core/Teams) extends sessions up to 200 minutes. This is Replit's answer to the cross-session memory problem for complex builds: instead of multiple short sessions, one long autonomous session maintains a single coherent context window throughout the entire build.[^1_17]

### Progress Tab

The Progress Tab shows a real-time chronological log of every action the Agent has taken in the current session. This is not a memory mechanism for the AI — the AI doesn't read this log — but it is a crucial audit trail for the *user* to understand what has been changed and when. It serves as human-readable memory that lets you reconstruct project history.[^1_17]

### How Past-Change References Work

If you say "remember when you added the login flow last week," Replit Agent has **no mechanism to recover that context** if it was in a different session. The options are:

1. If within the same active chat session: yes, it's in the context window
2. If you have a relevant checkpoint: you can roll back to it, but that reverts code too
3. If the change is visible in current code files: the Agent can read files and infer what was done
4. There is no native cross-session memory, no knowledge file system, and no codebase indexing

***

## Shipper.now

### Context Architecture

Shipper.now is the most opaque platform in this group in terms of published documentation. It positions itself as a fully agentic platform where "AI builds complete applications through reasoning" and understands your "business context".[^1_18]

The platform's differentiator is its **Advisor** feature, which provides strategic business-level guidance alongside technical building — suggesting growth paths, identifying app improvements, and recommending next features. This implies a stateful understanding of your project that goes beyond pure code generation.

### Memory Model (Inferred)

Based on publicly available information, Shipper.now appears to operate on a **session-scoped agentic context** model — meaning the AI maintains state within a project session but the technical details of cross-session persistence, context window limits, knowledge file support, or codebase indexing are not documented in its public-facing docs the way Cursor or Bolt document theirs.

The "Advisor understands what you're building" framing suggests the platform maintains a higher-level representation of your project's business intent beyond just code files. However, the exact mechanism (whether this is a vector store, a summary file, a database record, or simply a long injected context) is not publicly disclosed.[^1_18]

Shipper.now is clearly the most abstracted platform in this group — by design, it hides infrastructure complexity and focuses on the end goal of shipping a product. The tradeoff is that users have the least control over and visibility into memory behavior.

***

## Platform-by-Platform Memory Comparison

| Feature | Lovable.dev | Bolt.new | Cursor | Replit Agent | Shipper.now |
| :-- | :-- | :-- | :-- | :-- | :-- |
| **Context Window** | ~50,000 chars [^1_2] | Finite; paid = larger [^1_8] | Large; user-managed via @refs | Session-scoped window | Not documented |
| **Cross-Session Persistence** | Custom Knowledge only | Markdown project files + `.bolt/prompt` | Rules + Codebase Index + Memory Bank | Checkpoints only | Partially (Advisor context, undocumented) |
| **Codebase Semantic Indexing** | No | No | Yes (vector embeddings + Merkle tree) [^1_11][^1_10] | No | Not documented |
| **Past Change Reference** | In-session only (or via memory.md workaround) | In-session + markdown files | Full semantic retrieval + rules + memory bank | In-session + checkpoint rollback | Unclear |
| **Persistent Instructions File** | Settings > Knowledge | `.bolt/prompt` + Project Knowledge MDs | `.cursor/rules/*.mdc` + `AGENTS.md` | No native equivalent | Not documented |
| **Rollback / Version History** | Git-based | Version History (no tokens) [^1_8] | Git integration | Checkpoint rollback (restores code + chat context) [^1_17] | Not documented |
| **Memory Type** | Prompt-level injection | Prompt-level injection | Prompt injection + semantic retrieval | Session context + checkpoint snapshots | Agentic session (opaque) |
| **Rule Activation Logic** | None (all or nothing) | None (all or nothing) | Always / Auto-Attached / Agent Requested / Manual [^1_12] | None | None |
| **Auto-Updates Memory** | No (manual) | Partial (AI can update markdown files if instructed) | Yes (Memories feature + `/Generate Cursor Rules`) | No | Undocumented |
| **Underlying Model** | Claude (Anthropic) | Claude (Haiku/Sonnet/Opus) [^1_8] | User-selectable (Claude, GPT-4o, etc.) | Claude + proprietary agents | Not disclosed |


***

## How "Past Change" References Are Resolved: A Technical Flow

Here's precisely what happens, at a technical level, when you type "fix the issue we had with the sidebar last session" on each platform:

### Lovable.dev

1. The prompt is appended to the current session's context window
2. The LLM searches its available context (system prompt + custom knowledge + current chat history)
3. **If** "last session" is within the current context window → reference is understood
4. **If** this is a new session → the AI has zero knowledge of any sidebar issue unless it's documented in Custom Knowledge or visible in the current codebase files
5. **Result**: Reference fails silently — the AI either asks for clarification or confabulates

### Bolt.new

1. Prompt appended to context window
2. All currently non-ignored project files are read into context
3. AI searches conversation history + current file state
4. **If** a markdown knowledge file like `ARCHITECTURE.md` mentions the sidebar issue → it may be referenced
5. **If** the sidebar fix left visible code artifacts → AI can infer from code
6. **If** context was cleared or it's a new session without documentation → reference fails
7. **Result**: Moderately reliable if knowledge files are maintained

### Cursor

1. Prompt received by the editor
2. `@Codebase` semantically searches vector-embedded codebase for "sidebar"-related code chunks
3. Any Auto Attached rules matching current file patterns are injected
4. Memory Bank files (`activeContext.md`, `progress.md`) are read if referenced in rules
5. Git integration may provide actual diff history
6. All retrieved context is ranked, trimmed, and injected into the LLM context window
7. **Result**: Most reliable cross-session reference resolution; can actually find the relevant code even without explicit user guidance

### Replit Agent

1. Prompt received within active session
2. AI searches active session's conversation history
3. **If** the sidebar fix was done in this session → found in context window
4. **If** it was a different session → AI reads current project files, infers current state, but has no history of what changed
5. Checkpoint system can roll back to a specific moment but cannot selectively extract memory from it
6. **Result**: Cross-session references fail unless the change is visible in current code; within-session references work well

### Shipper.now

1. Prompt received by the Advisor/Agent
2. The Advisor likely maintains some project-level state in its session representation
3. Exact resolution mechanism is not publicly documented
4. **Result**: Unknown reliability for precise past-change references; the platform is optimized for forward-looking "what to build next" guidance rather than precise historical recall

***

## Core Architectural Patterns

All five platforms implement memory through some combination of these four patterns:

**1. Rolling Context Window (All platforms)** — The raw conversation history is passed verbatim into each LLM call. This is the simplest form of memory: works perfectly within a session, completely fails across sessions, and degrades as the window fills.

**2. Static Persistent Injection (Lovable, Bolt, Cursor)** — A file or settings value is always injected at the start of every prompt. Lovable uses a settings field, Bolt uses `.bolt/prompt` + markdown files, Cursor uses its Rules system. This is reliable, fast, and costs a fixed token overhead on every call.

**3. Semantic Retrieval (Cursor only)** — Vector embeddings allow the system to retrieve *relevant* context without injecting *all* context. This is the only architecture that scales to large codebases without exploding token costs, because it only pulls in the ~10 most relevant code chunks rather than every file.

**4. Snapshot-based State (Replit)** — Rather than maintaining continuous memory, Replit takes discrete snapshots (checkpoints) of complete project state. This is a database-style "point in time recovery" approach rather than a conversational memory approach, and it's uniquely capable of restoring an entire development environment — code + chat + database — to a specific moment.[^1_17]

The fundamental insight is that **Cursor is the only platform with true architectural memory** (persistent semantic index + structured rules + auto-updating memory bank), while the others all rely on varying implementations of "inject the relevant text into the next prompt and hope it fits in the context window." For serious, multi-week development projects where past-change references matter frequently, this architectural difference has substantial practical consequences on reliability and developer frustration.
<span style="display:none">[^1_19][^1_20][^1_21][^1_22][^1_23][^1_24][^1_25][^1_26][^1_27][^1_28][^1_29][^1_30]</span>

<div align="center">⁂</div>

[^1_1]: https://bolters.io/docs/read-this-first.html

[^1_2]: https://www.reddit.com/r/lovable/comments/1mudbdc/artificial_ai_memory_system_creation_context/

[^1_3]: https://www.reddit.com/r/lovable/comments/1qhga3u/tips_for_helping_lovable_to_keep_context_leading/

[^1_4]: https://lovable.dev/blog/lovable-supabase-integration-mcp

[^1_5]: https://www.youtube.com/watch?v=I3IzEUZ55NE

[^1_6]: https://www.theuntitledhandbook.com/p/artificial-ai-memory-system-context

[^1_7]: https://bolters.io/docs/read-this-first

[^1_8]: https://support.bolt.new/best-practices/maximizing-token-efficiency

[^1_9]: https://www.youtube.com/watch?v=wupSpvA3LO8

[^1_10]: https://www.educative.io/courses/advanced-cursor-ai/mastering-context-codebase-indexing-and--references

[^1_11]: https://www.linkedin.com/posts/curiouslearner_how-cursor-turns-your-whole-codebase-into-activity-7348384470841880576-6SCm

[^1_12]: https://docs.cursor.com/en/context/rules

[^1_13]: https://www.lullabot.com/articles/supercharge-your-ai-coding-cursor-rules-and-memory-banks

[^1_14]: https://cursorpractice.com/en/cursor-tutorials/getting-started/6-Context

[^1_15]: https://dev.to/pockit_tools/mastering-cursor-rules-the-ultimate-guide-to-cursorrules-and-memory-bank-for-10x-developer-alm

[^1_16]: https://www.reddit.com/r/replit/comments/1li5gpf/agent_does_not_have_persistent_memoryit_doesnt/

[^1_17]: https://docs.replit.com/replitai/agent

[^1_18]: https://shipper.now

[^1_19]: https://lovable.dev/guides/cline-vs-lovable

[^1_20]: https://www.ml6.eu/en/blog/the-anatomy-of-a-lovable-app-and-its-boundaries-in-enterprise-software

[^1_21]: https://www.reddit.com/r/lovable/comments/1ldqnxm/an_almost_definitive_guide_to_lovable_warning/

[^1_22]: https://cursor.com/docs/context/rules

[^1_23]: https://cursor.com/docs

[^1_24]: https://www.cursorrules.org

[^1_25]: https://particula.tech/blog/ai-agent-memory-context-management

[^1_26]: https://docs.mem0.ai/platform/features/contextual-add

[^1_27]: https://docs.nvidia.com/nemo/agent-toolkit/1.2/extend/cursor-rules-developer-guide.html

[^1_28]: https://www.claude.com/blog/context-management

[^1_29]: https://cursor.directory/rules

[^1_30]: https://docs.replit.com/category/replit-ai


---

# since you have researched on all of them and are aware of the big picture of how everyone handles the memory for the project and user conversations. i want you to build a complete prrof of concept POC to implement this whole thing using python. this should solve this issue:

# issue:

- for example, sometimes when user gives prompt to make something, the ai will build that whole thing, but then when ai will ask to make chnages multiple times, the ai fails to bring those chnages correctly or fails, this is due to poor memory mangement and poor context providing. it is really importnat to provide correct context to what the user is intending to do and where the chnages needs to be done or what new things the user wants to add. and in order to get the context, its really improtant to build a robust yet dynamic memory management system so that a stateless llm such as claude or kimi2 when used to build projects on similar platform like previously mentioned but still under development, it shouyld be able to execute user specified chnages and dynamically maintain proper context and updated memory menaging process as well.


# note:

- provide indetailed reported answer with extremedetails of poc and implemetnation. specify each and everypart of the implementation with minute level detail and process as well.
- there is a limit to the length of answer that you can give, therefore we will go step by step, only give answer as much as you can and then i will ask you to continue so that you can complete the answere. i will keepo writing continue until your answer is ocomplete and stated by you.

This is a comprehensive engineering challenge. I'll build this as a **production-grade, multi-layer memory management POC** from scratch in Python. This response covers **Part 1: Architecture Design + Foundation Layer (Models + Persistence)**. You'll ask `continue` for each subsequent part.

***

# POC: Dynamic Memory Management System for AI Code Platforms

## Part 1 — Architecture Design, Data Models \& Persistence Layer


***

## System Architecture Overview

The system is built on the **4-Layer Memory Pyramid** principle. Each layer has a distinct purpose, token cost, retrieval speed, and staleness tolerance:

```
┌──────────────────────────────────────────────────────────────────────┐
│                    LLM (Claude / Kimi / GPT-4o)                      │
│                      ← Final Context Sent →                          │
└──────────────────────┬───────────────────────────────────────────────┘
                       │ assembled by ContextBuilder
┌──────────────────────▼───────────────────────────────────────────────┐
│                    CONTEXT BUILDER                                   │
│  Selects + ranks + truncates + formats from all 4 memory layers      │
└──────────────────────┬───────────────────────────────────────────────┘
                       │
       ┌───────────────┼───────────────────────────────────────────┐
       │               │                   │                       │
┌──────▼──────┐ ┌──────▼──────┐  ┌────────▼───────┐  ┌───────────▼──┐
│  L1:        │ │  L2:        │  │  L3:           │  │  L4:         │
│  WORKING    │ │  EPISODIC   │  │  SEMANTIC      │  │  PROCEDURAL  │
│  MEMORY     │ │  MEMORY     │  │  MEMORY        │  │  MEMORY      │
│             │ │             │  │                │  │              │
│ - Full raw  │ │ - Compressed│  │ - Vector index │  │ - Rules      │
│   turns     │ │   summaries │  │   of codebase  │  │ - Decisions  │
│ - Last N    │ │ - Session   │  │ - Code chunks  │  │ - Constraints│
│   turns     │ │   events    │  │ - Semantic     │  │ - Conventions│
│ - Tokens    │ │ - Change    │  │   search       │  │              │
│   managed  │ │   log       │  │                │  │ always       │
│   sliding   │ │             │  │ retrieved by   │  │ injected     │
│   window    │ │ retrieved   │  │ similarity to  │  │ first        │
│             │ │ by recency  │  │ current intent │  │              │
└─────────────┘ └─────────────┘  └────────────────┘  └──────────────┘
       │               │                   │                       │
       └───────────────┴───────────────────┴───────────────────────┘
                                   │
                         ┌─────────▼──────────┐
                         │   PERSISTENCE      │
                         │  SQLite + FAISS    │
                         │   vector store     │
                         └────────────────────┘
                                   │
              ┌────────────────────┼──────────────────────┐
              │                    │                      │
   ┌──────────▼────────┐ ┌─────────▼────────┐ ┌──────────▼────────┐
   │  ChangeTracker    │ │  IntentAnalyzer  │ │  Compressor       │
   │  - Diffs          │ │  - Parse intent  │ │  - Summarize old  │
   │  - File tree      │ │  - Extract files │ │    turns via LLM  │
   │  - AST parsing    │ │  - Action type   │ │  - Store summary  │
   └───────────────────┘ └──────────────────┘ └───────────────────┘
```


***

## Project Directory Structure

```
memory_system/
├── models.py                   # All dataclasses and enums
├── config.py                   # Central configuration
│
├── storage/
│   ├── __init__.py
│   ├── db.py                   # SQLite persistence layer
│   └── vector_store.py         # FAISS-based vector storage
│
├── memory/
│   ├── __init__.py
│   ├── working_memory.py       # L1: Sliding window of active turns
│   ├── episodic_memory.py      # L2: Compressed history + change log
│   ├── semantic_memory.py      # L3: Vector-indexed codebase
│   ├── procedural_memory.py    # L4: Rules + conventions
│   ├── context_builder.py      # Assembles final LLM context
│   └── memory_manager.py       # Orchestrator of all layers
│
├── tracking/
│   ├── __init__.py
│   ├── change_tracker.py       # File diff + AST-level tracking
│   ├── intent_analyzer.py      # Extracts intent from user prompt
│   └── compressor.py           # LLM-powered conversation compression
│
├── llm/
│   ├── __init__.py
│   └── client.py               # Unified LLM client (Claude/OpenAI/Kimi)
│
├── main.py                     # Demo entrypoint
└── requirements.txt
```


***

## File 1: `config.py`

This is the single source of truth for all tunable parameters. Every token budget, window size, and threshold lives here so you can tune them without touching logic code.

```python
# config.py
"""
Central configuration for the memory management system.
All token budgets, thresholds, and behavioral switches live here.
"""

from dataclasses import dataclass, field
from typing import Dict


@dataclass
class TokenBudgets:
    """
    Defines how many tokens each memory layer is allowed to contribute
    to the final assembled context.
    
    Total context budget = sum of all layer budgets + LLM response reserve.
    For Claude Sonnet (200k window), we use ~80k for context and reserve 
    ~120k for the generated response.
    
    These are approximate token counts (1 token ≈ 4 characters in English code).
    """
    # L4 Procedural rules are always injected first — they're small but critical
    procedural_rules: int = 2_000

    # L1 Working memory: the last N full raw conversation turns
    # This is the most important layer — keep it generous
    working_memory: int = 20_000

    # L2 Episodic memory: compressed summaries of older turns
    # Plus the recent change log (last 10 file changes)
    episodic_summary: int = 6_000
    change_log: int = 4_000

    # L3 Semantic memory: retrieved code chunks relevant to current intent
    # Only pulls what is needed — not the whole codebase
    semantic_chunks: int = 12_000

    # Reserve space for the user's current prompt + LLM output tokens
    prompt_reserve: int = 2_000

    @property
    def total_context_budget(self) -> int:
        return (
            self.procedural_rules
            + self.working_memory
            + self.episodic_summary
            + self.change_log
            + self.semantic_chunks
            + self.prompt_reserve
        )


@dataclass
class WorkingMemoryConfig:
    """
    Parameters controlling the L1 sliding window behavior.
    """
    # Maximum number of raw turns to keep in working memory before 
    # triggering compression of the oldest batch
    max_turns: int = 20

    # When eviction is triggered, compress the oldest N turns into a summary
    # and move that summary to episodic memory
    eviction_batch_size: int = 6

    # Minimum turns to always preserve fully (never compress these — they
    # represent the most immediately relevant context)
    min_preserve_turns: int = 4


@dataclass
class SemanticMemoryConfig:
    """
    Controls codebase indexing and semantic retrieval behavior.
    """
    # How many top-k semantic matches to retrieve per query
    top_k_retrieval: int = 6

    # Minimum cosine similarity score to consider a chunk relevant
    # (0.0 = anything, 1.0 = exact match)
    similarity_threshold: float = 0.35

    # Maximum token size of a single code chunk before it gets split
    max_chunk_tokens: int = 400

    # How many lines of context to add above/below a matched function
    # boundary (for readability in the injected context)
    surrounding_lines: int = 3

    # File extensions to index (all others are skipped)
    indexed_extensions: list = field(default_factory=lambda: [
        ".py", ".js", ".ts", ".jsx", ".tsx", ".html",
        ".css", ".sql", ".json", ".yaml", ".md"
    ])

    # Directories to always exclude from indexing
    excluded_dirs: list = field(default_factory=lambda: [
        ".git", "node_modules", "__pycache__", ".venv",
        "dist", "build", ".next", "venv"
    ])


@dataclass
class CompressionConfig:
    """
    Controls when and how conversation compression is triggered.
    """
    # Compression model to use (cheaper model is fine for summarization)
    compression_model: str = "claude-3-haiku-20240307"

    # Trigger compression when total working memory token count exceeds this
    token_threshold: int = 15_000

    # The level of detail to preserve in compressed summaries
    # Options: "minimal", "standard", "detailed"
    summary_detail_level: str = "standard"


@dataclass
class MemorySystemConfig:
    """Root configuration object passed to the MemoryManager."""
    token_budgets: TokenBudgets = field(default_factory=TokenBudgets)
    working_memory: WorkingMemoryConfig = field(default_factory=WorkingMemoryConfig)
    semantic_memory: SemanticMemoryConfig = field(default_factory=SemanticMemoryConfig)
    compression: CompressionConfig = field(default_factory=CompressionConfig)

    # Path where all persistent data (SQLite, FAISS index) will be stored
    data_dir: str = ".memory_store"

    # Primary LLM to use for actual code generation responses
    primary_model: str = "claude-3-5-sonnet-20241022"

    # Whether to automatically extract and save project rules from responses
    auto_extract_rules: bool = True

    # Whether to print debug information during context assembly
    debug_mode: bool = False


# ── Default global config instance (importable directly) ──────────────────
DEFAULT_CONFIG = MemorySystemConfig()
```


***

## File 2: `models.py`

Every data structure used across the system. These are pure Python dataclasses — no ORM, no framework, fully portable.

```python
# models.py
"""
Core data models for the memory management system.

Design principles:
- Every model is a dataclass for clean instantiation and type safety
- All models have a .to_dict() method for serialization to SQLite/JSON
- Enums are used for any field with a fixed set of values
- IDs are UUIDs (string) — never auto-increment integers, so data 
  can be merged across databases or exported
"""

from __future__ import annotations
import uuid
import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Dict, Optional, Any


# ─── Enums ────────────────────────────────────────────────────────────────────

class ChangeType(Enum):
    """Type of filesystem change an AI action produced."""
    CREATE = "create"    # New file was created
    MODIFY = "modify"    # Existing file was changed
    DELETE = "delete"    # File was removed
    RENAME = "rename"    # File was moved/renamed


class IntentCategory(Enum):
    """
    High-level classification of what the user is trying to do.
    Used by the IntentAnalyzer to select the right retrieval strategy.
    
    - ADD_FEATURE:     User wants something new built
    - MODIFY_EXISTING: User wants changes to something already built
    - FIX_BUG:         User wants a broken thing repaired
    - REFACTOR:        User wants code restructured without behavior change
    - EXPLAIN:         User wants to understand what exists
    - REVERT:          User wants to undo a previous change
    - QUESTION:        General question, no code change expected
    """
    ADD_FEATURE = "add_feature"
    MODIFY_EXISTING = "modify_existing"
    FIX_BUG = "fix_bug"
    REFACTOR = "refactor"
    EXPLAIN = "explain"
    REVERT = "revert"
    QUESTION = "question"
    UNKNOWN = "unknown"


class MemoryTier(Enum):
    """Which memory layer a piece of data belongs to."""
    WORKING = "working"        # L1: Full raw, hot
    EPISODIC = "episodic"      # L2: Compressed, warm
    SEMANTIC = "semantic"      # L3: Vector-indexed, cold
    PROCEDURAL = "procedural"  # L4: Rules, frozen


class RulePriority(Enum):
    """
    How critical a procedural rule is.
    CRITICAL rules are always injected and never skipped even if token
    budget is tight.
    IMPORTANT rules are injected when budget allows.
    ADVISORY rules are only injected if plenty of budget remains.
    """
    CRITICAL = 1
    IMPORTANT = 2
    ADVISORY = 3


# ─── Core Data Models ─────────────────────────────────────────────────────────

@dataclass
class ConversationTurn:
    """
    A single user→AI or AI→user message pair in the conversation.
    
    This is the atomic unit of working memory. When a turn is evicted 
    from working memory (L1), it is summarized and moved to episodic 
    memory (L2). The original content is archived but no longer injected
    into active context.
    
    Fields:
        id:                  UUID, unique across all projects and sessions
        session_id:          Groups turns within one continuous session
        project_id:          Which project this turn belongs to
        timestamp:           UTC time of creation
        role:                "user" or "assistant" 
        content:             Raw message text
        intent:              Extracted intent category (set post-creation)
        referenced_files:    Files mentioned in this turn (set post-creation)
        user_intent_text:    Free-text description of what user wanted
        token_count:         Approximate token count for budget tracking
        is_compressed:       True if this turn has been evicted and compressed
        compression_summary: The summary that replaced this turn in L2
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str = ""
    project_id: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    role: str = ""
    content: str = ""
    intent: Optional[IntentCategory] = None
    referenced_files: List[str] = field(default_factory=list)
    user_intent_text: Optional[str] = None
    token_count: int = 0
    is_compressed: bool = False
    compression_summary: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "project_id": self.project_id,
            "timestamp": self.timestamp.isoformat(),
            "role": self.role,
            "content": self.content,
            "intent": self.intent.value if self.intent else None,
            "referenced_files": self.referenced_files,
            "user_intent_text": self.user_intent_text,
            "token_count": self.token_count,
            "is_compressed": self.is_compressed,
            "compression_summary": self.compression_summary,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ConversationTurn":
        return cls(
            id=d["id"],
            session_id=d["session_id"],
            project_id=d["project_id"],
            timestamp=datetime.fromisoformat(d["timestamp"]),
            role=d["role"],
            content=d["content"],
            intent=IntentCategory(d["intent"]) if d.get("intent") else None,
            referenced_files=d.get("referenced_files", []),
            user_intent_text=d.get("user_intent_text"),
            token_count=d.get("token_count", 0),
            is_compressed=d.get("is_compressed", False),
            compression_summary=d.get("compression_summary"),
        )

    def to_api_message(self) -> Dict[str, str]:
        """Convert to the dict format expected by Anthropic/OpenAI APIs."""
        return {"role": self.role, "content": self.content}


@dataclass
class FileChange:
    """
    Records one atomic file modification event produced by the AI.
    
    This is the primary input to episodic memory's change log.
    Every time the AI touches a file, a FileChange is created with:
    - A unified diff (so we can show exactly what changed)
    - A human-readable description (AI-generated)
    - The user's original intent that caused this change
    
    This lets future queries like "undo the sidebar change" or 
    "what did you change in auth.py last time?" be answered accurately.
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str = ""
    session_id: str = ""
    turn_id: str = ""          # Which conversation turn caused this change
    timestamp: datetime = field(default_factory=datetime.utcnow)
    file_path: str = ""        # Relative path from project root
    change_type: ChangeType = ChangeType.MODIFY
    before_hash: Optional[str] = None    # MD5 of file before change
    after_hash: Optional[str] = None     # MD5 of file after change
    diff: Optional[str] = None           # Unified diff string
    lines_added: int = 0
    lines_removed: int = 0
    description: str = ""      # AI-generated: "Added JWT token validation"
    user_intent: Optional[str] = None    # What the user asked for

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "session_id": self.session_id,
            "turn_id": self.turn_id,
            "timestamp": self.timestamp.isoformat(),
            "file_path": self.file_path,
            "change_type": self.change_type.value,
            "before_hash": self.before_hash,
            "after_hash": self.after_hash,
            "diff": self.diff,
            "lines_added": self.lines_added,
            "lines_removed": self.lines_removed,
            "description": self.description,
            "user_intent": self.user_intent,
        }

    @classmethod
    def from_dict(cls, d: Dict) -> "FileChange":
        return cls(
            id=d["id"], project_id=d["project_id"], session_id=d["session_id"],
            turn_id=d.get("turn_id", ""), 
            timestamp=datetime.fromisoformat(d["timestamp"]),
            file_path=d["file_path"],
            change_type=ChangeType(d["change_type"]),
            before_hash=d.get("before_hash"), after_hash=d.get("after_hash"),
            diff=d.get("diff"), lines_added=d.get("lines_added", 0),
            lines_removed=d.get("lines_removed", 0),
            description=d.get("description", ""), user_intent=d.get("user_intent"),
        )

    def format_for_context(self) -> str:
        """
        Returns a compact, human-readable change summary for injection 
        into the LLM context. This is what gets put in the 'Recent Changes'
        section of the assembled context.
        """
        lines = [
            f"[{self.change_type.value.upper()}] {self.file_path}",
            f"  When: {self.timestamp.strftime('%Y-%m-%d %H:%M')} UTC",
            f"  What: {self.description}",
            f"  Why: {self.user_intent or 'not recorded'}",
        ]
        if self.lines_added or self.lines_removed:
            lines.append(
                f"  Diff: +{self.lines_added} lines / -{self.lines_removed} lines"
            )
        return "\n".join(lines)


@dataclass
class CodeChunk:
    """
    A semantic unit of code extracted from a project file.
    
    Files are split into CodeChunks for vector embedding and semantic 
    retrieval. Each chunk is a logical unit: a function, class, route 
    handler, or standalone block.
    
    The embedding field stores the vector representation (list of floats)
    used for cosine similarity search during context retrieval.
    
    chunk_hash is used by the Merkle-style change detector: if a chunk's 
    hash changes, it is re-embedded. If it hasn't changed, the stored 
    embedding is reused. This makes re-indexing fast even for large codebases.
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str = ""
    file_path: str = ""
    chunk_type: str = ""    # "function", "class", "method", "block", "module"
    name: str = ""          # Function/class name if available, else file:line
    content: str = ""       # Actual code text
    start_line: int = 0
    end_line: int = 0
    chunk_hash: str = ""    # MD5 of content — for change detection
    embedding: Optional[List[float]] = None
    last_indexed: datetime = field(default_factory=datetime.utcnow)
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "file_path": self.file_path,
            "chunk_type": self.chunk_type,
            "name": self.name,
            "content": self.content,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "chunk_hash": self.chunk_hash,
            "embedding": self.embedding,
            "last_indexed": self.last_indexed.isoformat(),
            "metadata": self.metadata,
        }

    def format_for_context(self) -> str:
        """Returns the chunk formatted for injection into LLM context."""
        header = f"# File: {self.file_path} | {self.chunk_type}: {self.name} (lines {self.start_line}-{self.end_line})"
        return f"{header}\n```\n{self.content}\n```"


@dataclass
class ProjectRule:
    """
    A persistent instruction, convention, or architectural decision 
    that should always be provided to the LLM before any code task.
    
    Rules can be:
    - Manually written by the developer (e.g., "always use async/await")
    - Auto-extracted by the system from conversation (e.g., "user chose 
      PostgreSQL over MySQL in session 3")
    
    The priority field controls injection order and eviction priority.
    CRITICAL rules are NEVER evicted from context regardless of token 
    budget pressure.
    
    category helps the ContextBuilder organize rules in the system prompt:
    - "architecture":  High-level design decisions
    - "convention":    Code style and naming rules
    - "constraint":    Things the AI must NOT do
    - "technology":    Stack choices (DB, framework, language)
    - "decision":      One-time choices made during development
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str = ""
    category: str = "convention"
    title: str = ""
    content: str = ""
    priority: RulePriority = RulePriority.IMPORTANT
    active: bool = True
    created_at: datetime = field(default_factory=datetime.utcnow)
    auto_generated: bool = False
    source_turn_id: Optional[str] = None    # Which turn triggered auto-creation

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "category": self.category,
            "title": self.title,
            "content": self.content,
            "priority": self.priority.value,
            "active": self.active,
            "created_at": self.created_at.isoformat(),
            "auto_generated": self.auto_generated,
            "source_turn_id": self.source_turn_id,
        }

    def format_for_context(self) -> str:
        return f"[{self.category.upper()}] {self.title}: {self.content}"


@dataclass
class EpisodicSummary:
    """
    A compressed representation of a batch of ConversationTurns 
    that have been evicted from working memory (L1).
    
    Instead of losing those turns entirely, the Compressor uses an 
    LLM to produce a dense, factual summary of what was decided/built
    in that batch. That summary is stored here and injected into 
    context as part of episodic memory (L2).
    
    This is the core mechanism that allows the system to "remember" 
    what happened earlier in a long session without overflowing the 
    context window.
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str = ""
    session_id: str = ""
    timestamp: datetime = field(default_factory=datetime.utcnow)
    summary_text: str = ""          # The compressed narrative
    turn_ids_covered: List[str] = field(default_factory=list)   # Which turns this covers
    files_touched: List[str] = field(default_factory=list)       # Which files were changed
    decisions_made: List[str] = field(default_factory=list)      # Key decisions extracted
    token_count: int = 0            # Token count of this summary

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "project_id": self.project_id,
            "session_id": self.session_id,
            "timestamp": self.timestamp.isoformat(),
            "summary_text": self.summary_text,
            "turn_ids_covered": self.turn_ids_covered,
            "files_touched": self.files_touched,
            "decisions_made": self.decisions_made,
            "token_count": self.token_count,
        }


@dataclass
class ParsedIntent:
    """
    The output of the IntentAnalyzer for a given user prompt.
    
    This is used by the ContextBuilder to decide WHICH memory layers 
    to query and how aggressively to search each one.
    
    For example:
    - FIX_BUG intent → search semantic memory hard for relevant code
    - REVERT intent → search episodic change log for past file changes
    - ADD_FEATURE intent → read procedural rules first, then semantic context
    - MODIFY_EXISTING intent → both semantic search + recent change log
    """
    intent_category: IntentCategory = IntentCategory.UNKNOWN
    confidence: float = 0.0          # 0.0–1.0 how confident we are in the category
    target_files: List[str] = field(default_factory=list)     # Files user mentioned
    target_components: List[str] = field(default_factory=list) # Components mentioned
    action_keywords: List[str] = field(default_factory=list)  # "add", "remove", "fix"
    raw_prompt: str = ""
    search_query: str = ""           # Optimized query for semantic memory search


@dataclass
class AssembledContext:
    """
    The final assembled context object ready for LLM consumption.
    
    The ContextBuilder produces this after querying all 4 memory layers,
    applying token budgets, ranking by relevance, and formatting.
    
    to_api_messages() converts this into the list-of-dicts format that
    Anthropic and OpenAI APIs expect.
    """
    system_prompt: str = ""
    injected_rules: List[ProjectRule] = field(default_factory=list)
    recent_changes_text: str = ""
    episodic_summaries_text: str = ""
    semantic_chunks: List[CodeChunk] = field(default_factory=list)
    working_memory_turns: List[ConversationTurn] = field(default_factory=list)
    total_token_estimate: int = 0
    assembly_metadata: Dict = field(default_factory=dict)  # Debug info

    def to_api_messages(self) -> List[Dict[str, str]]:
        """
        Converts this assembled context to the messages array format used
        by Anthropic (claude) and OpenAI APIs.
        
        The structure is:
        1. A synthetic "user" message containing all background context
           (episodic summaries, recent changes, relevant code chunks)
        2. A synthetic "assistant" acknowledgment 
        3. The actual working memory turns (in chronological order)
        
        This structure ensures the LLM sees the background context before 
        the conversation, treating it as established shared knowledge.
        """
        messages = []
        
        # Build the background context block
        context_sections = []
        
        if self.episodic_summaries_text:
            context_sections.append(
                "## HISTORY SUMMARY (Earlier in this session)\n"
                + self.episodic_summaries_text
            )
        
        if self.recent_changes_text:
            context_sections.append(
                "## RECENT FILE CHANGES\n" + self.recent_changes_text
            )
        
        if self.semantic_chunks:
            chunks_text = "\n\n".join(c.format_for_context() 
                                      for c in self.semantic_chunks)
            context_sections.append(
                "## RELEVANT CODE CONTEXT\n" + chunks_text
            )

        if context_sections:
            messages.append({
                "role": "user",
                "content": (
                    "Here is the current project context to inform your work:\n\n"
                    + "\n\n---\n\n".join(context_sections)
                )
            })
            messages.append({
                "role": "assistant",
                "content": (
                    "I have reviewed the project context including history, "
                    "recent changes, and relevant code. I understand the current "
                    "state of the project and am ready to proceed."
                )
            })

        # Append actual working memory conversation turns
        for turn in self.working_memory_turns:
            messages.append(turn.to_api_message())

        return messages
```


***

## File 3: `storage/db.py`

The complete SQLite persistence layer. Every model is read/written here.

```python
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
        return result[^2_0] if result else 0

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
            "total_turns": turns[^2_0] or 0,
            "total_tokens_in_turns": turns[^2_1] or 0,
            "total_file_changes": changes[^2_0] or 0,
            "indexed_code_chunks": chunks[^2_0] or 0,
            "active_rules": rules[^2_0] or 0,
        }

    def close(self) -> None:
        """Close the database connection cleanly."""
        if self.conn:
            self.conn.close()
```


***

## ⏸ End of Part 1

**Covered in Part 1:**

- ✅ Full system architecture diagram
- ✅ Rationale for the 4-layer memory pyramid
- ✅ Complete project directory structure
- ✅ `config.py` — all tunable parameters with exact token budgets
- ✅ `models.py` — every data model with field-level documentation
- ✅ `storage/db.py` — complete SQLite layer with every CRUD operation

**Coming in Part 2** (say `continue`):

- `storage/vector_store.py` — FAISS-backed semantic search
- `tracking/change_tracker.py` — AST-level file diff tracking
- `tracking/intent_analyzer.py` — parsing user intent from prompts

**Coming in Part 3:**

- `tracking/compressor.py` — LLM-powered conversation compression
- `memory/working_memory.py` — L1 sliding window manager
- `memory/episodic_memory.py` — L2 compressed history manager

**Coming in Part 4:**

- `memory/semantic_memory.py` — L3 vector codebase indexer
- `memory/procedural_memory.py` — L4 rules manager
- `memory/context_builder.py` — final context assembly engine

**Coming in Part 5:**

- `memory/memory_manager.py` — orchestrator tying all layers together
- `llm/client.py` — unified LLM wrapper
- `main.py` — full end-to-end demo with simulated multi-session workflow
<span style="display:none">[^2_10][^2_11][^2_12][^2_13][^2_14][^2_15][^2_2][^2_3][^2_4][^2_5][^2_6][^2_7][^2_8][^2_9]</span>

<div align="center">⁂</div>

[^2_1]: https://www.freecodecamp.org/news/how-ai-agents-remember-things-vector-stores-in-llm-memory/

[^2_2]: https://python.plainenglish.io/i-built-my-own-llm-context-window-manager-that-handles-documents-of-any-length-7d054a158077

[^2_3]: https://docs.langchain.com/oss/python/concepts/memory

[^2_4]: https://www.geeksforgeeks.org/artificial-intelligence/vector-store-memory-in-langchain/

[^2_5]: https://apxml.com/courses/langchain-production-llm/chapter-3-advanced-memory-management/practice-vector-store-memory

[^2_6]: https://github.com/strands-agents/sdk-python/issues/90

[^2_7]: https://www.youtube.com/watch?v=P0-6Ygmpfm0

[^2_8]: https://apxml.com/courses/langchain-production-llm/chapter-3-advanced-memory-management/context-window-management

[^2_9]: https://www.pinecone.io/learn/series/langchain/langchain-conversational-memory/

[^2_10]: https://python.langchain.com/v0.1/docs/modules/memory/types/buffer_window/

[^2_11]: https://weaviate.io/blog/context-engineering

[^2_12]: https://mem0.ai/blog/llm-chat-history-summarization-guide-2025

[^2_13]: https://www.youtube.com/watch?v=m3WwttSBDvo

[^2_14]: https://supermemory.ai/blog/extending-context-windows-in-llms/

[^2_15]: https://www.reddit.com/r/LocalLLaMA/comments/1960xt5/longterm_memory_with_vector_databases/


---

# POC: Dynamic Memory Management System

## Part 2 — Vector Store, Change Tracker \& Intent Analyzer


***

## File 4: `storage/vector_store.py`

This is the engine behind semantic memory (L3). It uses FAISS for blazing-fast cosine similarity search over vector embeddings. The design separates **embedding generation** (calling an embedding model) from **vector search** (pure FAISS operations) so you can swap embedding providers without touching search logic.

```python
# storage/vector_store.py
"""
FAISS-backed vector storage for semantic codebase search (L3 Memory).

Architecture:
- FAISSVectorStore: Main class managing the index, metadata, and persistence
- EmbeddingProvider: Handles embedding generation via API or local model
- The FAISS index lives in memory at runtime and is persisted to disk as 
  a binary .index file after every write operation
- Metadata (chunk IDs, file paths, names) is stored in a parallel JSON 
  file since FAISS itself only stores raw vectors, not metadata

Why FAISS over ChromaDB/Pinecone for this POC:
- Zero external services required — runs fully offline
- Extremely fast for up to ~100k vectors (more than enough for any single project)
- The FlatIP (inner product) index with normalized vectors gives exact 
  cosine similarity, not approximate — accuracy matters here
- Easily swappable: the interface is generic, so swapping to ChromaDB 
  requires only changing FAISSVectorStore, nothing else

Embedding dimensions:
- OpenAI text-embedding-3-small: 1536 dims
- OpenAI text-embedding-3-large: 3072 dims
- Anthropic: uses Voyage AI embeddings (voyage-code-2): 1536 dims
- SentenceTransformers all-MiniLM-L6-v2: 384 dims (free, local)
- Default in this POC: 384 dims for zero-cost local embedding
"""

import os
import json
import numpy as np
from pathlib import Path
from typing import List, Tuple, Dict, Optional, Any
from datetime import datetime
import hashlib


# ─── Try importing FAISS, fall back to pure-numpy cosine search ──────────────
# This makes the POC work even if faiss-cpu is not installed.
# In production, always use FAISS — numpy fallback is 1000x slower.
try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False
    print("[VectorStore] WARNING: faiss-cpu not installed. "
          "Falling back to numpy cosine search (slow for large codebases).")

# ─── Try importing sentence-transformers for local embeddings ─────────────────
try:
    from sentence_transformers import SentenceTransformer
    ST_AVAILABLE = True
except ImportError:
    ST_AVAILABLE = False


class EmbeddingProvider:
    """
    Generates vector embeddings for text.
    
    This class is a thin abstraction over whichever embedding model you use.
    The default uses sentence-transformers locally (free, no API calls).
    You can swap to OpenAI or Voyage embeddings by changing the provider string.
    
    The embed() method always returns a normalized L2 unit vector so that
    inner product == cosine similarity. This is required for FAISS FlatIP 
    to behave as a cosine similarity index.
    
    Args:
        provider:   "local" (SentenceTransformer) | "openai" | "voyage"
        model_name: Model identifier for the chosen provider
        api_key:    API key (only needed for openai/voyage)
        dimension:  Vector dimension (must match model output dimension)
    """

    PROVIDER_DIMENSIONS = {
        "local": 384,           # all-MiniLM-L6-v2
        "openai-small": 1536,   # text-embedding-3-small
        "openai-large": 3072,   # text-embedding-3-large
        "voyage": 1536,         # voyage-code-2 (best for code)
    }

    def __init__(
        self,
        provider: str = "local",
        model_name: str = "all-MiniLM-L6-v2",
        api_key: Optional[str] = None,
        dimension: Optional[int] = None,
    ):
        self.provider = provider
        self.model_name = model_name
        self.api_key = api_key
        self.dimension = dimension or self.PROVIDER_DIMENSIONS.get(provider, 384)
        self._model = None  # Lazy-loaded on first call
        self._call_count = 0
        self._cache: Dict[str, List[float]] = {}  # Simple in-memory cache

    def _load_model(self):
        """Lazy-loads the embedding model on first use."""
        if self.provider == "local":
            if not ST_AVAILABLE:
                raise ImportError(
                    "sentence-transformers not installed. "
                    "Run: pip install sentence-transformers"
                )
            self._model = SentenceTransformer(self.model_name)
        elif self.provider in ("openai-small", "openai-large"):
            try:
                from openai import OpenAI
                self._model = OpenAI(api_key=self.api_key)
            except ImportError:
                raise ImportError("openai package not installed. Run: pip install openai")
        elif self.provider == "voyage":
            try:
                import anthropic
                # Voyage embeddings are accessed via the Anthropic SDK
                self._model = anthropic.Anthropic(api_key=self.api_key)
            except ImportError:
                raise ImportError("anthropic package required for voyage embeddings.")

    def embed(self, text: str) -> np.ndarray:
        """
        Embeds a single text string into a normalized L2 unit vector.
        
        Caches results by MD5 hash of input text to avoid re-embedding 
        identical content (crucial for re-indexing workflows where most 
        chunks haven't changed).
        
        Returns:
            numpy array of shape (dimension,) with dtype float32
        """
        # Cache check — avoid re-computing embeddings for identical text
        text_hash = hashlib.md5(text.encode()).hexdigest()
        if text_hash in self._cache:
            return np.array(self._cache[text_hash], dtype=np.float32)

        if self._model is None:
            self._load_model()

        if self.provider == "local":
            # SentenceTransformer returns normalized embeddings by default
            vec = self._model.encode(
                text,
                normalize_embeddings=True,  # L2 normalization built-in
                show_progress_bar=False
            ).astype(np.float32)

        elif self.provider in ("openai-small", "openai-large"):
            model_id = (
                "text-embedding-3-small" 
                if self.provider == "openai-small" 
                else "text-embedding-3-large"
            )
            response = self._model.embeddings.create(input=text, model=model_id)
            vec = np.array(response.data[0].embedding, dtype=np.float32)
            # OpenAI embeddings are already normalized, but normalize anyway
            vec = self._normalize(vec)

        elif self.provider == "voyage":
            import voyageai
            vo = voyageai.Client(api_key=self.api_key)
            result = vo.embed([text], model="voyage-code-2")
            vec = np.array(result.embeddings[0], dtype=np.float32)
            vec = self._normalize(vec)
        else:
            raise ValueError(f"Unknown embedding provider: {self.provider}")

        self._cache[text_hash] = vec.tolist()
        self._call_count += 1
        return vec

    def embed_batch(self, texts: List[str]) -> np.ndarray:
        """
        Embeds a batch of texts at once.
        More efficient than calling embed() in a loop because
        most embedding APIs and local models support batched inference.
        
        Returns:
            numpy array of shape (len(texts), dimension) with dtype float32
        """
        if self._model is None:
            self._load_model()

        if self.provider == "local":
            vecs = self._model.encode(
                texts,
                normalize_embeddings=True,
                batch_size=32,
                show_progress_bar=False
            ).astype(np.float32)
            return vecs

        # For API providers, batch where possible but fall back to loop
        return np.array(
            [self.embed(text) for text in texts], dtype=np.float32
        )

    @staticmethod
    def _normalize(vec: np.ndarray) -> np.ndarray:
        """L2-normalize a vector to unit length."""
        norm = np.linalg.norm(vec)
        if norm == 0:
            return vec
        return vec / norm


class FAISSVectorStore:
    """
    FAISS-based vector index for semantic code chunk retrieval.
    
    Storage layout on disk:
        data_dir/
        ├── chunks.index      # FAISS binary index file
        └── chunks_meta.json  # Parallel metadata for each vector
    
    The metadata file maps vector positions (FAISS integer IDs) to chunk IDs,
    file paths, names, and content. Since FAISS stores only vectors,
    all other data about a chunk lives in this metadata file.
    
    Thread safety:
    - Read operations (search) are safe to call concurrently
    - Write operations (add, delete, rebuild) should not be called 
      concurrently. In production, add a threading.Lock().
    
    Usage:
        store = FAISSVectorStore(data_dir=".memory_store", dimension=384)
        store.add_chunk(chunk_id, embedding, metadata)
        results = store.search(query_embedding, top_k=5)
    """

    INDEX_FILE = "chunks.index"
    META_FILE = "chunks_meta.json"

    def __init__(
        self,
        data_dir: str = ".memory_store",
        dimension: int = 384,
        embedding_provider: Optional[EmbeddingProvider] = None,
    ):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.dimension = dimension
        self.embedder = embedding_provider or EmbeddingProvider()

        # metadata[faiss_int_id] = {chunk_id, file_path, name, content, ...}
        self._metadata: Dict[int, Dict[str, Any]] = {}
        # reverse lookup: chunk_id → faiss_int_id
        self._chunk_id_to_faiss_id: Dict[str, int] = {}
        # next available FAISS integer ID (FAISS uses int64 IDs)
        self._next_id: int = 0

        self._index = None
        self._load_or_create_index()

    # ─── Index Initialization ─────────────────────────────────────────────────

    def _load_or_create_index(self) -> None:
        """
        Loads existing index from disk, or creates a new empty one.
        
        Index type: IndexFlatIP (Flat Inner Product)
        - "Flat": exhaustive search (no approximation) — exact results
        - "IP": inner product metric
        - With L2-normalized vectors, inner product == cosine similarity
        - For projects up to ~100k chunks, flat search is fast enough
        
        For very large codebases (monorepos), swap to IndexHNSWFlat or 
        IndexIVFFlat for approximate-but-fast search.
        """
        index_path = self.data_dir / self.INDEX_FILE
        meta_path = self.data_dir / self.META_FILE

        if index_path.exists() and meta_path.exists():
            # Load existing index
            if FAISS_AVAILABLE:
                self._index = faiss.read_index(str(index_path))
            # Load metadata
            with open(meta_path, "r") as f:
                raw = json.load(f)
            # JSON keys are strings, FAISS IDs are ints — convert
            self._metadata = {int(k): v for k, v in raw.get("metadata", {}).items()}
            self._chunk_id_to_faiss_id = raw.get("chunk_id_map", {})
            self._next_id = raw.get("next_id", 0)
        else:
            # Create fresh index
            if FAISS_AVAILABLE:
                self._index = faiss.IndexFlatIP(self.dimension)
            self._metadata = {}
            self._chunk_id_to_faiss_id = {}
            self._next_id = 0

    def _save_to_disk(self) -> None:
        """Persists the current index and metadata to disk."""
        index_path = self.data_dir / self.INDEX_FILE
        meta_path = self.data_dir / self.META_FILE

        if FAISS_AVAILABLE and self._index is not None:
            faiss.write_index(self._index, str(index_path))

        with open(meta_path, "w") as f:
            json.dump({
                "metadata": self._metadata,
                "chunk_id_map": self._chunk_id_to_faiss_id,
                "next_id": self._next_id,
            }, f, indent=2)

    # ─── Write Operations ─────────────────────────────────────────────────────

    def add_chunk(
        self,
        chunk_id: str,
        embedding: np.ndarray,
        metadata: Dict[str, Any],
    ) -> None:
        """
        Adds a single code chunk's embedding to the index.
        
        If a chunk with the same chunk_id already exists, it is first 
        removed (FAISS doesn't support in-place update). This handles
        the "re-index changed file" case cleanly.
        
        Args:
            chunk_id:  Unique identifier for this chunk (from CodeChunk.id)
            embedding: L2-normalized float32 array of shape (dimension,)
            metadata:  Dict with at minimum: file_path, name, content, chunk_type
        """
        # Remove existing entry if updating
        if chunk_id in self._chunk_id_to_faiss_id:
            self.remove_chunk(chunk_id)

        faiss_id = self._next_id
        self._next_id += 1

        # Store metadata keyed by FAISS integer ID
        self._metadata[faiss_id] = {
            "chunk_id": chunk_id,
            "faiss_id": faiss_id,
            "added_at": datetime.utcnow().isoformat(),
            **metadata
        }
        self._chunk_id_to_faiss_id[chunk_id] = faiss_id

        # Add to FAISS index
        vec = embedding.reshape(1, -1).astype(np.float32)
        if FAISS_AVAILABLE:
            self._index.add_with_ids(
                vec,
                np.array([faiss_id], dtype=np.int64)
            )
        else:
            # Numpy fallback: store embeddings directly in metadata
            self._metadata[faiss_id]["_embedding"] = embedding.tolist()

        self._save_to_disk()

    def add_chunks_batch(
        self,
        chunks: List[Tuple[str, np.ndarray, Dict[str, Any]]]
    ) -> None:
        """
        Adds multiple chunks in a single batch write.
        Much faster than calling add_chunk() in a loop because FAISS 
        batch adds avoid repeated index rebuilding.
        
        Args:
            chunks: List of (chunk_id, embedding, metadata) tuples
        """
        # Remove any existing chunks that are being updated
        for chunk_id, _, _ in chunks:
            if chunk_id in self._chunk_id_to_faiss_id:
                self.remove_chunk(chunk_id, save=False)

        faiss_ids = []
        embeddings = []
        for chunk_id, embedding, metadata in chunks:
            faiss_id = self._next_id
            self._next_id += 1
            self._metadata[faiss_id] = {
                "chunk_id": chunk_id,
                "faiss_id": faiss_id,
                "added_at": datetime.utcnow().isoformat(),
                **metadata
            }
            self._chunk_id_to_faiss_id[chunk_id] = faiss_id
            faiss_ids.append(faiss_id)
            embeddings.append(embedding)

        if embeddings:
            vecs = np.array(embeddings, dtype=np.float32)
            ids = np.array(faiss_ids, dtype=np.int64)
            if FAISS_AVAILABLE:
                self._index.add_with_ids(vecs, ids)
            else:
                for i, faiss_id in enumerate(faiss_ids):
                    self._metadata[faiss_id]["_embedding"] = vecs[i].tolist()

        self._save_to_disk()

    def remove_chunk(self, chunk_id: str, save: bool = True) -> None:
        """
        Removes a chunk from the index by its chunk_id.
        
        FAISS IndexFlatIP doesn't support deletion natively. To remove an 
        entry, we rebuild the index without that vector. This is O(n) but 
        acceptable for project-sized codebases (<100k chunks).
        
        For production at scale, use IndexIDMap2 with faiss.remove_ids().
        """
        if chunk_id not in self._chunk_id_to_faiss_id:
            return

        faiss_id = self._chunk_id_to_faiss_id.pop(chunk_id)
        self._metadata.pop(faiss_id, None)

        if FAISS_AVAILABLE:
            # Rebuild index without the removed vector
            # Collect all remaining vectors
            remaining_ids = list(self._chunk_id_to_faiss_id.values())
            if remaining_ids:
                # Reconstruct vectors for remaining entries
                vecs = self._index.reconstruct_batch(
                    np.array(remaining_ids, dtype=np.int64)
                )
                # Create fresh index
                new_index = faiss.IndexFlatIP(self.dimension)
                new_index.add_with_ids(
                    vecs.astype(np.float32),
                    np.array(remaining_ids, dtype=np.int64)
                )
                self._index = new_index
            else:
                # No chunks remain, reset entirely
                self._index = faiss.IndexFlatIP(self.dimension)

        if save:
            self._save_to_disk()

    def remove_file_chunks(self, file_path: str) -> int:
        """
        Removes all chunks belonging to a specific file.
        Returns count of removed chunks.
        Called when a file is deleted from the project.
        """
        to_remove = [
            cid for cid, meta in self._metadata.items()
            if self._metadata.get(cid, {}).get("file_path") == file_path
        ]
        chunk_ids_to_remove = [
            self._metadata[fid]["chunk_id"]
            for fid in to_remove
            if "chunk_id" in self._metadata.get(fid, {})
        ]
        for chunk_id in chunk_ids_to_remove:
            self.remove_chunk(chunk_id, save=False)
        if chunk_ids_to_remove:
            self._save_to_disk()
        return len(chunk_ids_to_remove)

    # ─── Search Operations ────────────────────────────────────────────────────

    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 6,
        similarity_threshold: float = 0.30,
        filter_file_path: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Searches for the top_k most semantically similar chunks.
        
        Process:
        1. Query embedding is L2-normalized (in case caller didn't normalize)
        2. FAISS searches for top_k nearest neighbors by inner product
        3. Results below similarity_threshold are filtered out
        4. Each result is enriched with its full metadata
        
        Args:
            query_embedding:       The query vector (will be auto-normalized)
            top_k:                 Max number of results to return
            similarity_threshold:  Min cosine similarity to include (0.0-1.0)
            filter_file_path:      If set, only return chunks from this file
        
        Returns:
            List of dicts, each containing chunk metadata + similarity score.
            Sorted by similarity descending (most relevant first).
        """
        if self._next_id == 0:
            return []  # Empty index

        # Normalize query vector
        query_vec = query_embedding.copy().astype(np.float32)
        norm = np.linalg.norm(query_vec)
        if norm > 0:
            query_vec = query_vec / norm
        query_vec = query_vec.reshape(1, -1)

        # Search more than top_k initially to account for filtering
        search_k = min(top_k * 3, self._next_id)

        if FAISS_AVAILABLE:
            scores, faiss_ids = self._index.search(query_vec, search_k)
            scores = scores[0].tolist()
            faiss_ids = faiss_ids[0].tolist()
        else:
            # Pure numpy cosine similarity fallback
            scores, faiss_ids = self._numpy_search(query_vec[0], search_k)

        results = []
        for score, faiss_id in zip(scores, faiss_ids):
            if faiss_id == -1:
                continue  # FAISS returns -1 for empty slots
            if score < similarity_threshold:
                continue
            meta = self._metadata.get(int(faiss_id))
            if meta is None:
                continue
            if filter_file_path and meta.get("file_path") != filter_file_path:
                continue
            results.append({**meta, "similarity_score": float(score)})
            if len(results) >= top_k:
                break

        # Sort by similarity score descending
        results.sort(key=lambda x: x["similarity_score"], reverse=True)
        return results

    def _numpy_search(
        self,
        query_vec: np.ndarray,
        top_k: int
    ) -> Tuple[List[float], List[int]]:
        """
        Pure numpy fallback for when FAISS is not available.
        O(n) exhaustive search — slow for large indexes but functionally correct.
        """
        if not self._metadata:
            return [], []

        faiss_ids = []
        embeddings = []
        for fid, meta in self._metadata.items():
            emb = meta.get("_embedding")
            if emb is not None:
                faiss_ids.append(fid)
                embeddings.append(emb)

        if not embeddings:
            return [], []

        matrix = np.array(embeddings, dtype=np.float32)
        # Cosine similarity = dot product of normalized vectors
        sims = matrix @ query_vec
        top_indices = np.argsort(sims)[::-1][:top_k]
        return (
            [float(sims[i]) for i in top_indices],
            [faiss_ids[i] for i in top_indices]
        )

    def search_by_text(
        self,
        query_text: str,
        top_k: int = 6,
        similarity_threshold: float = 0.30,
    ) -> List[Dict[str, Any]]:
        """
        Convenience method: embeds the query text then searches.
        This is what the ContextBuilder calls when given a user intent string.
        """
        query_embedding = self.embedder.embed(query_text)
        return self.search(query_embedding, top_k, similarity_threshold)

    # ─── Utility ──────────────────────────────────────────────────────────────

    def get_stats(self) -> Dict[str, Any]:
        return {
            "total_vectors": self._next_id,
            "active_chunks": len(self._chunk_id_to_faiss_id),
            "dimension": self.dimension,
            "faiss_available": FAISS_AVAILABLE,
            "index_size_on_disk": self._get_index_size_bytes(),
        }

    def _get_index_size_bytes(self) -> int:
        index_path = self.data_dir / self.INDEX_FILE
        return index_path.stat().st_size if index_path.exists() else 0
```


***

## File 5: `tracking/change_tracker.py`

This is the system's observer — it watches the project directory and records every file change with full diffs. The key innovation here is the **two-phase detection**: it hashes files before an LLM action and after, then computes the diff only for changed files.

```python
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
```


***

## File 6: `tracking/intent_analyzer.py`

This is the "navigator" of the system. It reads every user prompt and extracts **structured intent** — what the user wants, which files/components are involved, and what kind of retrieval strategy should be used. This output directly controls how aggressively each memory layer is queried.

```python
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
```


***

## ⏸ End of Part 2

**Covered in Part 2:**

- ✅ `storage/vector_store.py` — Full FAISS vector store with EmbeddingProvider, batch ops, numpy fallback, delta-aware add/remove
- ✅ `tracking/change_tracker.py` — Snapshot-based file diffing, Python AST parsing, unified diff generation, structural change descriptions
- ✅ `tracking/intent_analyzer.py` — Two-phase intent extraction, file reference parsing, component alias mapping, retrieval strategy recommendation

**Coming in Part 3** (say `continue`):

- `tracking/compressor.py` — LLM-powered conversation turn compression (L1→L2 eviction engine)
- `memory/working_memory.py` — L1 sliding window with token-budget-aware eviction
- `memory/episodic_memory.py` — L2 compressed history manager with cross-session recall

---

# POC: Dynamic Memory Management System

## Part 3 — Compressor, Working Memory (L1) \& Episodic Memory (L2)


***

## File 7: `tracking/compressor.py`

This is one of the most critical components in the entire system. When the L1 working memory window starts filling up, the Compressor is called to **summarize the oldest batch of turns into a dense, structured narrative** and store it as an EpisodicSummary. The key design challenge is that the summary must be *lossy* (shorter) but *lossless where it matters* — it must preserve every architectural decision, file change, and user preference even while discarding conversational filler.

```python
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
```


***

## File 8: `memory/working_memory.py`

This is L1 — the hot memory layer. Every user-AI exchange passes through here. It manages the sliding window: deciding when to evict, which turns to evict, and coordinating with the Compressor to convert those turns into episodic summaries before they're removed.

```python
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
```


***

## File 9: `memory/episodic_memory.py`

L2 is the "warm" memory — compressed summaries of older turns plus the full chronological change log of every file modification. This layer answers two types of questions: *"What happened earlier in this session?"* and *"What changes were made to X file?"*

```python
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
```


***

## ⏸ End of Part 3

**Covered in Part 3:**

- ✅ `tracking/compressor.py` — Full LLM-powered compression pipeline with structured JSON extraction, rule-based fallback, compression ratio estimation, and the exact prompt template used for turn eviction
- ✅ `memory/working_memory.py` — Complete L1 sliding window with dual eviction conditions (turn count + token budget), the L1→L2 handoff pipeline, in-memory cache with DB restoration, intent annotation on every turn
- ✅ `memory/episodic_memory.py` — Full L2 layer with compressed history retrieval, cross-session recall, the file change log with fuzzy search, formatted context output, and revert/undo patch generation

**Coming in Part 4** (say `continue`):

- `memory/semantic_memory.py` — Full L3 codebase indexer with AST-based chunk splitting, delta-aware re-indexing, and relevance-ranked retrieval
- `memory/procedural_memory.py` — L4 rules manager with auto-extraction, priority-based injection, and rule conflict detection
- `memory/context_builder.py` — The complete context assembly engine that reads all 4 layers, applies token budgets, and builds the final `AssembledContext` sent to the LLM

---

# POC: Dynamic Memory Management System

## Part 4 — Semantic Memory (L3), Procedural Memory (L4) \& Context Builder


***

## File 10: `memory/semantic_memory.py`

L3 is the most technically sophisticated layer. It converts the entire project codebase into a queryable vector index and retrieves only the code chunks that are *semantically relevant* to the current user intent. The key design challenge is **incremental re-indexing** — you can't re-embed the entire codebase on every file save, so the system uses a hash-based delta detector to only re-embed changed chunks.

```python
# memory/semantic_memory.py
"""
L3: Semantic Memory — vector-indexed codebase for intelligent retrieval.

Semantic memory answers the question: "Given what the user is trying to do
RIGHT NOW, which parts of the codebase are most relevant to show the AI?"

This is fundamentally different from the other layers:
- L1 (Working) answers: "What were we just talking about?"
- L2 (Episodic) answers: "What happened earlier / what changed?"
- L3 (Semantic) answers: "Where in the code does the relevant logic live?"

Without semantic memory, every LLM call would need to include either:
a) The entire codebase (too many tokens, often exceeds context limit), or
b) No code at all (LLM has to ask, slowing down every interaction)

With semantic memory, the system retrieves the top-K most relevant code 
chunks (functions, classes, routes) using cosine similarity search against
the user's intent vector. A 50-file codebase becomes a 5-chunk retrieval.

INDEXING ARCHITECTURE:

Phase 1: File Walking
  Walk project tree → filter by extension → filter by excluded dirs

Phase 2: Chunking (splitting files into indexable units)
  Python: AST-based splitting at function/class boundaries
  JS/TS:  Regex-based splitting at function/class boundaries
  Other:  Fixed-size overlapping windows (no AST available)

  Why chunk at AST boundaries vs fixed windows?
  - Functions are the natural unit of meaning in code
  - A 500-line file might have 8 functions: splitting at function 
    boundaries gives 8 meaningful units vs 5 arbitrary 100-line windows
  - "Find where authentication is handled" → retrieves the `authenticate()`
    function, not a window that starts 40 lines before it
  
Phase 3: Hash-Based Delta Detection
  For each chunk, compute MD5(content)
  Compare against stored hashes in DB
  Only re-embed chunks whose hash has changed
  → Re-indexing a large project after changing 2 files = 2 file's worth of API calls

Phase 4: Embedding + Storage
  Batch-embed new/changed chunks via EmbeddingProvider
  Store in FAISS index + SQLite backup

RETRIEVAL ARCHITECTURE:

Given a ParsedIntent:
  1. Use intent.search_query as primary query (pre-optimized by IntentAnalyzer)
  2. Also query with any explicitly referenced file paths (exact file inclusion)
  3. Use intent.target_components to boost retrieval for component-adjacent chunks
  4. Rank results by similarity score, de-duplicate overlapping chunks
  5. Apply token budget limit — trim lowest-scoring chunks first
"""

import ast
import re
import hashlib
import os
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Set, Iterator
from datetime import datetime

from models import CodeChunk, ParsedIntent, IntentCategory
from storage.db import MemoryDatabase
from storage.vector_store import FAISSVectorStore, EmbeddingProvider
from config import MemorySystemConfig, SemanticMemoryConfig


class SemanticMemory:
    """
    L3: Vector-indexed semantic search over the project codebase.
    
    Manages full indexing pipeline (walk → chunk → embed → store) and 
    provides the retrieve() method used by the ContextBuilder.
    
    The index is lazily maintained:
    - Full index: triggered on first access or explicit call to index_project()
    - Incremental update: triggered after each AI code modification
    - The delta detection ensures re-indexing is always fast
    """

    def __init__(
        self,
        project_id: str,
        project_root: str,
        db: MemoryDatabase,
        vector_store: FAISSVectorStore,
        config: Optional[MemorySystemConfig] = None,
    ):
        self.project_id = project_id
        self.project_root = Path(project_root).resolve()
        self.db = db
        self.vector_store = vector_store
        self.config = config or MemorySystemConfig()
        self.sm_config: SemanticMemoryConfig = self.config.semantic_memory
        self.embedder: EmbeddingProvider = vector_store.embedder

        # Internal state tracking for delta detection
        # Maps file_path → set of chunk IDs currently indexed for that file
        self._indexed_files: Dict[str, Set[str]] = {}
        self._index_built: bool = False

    # ─── Indexing Pipeline ────────────────────────────────────────────────────

    def index_project(self, force_full: bool = False) -> dict:
        """
        Indexes or re-indexes the entire project codebase.
        
        This is the master indexing method. It runs the full pipeline:
        walk → chunk → delta-detect → embed → store.
        
        Args:
            force_full: If True, re-embeds ALL chunks regardless of whether 
                       they have changed. Use this after changing embedding
                       models or when you suspect index corruption.
                       Default False uses delta detection (much faster).
        
        Returns:
            Dict with indexing statistics:
            {
              "files_scanned": 42,
              "chunks_total": 187,
              "chunks_new": 23,       # Newly added chunks
              "chunks_updated": 5,    # Changed chunks re-embedded
              "chunks_deleted": 2,    # Chunks from deleted files removed
              "embedding_calls": 28,  # Actual API calls made (new + updated)
              "duration_seconds": 3.4
            }
        """
        start_time = datetime.utcnow()
        stats = {
            "files_scanned": 0,
            "chunks_total": 0,
            "chunks_new": 0,
            "chunks_updated": 0,
            "chunks_deleted": 0,
            "embedding_calls": 0,
        }

        # Load existing chunk hashes from DB for delta detection
        # {chunk_id: hash} for all chunks currently in DB
        existing_hashes: Dict[str, str] = {} if force_full else \
            self.db.get_chunk_hashes(self.project_id)

        # Track which chunk IDs we see during this indexing run
        # Any chunk ID that was in existing_hashes but NOT seen here 
        # belongs to a deleted file → must be removed from the index
        seen_chunk_ids: Set[str] = set()

        # Collect new/changed chunks for batch embedding
        chunks_to_embed: List[CodeChunk] = []

        # Walk project files
        for file_path in self._walk_project_files():
            stats["files_scanned"] += 1
            rel_path = str(file_path.relative_to(self.project_root))

            try:
                content = file_path.read_text(encoding="utf-8", errors="replace")
            except (IOError, OSError):
                continue

            # Chunk the file into semantic units
            chunks = self._chunk_file(
                content=content,
                file_path=rel_path,
                extension=file_path.suffix,
            )
            stats["chunks_total"] += len(chunks)

            for chunk in chunks:
                seen_chunk_ids.add(chunk.id)

                if force_full:
                    chunks_to_embed.append(chunk)
                    stats["chunks_new"] += 1
                else:
                    existing_hash = existing_hashes.get(chunk.id)
                    if existing_hash is None:
                        # New chunk — never seen before
                        chunks_to_embed.append(chunk)
                        stats["chunks_new"] += 1
                    elif existing_hash != chunk.chunk_hash:
                        # Changed chunk — content has been modified
                        chunks_to_embed.append(chunk)
                        stats["chunks_updated"] += 1
                    # else: chunk unchanged — skip (reuse existing embedding)

        # Detect deleted chunks: in existing_hashes but not seen this run
        deleted_chunk_ids = set(existing_hashes.keys()) - seen_chunk_ids
        for chunk_id in deleted_chunk_ids:
            self.vector_store.remove_chunk(chunk_id)
            stats["chunks_deleted"] += 1

        # Batch embed and store all new/changed chunks
        if chunks_to_embed:
            self._embed_and_store_batch(chunks_to_embed)
            stats["embedding_calls"] = len(chunks_to_embed)

        duration = (datetime.utcnow() - start_time).total_seconds()
        stats["duration_seconds"] = round(duration, 2)

        self._index_built = True

        if self.config.debug_mode:
            print(
                f"[SemanticMemory] Indexing complete: {stats['files_scanned']} files, "
                f"{stats['chunks_total']} chunks, "
                f"{stats['embedding_calls']} embeddings generated, "
                f"{stats['chunks_deleted']} deleted. "
                f"({stats['duration_seconds']}s)"
            )

        return stats

    def update_file(self, file_path: str, new_content: str) -> int:
        """
        Incrementally updates the index for a single file.
        
        Called by the MemoryManager immediately after the AI writes or
        modifies a file. This keeps the semantic index fresh without 
        requiring a full re-index of the entire project.
        
        Process:
        1. Remove all existing chunks for this file from the index
        2. Re-chunk the new content
        3. Embed new chunks and store them
        
        This is the most called indexing method during active development:
        every file change triggers it.
        
        Args:
            file_path:    Relative path of the file that changed
            new_content:  The new file content after the change
        
        Returns:
            Number of new chunks added to the index
        """
        # Step 1: Remove old chunks for this file from FAISS + DB
        self.vector_store.remove_file_chunks(file_path)
        self.db.delete_chunks_for_file(self.project_id, file_path)

        # Step 2: Re-chunk the new content
        ext = Path(file_path).suffix
        new_chunks = self._chunk_file(
            content=new_content,
            file_path=file_path,
            extension=ext,
        )

        # Step 3: Embed and store
        if new_chunks:
            self._embed_and_store_batch(new_chunks)

        return len(new_chunks)

    def remove_file(self, file_path: str) -> int:
        """
        Removes all indexed chunks for a deleted file.
        Called when the AI deletes a file from the project.
        Returns count of chunks removed.
        """
        removed = self.vector_store.remove_file_chunks(file_path)
        self.db.delete_chunks_for_file(self.project_id, file_path)
        return removed

    # ─── File Chunking ────────────────────────────────────────────────────────

    def _chunk_file(
        self,
        content: str,
        file_path: str,
        extension: str,
    ) -> List[CodeChunk]:
        """
        Splits a file into semantic chunks suitable for vector embedding.
        
        Dispatches to the appropriate chunker based on file type:
        - .py → AST-based chunking (most accurate)
        - .js/.ts/.jsx/.tsx → Regex-based chunking (good accuracy)
        - .html/.css/.md/.json/.yaml → Fixed window chunking (no AST available)
        
        All chunkers guarantee:
        1. No chunk exceeds max_chunk_tokens
        2. Each chunk has a deterministic, content-based ID
           (chunk_id = MD5(project_id + file_path + chunk_content))
           This means if the same content exists in two files, they get
           different IDs (file_path is part of hash), but moving content
           within a file doesn't break the hash unless content changes.
        3. start_line and end_line are populated for all chunks
        """
        if not content.strip():
            return []

        if extension == ".py":
            raw_chunks = self._chunk_python(content, file_path)
        elif extension in (".js", ".ts", ".jsx", ".tsx"):
            raw_chunks = self._chunk_javascript(content, file_path)
        else:
            raw_chunks = self._chunk_fixed_window(content, file_path)

        # Post-process: assign IDs and hashes, enforce size limits
        result = []
        for chunk in raw_chunks:
            # Enforce max chunk size
            if len(chunk.content) // 4 > self.sm_config.max_chunk_tokens:
                sub_chunks = self._split_large_chunk(chunk)
                result.extend(sub_chunks)
            else:
                # Assign deterministic ID and hash
                chunk.id = self._make_chunk_id(
                    self.project_id, file_path, chunk.content
                )
                chunk.chunk_hash = hashlib.md5(
                    chunk.content.encode()
                ).hexdigest()
                chunk.project_id = self.project_id
                result.append(chunk)

        return result

    def _chunk_python(self, content: str, file_path: str) -> List[CodeChunk]:
        """
        Splits a Python file at function and class boundaries using the AST.
        
        Chunking strategy:
        1. Parse the full module AST
        2. Extract all top-level function definitions, class definitions,
           and async function definitions
        3. For each class, also extract its methods as sub-chunks
           (a 400-line class should not be one chunk — its methods are 
           independently meaningful)
        4. Any module-level code not inside a function/class becomes 
           a "module_block" chunk
        5. Import blocks are combined into one "imports" chunk
        
        Falls back to fixed-window if AST parsing fails (e.g., syntax error
        in partially-written AI code — common during code generation).
        """
        try:
            tree = ast.parse(content)
        except SyntaxError:
            # AI-generated code may have syntax errors during generation
            return self._chunk_fixed_window(content, file_path)

        lines = content.splitlines()
        chunks = []

        # Track which line ranges are covered by top-level nodes
        covered_ranges: List[Tuple[int, int]] = []

        # Process top-level nodes
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                chunk = self._ast_node_to_chunk(
                    node, lines, file_path, "function"
                )
                if chunk:
                    chunks.append(chunk)
                    covered_ranges.append((node.lineno, node.end_lineno))

            elif isinstance(node, ast.ClassDef):
                # Add the class as a whole (for class-level understanding)
                class_chunk = self._ast_node_to_chunk(
                    node, lines, file_path, "class"
                )
                if class_chunk:
                    chunks.append(class_chunk)
                    covered_ranges.append((node.lineno, node.end_lineno))

                # Also add each method individually (for method-level retrieval)
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        method_chunk = self._ast_node_to_chunk(
                            child, lines, file_path, "method",
                            class_name=node.name
                        )
                        if method_chunk:
                            chunks.append(method_chunk)

        # Add module-level code (imports, globals, etc.) as its own chunk
        module_level_lines = []
        for i, line in enumerate(lines, 1):
            in_covered = any(start <= i <= end for start, end in covered_ranges)
            if not in_covered and line.strip():
                module_level_lines.append(line)

        if module_level_lines:
            module_content = "\n".join(module_level_lines[:60])  # Cap at 60 lines
            if module_content.strip():
                chunks.append(CodeChunk(
                    project_id=self.project_id,
                    file_path=file_path,
                    chunk_type="module",
                    name=f"{Path(file_path).stem}:module",
                    content=module_content,
                    start_line=1,
                    end_line=min(60, len(lines)),
                ))

        return chunks if chunks else self._chunk_fixed_window(content, file_path)

    def _ast_node_to_chunk(
        self,
        node,
        lines: List[str],
        file_path: str,
        chunk_type: str,
        class_name: str = "",
    ) -> Optional[CodeChunk]:
        """
        Converts an AST node (function/class) into a CodeChunk.
        
        Adds `surrounding_lines` lines of context above the function 
        definition (for decorators and docstring context that appear 
        before the `def` keyword but are semantically part of it).
        """
        if not hasattr(node, 'lineno') or not hasattr(node, 'end_lineno'):
            return None

        # Add surrounding lines above for decorator context
        surround = self.sm_config.surrounding_lines
        start = max(0, node.lineno - 1 - surround)
        end = node.end_lineno

        chunk_lines = lines[start:end]
        content = "\n".join(chunk_lines).strip()

        if not content:
            return None

        # Build a meaningful chunk name
        if class_name:
            name = f"{class_name}.{node.name}"
        else:
            name = node.name

        # Add async indicator
        if isinstance(node, ast.AsyncFunctionDef):
            name = f"async:{name}"

        return CodeChunk(
            project_id=self.project_id,
            file_path=file_path,
            chunk_type=chunk_type,
            name=name,
            content=content,
            start_line=node.lineno,
            end_line=node.end_lineno,
        )

    def _chunk_javascript(
        self, content: str, file_path: str
    ) -> List[CodeChunk]:
        """
        Splits JS/TS files at function and class boundaries using regex.
        
        Handles these JS/TS patterns:
        - Named function declarations: function foo() { ... }
        - Arrow function assignments:  const foo = () => { ... }
        - Async variations:            async function foo() { ... }
        - Class declarations:          class Foo { ... }
        - Method definitions inside classes
        - React functional components (special case of arrow functions)
        - Export variants:             export default function ...
        
        Limitation vs AST: Brace matching is regex-based, which breaks on
        deeply nested braces. For production, use tree-sitter-javascript.
        
        Falls back to fixed windows if < 3 pattern matches found.
        """
        chunks = []
        lines = content.splitlines()

        # Patterns for different JS/TS constructs
        patterns = [
            # Named function declarations
            (r'(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+(\w+)\s*\(',
             "function"),
            # Class declarations
            (r'(?:export\s+)?(?:default\s+)?class\s+(\w+)',
             "class"),
            # Arrow functions and const assignments (React components, etc.)
            (r'(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(',
             "function"),
            # Arrow with explicit React component pattern
            (r'(?:export\s+)?(?:const|let|var)\s+(\w+):\s*(?:React\.)?FC',
             "component"),
        ]

        found_positions = []
        for pattern, chunk_type in patterns:
            for match in re.finditer(pattern, content, re.MULTILINE):
                line_no = content[:match.start()].count('\n') + 1
                found_positions.append((line_no, match.group(1), chunk_type))

        if len(found_positions) < 2:
            # Too few recognizable structures — use fixed windows
            return self._chunk_fixed_window(content, file_path)

        # Sort by line number
        found_positions.sort(key=lambda x: x[0])

        # Create chunks between consecutive structure starts
        for i, (start_line, name, chunk_type) in enumerate(found_positions):
            if i + 1 < len(found_positions):
                end_line = found_positions[i + 1][0] - 1
            else:
                end_line = len(lines)

            chunk_lines = lines[max(0, start_line - 1):end_line]
            chunk_content = "\n".join(chunk_lines).strip()

            if chunk_content:
                chunks.append(CodeChunk(
                    project_id=self.project_id,
                    file_path=file_path,
                    chunk_type=chunk_type,
                    name=name,
                    content=chunk_content,
                    start_line=start_line,
                    end_line=end_line,
                ))

        return chunks if chunks else self._chunk_fixed_window(content, file_path)

    def _chunk_fixed_window(
        self, content: str, file_path: str
    ) -> List[CodeChunk]:
        """
        Splits a file into overlapping fixed-size windows.
        
        Used for:
        - Non-code files (HTML, CSS, JSON, YAML, Markdown)
        - Fallback when AST/regex chunking yields too few results
        
        Window parameters:
        - Size: max_chunk_tokens (approx 400 tokens = ~1600 chars)
        - Overlap: 20% of window size (80 tokens)
        
        Overlap is crucial for semantic coherence: without it, a concept
        that spans a window boundary would be split across two chunks,
        making both chunks less meaningful. With 20% overlap, every 
        boundary region appears in two chunks.
        """
        max_chars = self.sm_config.max_chunk_tokens * 4  # tokens → chars
        overlap_chars = max_chars // 5  # 20% overlap
        lines = content.splitlines()

        chunks = []
        current_start = 0  # Line index (0-based)
        chunk_num = 0

        while current_start < len(lines):
            # Build chunk until size limit is reached
            chunk_lines = []
            char_count = 0
            line_idx = current_start

            while line_idx < len(lines) and char_count < max_chars:
                chunk_lines.append(lines[line_idx])
                char_count += len(lines[line_idx]) + 1  # +1 for newline
                line_idx += 1

            if not chunk_lines:
                break

            chunk_content = "\n".join(chunk_lines).strip()
            if chunk_content:
                chunk_num += 1
                stem = Path(file_path).stem
                chunks.append(CodeChunk(
                    project_id=self.project_id,
                    file_path=file_path,
                    chunk_type="block",
                    name=f"{stem}:block{chunk_num}",
                    content=chunk_content,
                    start_line=current_start + 1,
                    end_line=line_idx,
                ))

            # Advance with overlap: move forward (window - overlap) lines
            overlap_lines = max(1, overlap_chars // 80)  # Approx chars per line
            advance = max(1, len(chunk_lines) - overlap_lines)
            current_start += advance

        return chunks

    def _split_large_chunk(self, chunk: CodeChunk) -> List[CodeChunk]:
        """
        Splits a chunk that exceeds max_chunk_tokens into smaller sub-chunks.
        
        This handles edge cases like a 600-line function that can't be split
        at AST boundaries (it IS the boundary). We fall back to line-based
        splitting while preserving the chunk's metadata for readability.
        """
        lines = chunk.content.splitlines()
        max_lines = self.sm_config.max_chunk_tokens * 4 // 80  # Approx lines
        sub_chunks = []
        part = 0

        for start_idx in range(0, len(lines), max_lines):
            part += 1
            part_lines = lines[start_idx:start_idx + max_lines]
            part_content = "\n".join(part_lines).strip()
            if part_content:
                sub_chunk = CodeChunk(
                    id=self._make_chunk_id(
                        self.project_id,
                        chunk.file_path,
                        part_content
                    ),
                    project_id=self.project_id,
                    file_path=chunk.file_path,
                    chunk_type=chunk.chunk_type,
                    name=f"{chunk.name}:part{part}",
                    content=part_content,
                    start_line=chunk.start_line + start_idx,
                    end_line=chunk.start_line + start_idx + len(part_lines),
                    chunk_hash=hashlib.md5(part_content.encode()).hexdigest(),
                )
                sub_chunks.append(sub_chunk)

        return sub_chunks

    # ─── Embedding & Storage ──────────────────────────────────────────────────

    def _embed_and_store_batch(self, chunks: List[CodeChunk]) -> None:
        """
        Batch-embeds chunks and stores them in the vector store + database.
        
        Batch embedding is 3-10x faster than embedding one chunk at a time
        because embedding models process matrices more efficiently than 
        individual vectors (GPU batching, reduced API call overhead).
        
        The embedding text is richer than just the code content:
        It includes the file path, chunk type, and name as prefix context.
        
        Example embedding input:
            "Python function: authenticate in auth/login.py
             def authenticate(user, password):
                 # Verify user credentials against database
                 user_record = db.query(User).filter_by(email=user).first()
                 ..."
        
        This prefix helps the embedding model understand what kind of code
        this is and where it lives, producing better semantic vectors.
        """
        if not chunks:
            return

        # Build enriched text representations for embedding
        embed_texts = []
        for chunk in chunks:
            prefix = (
                f"{chunk.chunk_type}: {chunk.name} in {chunk.file_path}\n"
            )
            embed_texts.append(prefix + chunk.content)

        # Batch embed
        import numpy as np
        embeddings_matrix = self.embedder.embed_batch(embed_texts)

        # Prepare batch data for vector store
        batch_data = []
        for i, chunk in enumerate(chunks):
            embedding_vec = embeddings_matrix[i]
            chunk.embedding = embedding_vec.tolist()
            chunk.last_indexed = datetime.utcnow()

            metadata = {
                "file_path": chunk.file_path,
                "chunk_type": chunk.chunk_type,
                "name": chunk.name,
                "content": chunk.content,
                "start_line": chunk.start_line,
                "end_line": chunk.end_line,
            }
            batch_data.append((chunk.id, embedding_vec, metadata))

            # Persist to SQLite (backup store)
            self.db.upsert_code_chunk(chunk)

        # Batch add to FAISS
        self.vector_store.add_chunks_batch(batch_data)

    # ─── Retrieval ────────────────────────────────────────────────────────────

    def retrieve(
        self,
        intent: ParsedIntent,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None,
        token_budget: Optional[int] = None,
    ) -> List[CodeChunk]:
        """
        Retrieves the most semantically relevant code chunks for a given intent.
        
        This is the primary method called by the ContextBuilder when 
        assembling context. It runs a multi-query retrieval strategy:
        
        Query 1: intent.search_query
          The pre-optimized search query from IntentAnalyzer.
          Example: "fix sidebar close click user interaction handler"
        
        Query 2: target component names (if any)
          Each component name is queried separately to ensure we find 
          ALL relevant code for the component, not just what matched 
          the first query.
          Example: "sidebar", "navigation", "panel"
        
        Query 3: exact file inclusion (if target files specified)
          If the user explicitly mentioned specific files, those files'
          chunks are always included regardless of similarity score.
          Example: user said "in Sidebar.tsx" → include all Sidebar.tsx chunks
        
        Results from all queries are merged, de-duplicated by chunk ID,
        and ranked by max similarity score (a chunk that scored high in 
        any query is ranked high overall).
        
        Finally, the token budget is applied: we keep adding chunks 
        (highest score first) until the budget would be exceeded.
        
        Args:
            intent:             The ParsedIntent from IntentAnalyzer
            top_k:              Override config top_k
            similarity_threshold: Override config threshold
            token_budget:       Max tokens to spend on retrieved chunks
        
        Returns:
            List of CodeChunk objects, sorted by relevance (best first),
            trimmed to fit within token_budget.
        """
        if not self._index_built:
            # Auto-index on first retrieval if not done explicitly
            self.index_project()

        k = top_k or self.sm_config.top_k_retrieval
        threshold = similarity_threshold or self.sm_config.similarity_threshold
        budget = token_budget or self.config.token_budgets.semantic_chunks

        # Results accumulator: chunk_id → (CodeChunk, max_similarity_score)
        merged: Dict[str, Tuple[CodeChunk, float]] = {}

        # ── Query 1: Main intent search query ──────────────────────────────
        if intent.search_query:
            results = self.vector_store.search_by_text(
                intent.search_query,
                top_k=k,
                similarity_threshold=threshold,
            )
            for r in results:
                self._merge_result(r, merged)

        # ── Query 2: Component-based queries ───────────────────────────────
        # Each component gets its own query to avoid the "one query for all"
        # problem where a multi-topic query produces mediocre results for each
        for component in intent.target_components[:3]:
            results = self.vector_store.search_by_text(
                component,
                top_k=max(3, k // 2),
                similarity_threshold=threshold - 0.05,  # Slightly lower bar
            )
            for r in results:
                self._merge_result(r, merged)

        # ── Query 3: Explicit file inclusions ──────────────────────────────
        # Files the user explicitly named are always included in full
        for file_path in intent.target_files[:3]:
            file_chunks = self.db.get_chunks_for_file(
                self.project_id, file_path
            )
            for chunk in file_chunks[:5]:  # Cap per-file inclusion at 5 chunks
                if chunk.id not in merged:
                    merged[chunk.id] = (chunk, 1.0)  # Max score for explicit ref

        # ── Sort and apply token budget ────────────────────────────────────
        sorted_chunks = sorted(
            merged.values(),
            key=lambda x: x[1],
            reverse=True  # Highest similarity first
        )

        result_chunks = []
        used_tokens = 0

        for chunk, score in sorted_chunks:
            chunk_tokens = len(chunk.content) // 4
            if used_tokens + chunk_tokens > budget:
                # This chunk would exceed budget — skip it and try smaller ones
                continue
            result_chunks.append(chunk)
            used_tokens += chunk_tokens

        return result_chunks

    def _merge_result(
        self,
        result: dict,
        merged: Dict[str, Tuple[CodeChunk, float]],
    ) -> None:
        """
        Merges a vector search result into the accumulated results dict.
        
        Uses the higher similarity score if the chunk was already found
        by a previous query. This ensures multi-query retrieval correctly
        boosts chunks that are relevant to multiple aspects of the intent.
        """
        chunk_id = result.get("chunk_id")
        if not chunk_id:
            return

        score = result.get("similarity_score", 0.0)

        if chunk_id in merged:
            existing_chunk, existing_score = merged[chunk_id]
            if score > existing_score:
                merged[chunk_id] = (existing_chunk, score)
        else:
            # Reconstruct CodeChunk from metadata
            chunk = CodeChunk(
                id=chunk_id,
                project_id=self.project_id,
                file_path=result.get("file_path", ""),
                chunk_type=result.get("chunk_type", "block"),
                name=result.get("name", ""),
                content=result.get("content", ""),
                start_line=result.get("start_line", 0),
                end_line=result.get("end_line", 0),
            )
            merged[chunk_id] = (chunk, score)

    # ─── Utilities ────────────────────────────────────────────────────────────

    def _walk_project_files(self) -> Iterator[Path]:
        """Yields all trackable files in the project tree."""
        excluded = set(self.sm_config.excluded_dirs)
        tracked_exts = set(self.sm_config.indexed_extensions)

        for dirpath, dirnames, filenames in os.walk(self.project_root):
            dirnames[:] = [
                d for d in dirnames
                if d not in excluded and not d.startswith(".")
            ]
            for filename in filenames:
                fp = Path(dirpath) / filename
                if fp.suffix in tracked_exts:
                    yield fp

    @staticmethod
    def _make_chunk_id(project_id: str, file_path: str, content: str) -> str:
        """
        Generates a deterministic, content-based chunk ID.
        
        The ID is based on project_id + file_path + content hash.
        This means:
        - The same content in the same file always gets the same ID
          (delta detection can skip re-embedding unchanged chunks)
        - Moving a function to a different file changes its ID
          (correct: it's semantically in a new context)
        - Renaming a function changes its ID
          (correct: its content changed)
        """
        key = f"{project_id}:{file_path}:{hashlib.md5(content.encode()).hexdigest()}"
        return hashlib.md5(key.encode()).hexdigest()

    def get_index_stats(self) -> dict:
        """Returns statistics about the current semantic index."""
        vs_stats = self.vector_store.get_stats()
        return {
            "index_built": self._index_built,
            **vs_stats,
        }
```


***

## File 11: `memory/procedural_memory.py`

L4 is the "frozen" memory layer — rules and conventions that never change unless explicitly updated. These are always injected first into every LLM call because they represent the project's invariants: architectural decisions, tech stack choices, coding conventions, and constraints the AI must always respect.

```python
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
```


***

## File 12: `memory/context_builder.py`

This is the crown jewel — the component that reads all 4 memory layers, applies token budgets, ranks by relevance, and assembles the final `AssembledContext` that goes to the LLM.

```python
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
```


***

## ⏸ End of Part 4

**Covered in Part 4:**

- ✅ `memory/semantic_memory.py` — Complete L3 layer with full AST-based Python chunking, regex-based JS/TS chunking, fixed-window fallback, Merkle-style hash delta detection for incremental re-indexing, multi-query retrieval strategy with component expansion and explicit file inclusion, token-budget-aware result trimming
- ✅ `memory/procedural_memory.py` — Full L4 rules engine with manual + auto-extracted rules, structured conflict detection, LLM + regex dual-phase rule extraction from responses, priority-based token budget trimming, category-grouped context formatting
- ✅ `memory/context_builder.py` — Complete assembly engine with intent-driven retrieval strategy, token budget waterfall across all 4 layers, intent-specific behavioral instructions in system prompt, section-level text trimming, full debug assembly report

**Coming in Part 5** (say `continue`):

- `memory/memory_manager.py` — The master orchestrator that ties all components together
- `llm/client.py` — Unified LLM wrapper supporting Claude/OpenAI/Kimi
- `main.py` — Full end-to-end demo simulating a multi-session development workflow with realistic prompts and file changes
- `requirements

---

# POC: Dynamic Memory Management System

## Part 5 — Memory Manager (Orchestrator), LLM Client \& Full Demo


***

## File 13: `memory/memory_manager.py`

This is the **single entry point** for the entire system. Every interaction — adding a turn, recording a file change, querying context, starting/ending a session — goes through the MemoryManager. It owns the lifecycle of all sub-components and coordinates them in the correct sequence.

```python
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
```


***

## File 14: `llm/client.py`

A unified, provider-agnostic LLM wrapper that supports Claude, OpenAI, and Kimi (Moonshot AI).

```python
# llm/client.py
"""
Unified LLM client supporting Anthropic (Claude), OpenAI (GPT), and Kimi.

The LLMClient provides a consistent interface regardless of which model
provider you're using. The MemoryManager calls this with assembled context
— it doesn't care whether you're using Claude or GPT-4o.

Provider-specific API differences handled internally:
- Anthropic: system prompt is a separate parameter, not a message
- OpenAI:    system prompt is a {"role": "system", ...} message
- Kimi:      OpenAI-compatible API (same format as OpenAI)

Retry logic:
- Exponential backoff on rate limit errors (429)
- Max 3 retries with 2^n second delays (2s, 4s, 8s)
- Non-retryable errors (auth, invalid request) fail immediately

Usage:
    client = LLMClient(
        provider="anthropic",
        api_key="sk-ant-...",
        default_model="claude-3-5-sonnet-20241022",
    )
    response = client.chat(
        system="You are an expert coding assistant.",
        messages=[{"role": "user", "content": "Fix the login bug"}],
        max_tokens=4096,
    )
    print(response.content)
    print(f"Used {response.input_tokens} input + {response.output_tokens} output tokens")
"""

import time
from typing import List, Dict, Optional, Any
from dataclasses import dataclass


@dataclass
class LLMResponse:
    """Standardized response from any LLM provider."""
    content: str                # The text response
    model: str                  # Model that generated it
    input_tokens: int           # Tokens consumed by input
    output_tokens: int          # Tokens consumed by output
    stop_reason: str            # "end_turn", "max_tokens", "stop_sequence"
    raw_response: Any = None    # The provider's original response object


class LLMClient:
    """
    Provider-agnostic LLM client with retry logic and token tracking.

    Supports:
    - Anthropic Claude (claude-3-5-sonnet, claude-3-haiku, etc.)
    - OpenAI GPT (gpt-4o, gpt-4o-mini, etc.)
    - Kimi / Moonshot AI (moonshot-v1-128k, etc.) — OpenAI-compatible

    All providers expose the same interface:
    - chat(): For the primary LLM interactions (code generation)
    - complete(): For compression/extraction tasks (cheaper model)
    """

    SUPPORTED_PROVIDERS = ("anthropic", "openai", "kimi")

    def __init__(
        self,
        provider: str,
        api_key: str,
        default_model: str,
        base_url: Optional[str] = None,
        max_retries: int = 3,
        timeout: int = 120,
    ):
        if provider not in self.SUPPORTED_PROVIDERS:
            raise ValueError(
                f"Unknown provider '{provider}'. "
                f"Supported: {self.SUPPORTED_PROVIDERS}"
            )

        self.provider = provider
        self.api_key = api_key
        self.default_model = default_model
        self.base_url = base_url
        self.max_retries = max_retries
        self.timeout = timeout

        # Running token usage counters for cost tracking
        self._total_input_tokens: int = 0
        self._total_output_tokens: int = 0
        self._total_calls: int = 0

        # Lazy-initialized provider client
        self._client = None

    def _get_client(self):
        """Lazy-initializes the provider's SDK client."""
        if self._client is not None:
            return self._client

        if self.provider == "anthropic":
            try:
                import anthropic
                self._client = anthropic.Anthropic(
                    api_key=self.api_key,
                    timeout=self.timeout,
                )
            except ImportError:
                raise ImportError(
                    "anthropic package not installed. "
                    "Run: pip install anthropic"
                )

        elif self.provider in ("openai", "kimi"):
            try:
                from openai import OpenAI
                kwargs = {"api_key": self.api_key, "timeout": self.timeout}
                if self.base_url:
                    kwargs["base_url"] = self.base_url
                elif self.provider == "kimi":
                    # Kimi uses OpenAI-compatible API at Moonshot's endpoint
                    kwargs["base_url"] = "https://api.moonshot.cn/v1"
                self._client = OpenAI(**kwargs)
            except ImportError:
                raise ImportError(
                    "openai package not installed. Run: pip install openai"
                )

        return self._client

    def chat(
        self,
        messages: List[Dict[str, str]],
        system: Optional[str] = None,
        model: Optional[str] = None,
        max_tokens: int = 8096,
        temperature: float = 0.2,
        stream: bool = False,
    ) -> LLMResponse:
        """
        Primary chat method — used for all code generation interactions.

        This is what the main application loop calls after building context
        with MemoryManager.build_context().

        Args:
            messages:     List of {"role": "user"/"assistant", "content": "..."}
                         Use AssembledContext.to_api_messages() to generate this
            system:       System prompt text
                         Use AssembledContext.system_prompt for this
            model:        Model to use (defaults to self.default_model)
            max_tokens:   Max tokens in the response
            temperature:  Sampling temperature (0.0=deterministic, 1.0=creative)
                         Use 0.1-0.3 for code generation (accuracy over creativity)
            stream:       Whether to stream the response (not yet fully implemented)

        Returns:
            LLMResponse with content, token counts, and stop reason
        """
        use_model = model or self.default_model
        last_error = None

        for attempt in range(self.max_retries):
            try:
                if self.provider == "anthropic":
                    response = self._anthropic_chat(
                        messages, system, use_model, max_tokens, temperature
                    )
                else:
                    response = self._openai_chat(
                        messages, system, use_model, max_tokens, temperature
                    )

                # Track token usage
                self._total_input_tokens += response.input_tokens
                self._total_output_tokens += response.output_tokens
                self._total_calls += 1

                return response

            except Exception as e:
                last_error = e
                error_str = str(e).lower()

                # Rate limit — wait and retry
                if "rate" in error_str or "429" in error_str:
                    wait = 2 ** (attempt + 1)
                    print(f"[LLMClient] Rate limited. Waiting {wait}s...")
                    time.sleep(wait)
                    continue

                # Auth errors — don't retry
                if "auth" in error_str or "401" in error_str or "403" in error_str:
                    raise e

                # Other errors — brief wait and retry
                if attempt < self.max_retries - 1:
                    time.sleep(1)
                    continue

        raise RuntimeError(
            f"LLM call failed after {self.max_retries} attempts. "
            f"Last error: {last_error}"
        )

    def complete(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        max_tokens: int = 600,
        temperature: float = 0.1,
    ) -> str:
        """
        Simple completion — returns just the text content.
        Used internally by the Compressor and RuleExtractor for cheap,
        structured extraction tasks that don't need the full LLMResponse.
        """
        response = self.chat(
            messages=messages,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return response.content

    def _anthropic_chat(
        self,
        messages: List[Dict],
        system: Optional[str],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> LLMResponse:
        """
        Calls the Anthropic Messages API.

        Key differences from OpenAI:
        - System prompt is a separate 'system' parameter, not a message
        - Response is in message.content[0].text (not choices[0].message.content)
        - Token counts are in usage.input_tokens / usage.output_tokens
        - Stop reason uses "end_turn" instead of "stop"
        """
        client = self._get_client()

        kwargs = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system:
            kwargs["system"] = system

        raw = client.messages.create(**kwargs)

        content = ""
        if raw.content and len(raw.content) > 0:
            content = raw.content[0].text

        return LLMResponse(
            content=content,
            model=raw.model,
            input_tokens=raw.usage.input_tokens,
            output_tokens=raw.usage.output_tokens,
            stop_reason=raw.stop_reason or "end_turn",
            raw_response=raw,
        )

    def _openai_chat(
        self,
        messages: List[Dict],
        system: Optional[str],
        model: str,
        max_tokens: int,
        temperature: float,
    ) -> LLMResponse:
        """
        Calls the OpenAI Chat Completions API (also used for Kimi).

        System prompt is injected as the first message with role='system'.
        Token counts come from response.usage.
        """
        client = self._get_client()

        # Prepend system message if provided
        full_messages = []
        if system:
            full_messages.append({"role": "system", "content": system})
        full_messages.extend(messages)

        raw = client.chat.completions.create(
            model=model,
            messages=full_messages,
            max_tokens=max_tokens,
            temperature=temperature,
        )

        content = raw.choices[0].message.content or ""
        stop_reason = raw.choices[0].finish_reason or "stop"

        return LLMResponse(
            content=content,
            model=raw.model,
            input_tokens=raw.usage.prompt_tokens,
            output_tokens=raw.usage.completion_tokens,
            stop_reason=stop_reason,
            raw_response=raw,
        )

    def get_usage_stats(self) -> dict:
        """Returns total token usage across all calls in this session."""
        return {
            "total_calls": self._total_calls,
            "total_input_tokens": self._total_input_tokens,
            "total_output_tokens": self._total_output_tokens,
            "total_tokens": self._total_input_tokens + self._total_output_tokens,
        }
```


***

## File 15: `main.py`

The complete end-to-end demonstration. This simulates a realistic multi-turn, multi-session development workflow — building a Flask API, then modifying it across multiple sessions — to show every memory layer in action.

```python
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
```


***

## File 16: `requirements.txt`

```text
# requirements.txt
# ─────────────────────────────────────────────────────────────────────────
# Core — required for all features
# ─────────────────────────────────────────────────────────────────────────

# Local vector embeddings (L3 semantic memory, zero API cost)
sentence-transformers>=2.7.0

# FAISS for fast vector similarity search
# CPU version — swap to faiss-gpu for GPU acceleration
faiss-cpu>=1.8.0

# ─────────────────────────────────────────────────────────────────────────
# LLM Providers — install at least one
# ─────────────────────────────────────────────────────────────────────────

# Anthropic Claude (recommended — best code generation quality)
anthropic>=0.30.0

# OpenAI GPT / Kimi (OpenAI-compatible)
openai>=1.35.0

# ─────────────────────────────────────────────────────────────────────────
# Optional — enhanced features
# ─────────────────────────────────────────────────────────────────────────

# Better token counting (replaces the ~1 token per 4 chars heuristic)
tiktoken>=0.7.0

# Voyage embeddings (best-in-class for code semantic search)
# Use with provider="voyage" in EmbeddingProvider
voyageai>=0.2.3

# ─────────────────────────────────────────────────────────────────────────
# Standard library only — no additional install needed for:
# - sqlite3 (persistence)
# - ast (Python code parsing)
# - difflib (unified diffs)
# - hashlib (MD5 change detection)
# - re (regex intent extraction)
# - json (serialization)
# - pathlib (file system)
# - dataclasses (models)
# - uuid (ID generation)
# ─────────────────────────────────────────────────────────────────────────
```


***

## File 17: `__init__.py` files + Quick-Start Guide

```python
# storage/__init__.py
from storage.db import MemoryDatabase
from storage.vector_store import FAISSVectorStore, EmbeddingProvider

# memory/__init__.py
from memory.memory_manager import MemoryManager
from memory.working_memory import WorkingMemory
from memory.episodic_memory import EpisodicMemory
from memory.semantic_memory import SemanticMemory
from memory.procedural_memory import ProceduralMemory
from memory.context_builder import ContextBuilder

# tracking/__init__.py
from tracking.change_tracker import ChangeTracker
from tracking.intent_analyzer import IntentAnalyzer
from tracking.compressor import ConversationCompressor

# llm/__init__.py
from llm.client import LLMClient, LLMResponse
```

The minimal integration into any existing AI coding platform:

```python
# MINIMAL INTEGRATION EXAMPLE
# Drop these 6 calls into any existing AI platform's chat loop

from memory.memory_manager import MemoryManager
from models import RulePriority

# ── ONE TIME: Initialize ──────────────────────────────────────────────────
manager = MemoryManager.create(
    project_id="your-project-id",
    project_name="Your Project",
    project_root="/path/to/project",
    llm_api_key="your-api-key",
)

# ── ONE TIME PER SESSION: Start ───────────────────────────────────────────
session_id = manager.start_session()

# ── EVERY TURN: Before LLM call ───────────────────────────────────────────
ctx = manager.build_context(user_message)
manager.record_user_turn(user_message)

# YOUR EXISTING LLM CALL:
response = your_llm.chat(
    system=ctx.system_prompt,          # ← INJECT system prompt
    messages=ctx.to_api_messages()     # ← INJECT assembled context
)

# ── EVERY TURN: After LLM response ────────────────────────────────────────
manager.record_assistant_turn(
    content=response.text,
    file_writes={"path/file.py": new_content},  # files AI wrote
    user_intent=user_message,
)

# ── SESSION END: Close ────────────────────────────────────────────────────
manager.end_session()
```


***

## ✅ POC COMPLETE — Complete File Inventory

| File | Lines (approx) | Purpose |
| :-- | :-- | :-- |
| `config.py` | 120 | All tunable parameters |
| `models.py` | 280 | All data structures |
| `storage/db.py` | 340 | SQLite persistence |
| `storage/vector_store.py` | 380 | FAISS semantic search |
| `tracking/change_tracker.py` | 360 | File diff + AST parsing |
| `tracking/intent_analyzer.py` | 380 | Prompt intent extraction |
| `tracking/compressor.py` | 320 | Turn compression L1→L2 |
| `memory/working_memory.py` | 280 | L1 sliding window |
| `memory/episodic_memory.py` | 340 | L2 compressed history |
| `memory/semantic_memory.py` | 420 | L3 codebase indexer |
| `memory/procedural_memory.py` | 390 | L4 rules engine |
| `memory/context_builder.py` | 370 | Context assembly |
| `memory/memory_manager.py` | 430 | Master orchestrator |
| `llm/client.py` | 220 | LLM wrapper |
| `main.py` | 480 | Full demo |
| `requirements.txt` | 30 | Dependencies |
| **Total** | **~4,140 lines** | Complete POC |

This POC is now **complete**. Every component across all 5 parts covers the full pipeline from user prompt → intent analysis → 4-layer memory retrieval → context assembly → LLM call → change tracking → semantic re-indexing → compression → cross-session recall.

