# imagine-server/session/getSessionContent.go

## Point-wise Summary:

- **GetSessionChatHandler Function**: HTTP handler that retrieves chat messages for a specific session with pagination support.
- **Pagination Parameters**: Accepts cursor (message ID), direction (prev/next), and defaults to 50 messages per page.
- **Cursor-based Pagination**: Uses ID-based cursor pagination where messages are fetched based on cursor position relative to the current page.
- **Message Query**: Queries the database for messages with fields: id, role, msg, session_id, suggestions, created_at.
- **HasMore Flag**: Fetches limit+1 messages to determine if there are more messages beyond the current page.
- **Session Verification**: Validates that the session exists in the database before returning messages.
- **GitHub Integration**: Retrieves the GitHub repository URL associated with the session if it exists.
- **Response Structure**: Returns comprehensive session data including messages, assignment status, task ID, project URLs (Vercel, GitHub), title, pagination cursors, model name, and project metadata (category, target audience).

---

# imagine-server/Chat/chatsocket.go

## Point-wise Summary:

- **WebSocket Handler (WSHandler)**: Main WebSocket handler for real-time chat communication that manages the entire lifecycle of a chat session.
- **Model Processor Initialization**: Uses `sync.Once` to initialize model processors (Claude, Kimik2, GLM) only once - these are LLM providers for processing chat messages.
- **Session Context Management**: Creates a context with cancel function for each session to manage its lifecycle and enable graceful shutdown.
- **Session Registration**: Adds the session to the in-memory session map with WebSocket connection, context, and cancel function.
- **Done Channel Pattern**: Uses a done channel to coordinate cleanup between goroutines for proper resource management.
- **WebSocket Heartbeat/Ping-Pong**: Implements ping-pong heartbeat mechanism to detect client disconnection:
  - Sets read/write deadlines for connection health monitoring
  - Sends periodic PingMessage at intervals (PingPeriod)
  - PongHandler resets read deadline on pong response
- **Message Processing Loop**: Goroutine that reads from session's message channel (MsgChan) and processes messages through the LLM processor:
  - Sets extended deadlines (10 minutes) for long-running AI generation tasks
  - Checks user credits before processing
  - Calls the appropriate model processor (HandleMCPRequest)
  - Updates session activity timestamp for cleanup tracking
- **Message Reading Loop**: Main loop that reads incoming WebSocket messages, parses JSON input, validates message and model fields.
- **Stop Command Handling**: Special "stop" command that cancels the current session context and creates a new one, allowing users to interrupt long-running operations.
- **Heartbeat Command**: Special "heartbeat" command that just resets read deadline without processing.
- **Credit Checking (HasCredits)**: Function that verifies user has sufficient credits by querying the session to get user_id, then checking user's credit balance.
- **Graceful Cleanup**: Defers session removal and connection closure with a small sleep (10ms) to ensure proper cleanup order.
- **Memory Management**: Each message goes through a buffered channel (size 100 from SessionData) which helps manage backpressure when the AI processing is slower than message incoming rate.

---

# imagine-server/Chat/redis.go

## Point-wise Summary:

- **Redis Client Initialization**: Initializes a Redis client connection to an external Redis Cloud service with credentials (host, username, password).
- **Context for Redis Operations**: Uses a global context (Ctx) for Redis operations.
- **InitRedis Function**: Creates a new Redis client with connection settings and tests the connection using Ping, logs success or fatal error.
- **SaveSession Function**: Saves a session as "active" in Redis with a TTL (Time To Live) of 1 minute using the key pattern "session:" + sessionID.
- **Session TTL Management**: Sets a 1-minute TTL for session keys in Redis - this provides a short-term cache to track active sessions externally (commented out code shows there was an Expire function for updating TTL).
- **Redis as External Cache**: Redis is used as an external distributed cache to complement in-memory session tracking, useful for multi-instance deployments and persistence beyond server memory.

---

# imagine-server/utils/cache.go

## Point-wise Summary:

- **JWT Token Caching**: Implements an in-memory cache for JWT tokens (CustomClaims) to avoid repeated JWT parsing and database lookups.
- **Thread-Safe Cache**: Uses `sync.RWMutex` (cacheMux) to allow concurrent read access (RLock) and exclusive write access (Lock).
- **GetFromCache Function**: Reads from the JWT cache using a read lock - allows multiple concurrent readers.
- **SetToCache Function**: Writes token claims to the cache using a write lock - ensures exclusive access during writes.
- **Cache Structure**: Uses a simple Go map (jwtCache) with token string as key and CustomClaims pointer as value.
- **Performance Optimization**: This caching reduces latency for repeated API calls by avoiding JWT validation overhead for each request.

---

# imagine-server/models/messagetable.go

## Point-wise Summary:

- **Message Model**: GORM model for storing chat messages in the database - represents individual messages in an LLM conversation.
- **Message Fields**:
  - ID: Auto-increment primary key
  - Role: The role of the message sender (user/assistant/system) - stored as text
  - Msg: The actual message content - stored as text (can be long)
  - SessionId: Foreign key linking to the session - indexed for fast queries
  - UserId: Foreign key linking to the user - indexed for user lookups
  - ModelName: The LLM model used (e.g., Claude, GLM)
  - Suggestions: Optional field for AI-generated follow-up suggestions
  - CreatedAt: Timestamp of message creation
- **Relationships**: Has foreign key relationships with User and Session tables with CASCADE delete - when a user or session is deleted, related messages are also deleted.
- **Table Name**: Maps to "messages" table in the database.
- **Cascade Deletion**: This is important for memory management - deleting a session automatically cleans up all associated messages from the database.

---

# imagine-server/models/sessionTable.go

## Point-wise Summary:

- **Session Model**: GORM model for storing session data in the database - represents an LLM conversation session.
- **Session Fields**:
  - SessionID: Primary key (varchar 255), indexed for fast lookups
  - UserID: Foreign key to user, indexed
  - Title: AI-generated or default session title
  - ProjectURL: URL of the generated project (if any)
  - Port: Local development port
  - CreatedAt: Timestamp of session creation
  - DeployURl: Vercel deployment URL
  - LocalProjectPath: Path to local project files on server
  - ScreenshotURL: URL of project preview screenshot
  - IsAssigned: Boolean flag if session is assigned to a developer
  - TaskID: Associated task ID for developer assignment
  - DBSchemaName: Database schema name (if applicable)
  - ModelName: LLM model used (default: Claude)
  - Status: Session status (pending, etc.)
  - FailureReason: Reason for failure if any
  - TargetAudience: Target audience for the project
  - ProjectCategory: Category of the project
  - FailedStage: Stage where generation failed (if any)
- **Cascade Deletion**: Has foreign key relationship with User table with CASCADE delete - when user is deleted, all their sessions are deleted.
- **Table Name**: Maps to "sessions" table in the database.

---

# imagine-server/admin/sessionManagement.go

## Point-wise Summary:

- **GetAllSessionDataHandler Function**: Admin HTTP handler for retrieving all sessions with extensive filtering and pagination.
- **Cursor-based Pagination**: Uses time-based cursor (CreatedAt) for pagination instead of ID-based, allowing navigation through large datasets efficiently.
- **Query Filters**: Supports filtering by session_id, user_id, title, project_url, deploy_url, is_assigned, task_id, start_date, and end_date.
- **ILIKE Search**: Uses case-insensitive pattern matching for title and URL searches.
- **Limit with HasMore**: Fetches limit+1 (51) sessions to determine if there are more pages.
- **Session Duration Calculation**: Calls adminHelper.GetSesionDuration to calculate the duration of each session.
- **Duration Formatting**: Converts duration from seconds to HH:MM:SS format for display.
- **Session ID Collection**: Collects all session IDs into a slice to batch-fetch duration data (reduces database queries).
- **Response Structure**: Returns session data including session ID, user ID, project URL, deploy URL, title, assignment status, task ID, local project path, formatted duration, share chat link, and creation timestamp.
- **Share Chat Generation**: Creates shareable chat links by encrypting the session ID and appending to frontend URL.
- **Reverse Pagination Support**: Handles "prev" direction by reversing results and swapping cursor flags.

---

# imagine-server/mcp_server/unified/mcp.go

## Point-wise Summary:

- **UnifiedMCP Struct**: A unified interface for handling requests to different LLM providers (Claude, OpenAI-compatible models like GLM, Kimik2).
- **Model Provider Abstraction**: Uses a ModelProvider interface to support multiple LLM backends through a common interface.
- **HandleMCPRequest Function**: Main entry point for processing LLM chat requests:
  - Builds conversation history from previous messages using buildhistory function
  - Enhances user prompt using EnhanceUserPromptForWorkflow utility
  - Updates the last message in history with the enhanced prompt
  - Initializes separate history variables for different workflow stages (analyse, research, scopeofwork, icp, mvp)
  - Initializes separate history variables for code generation (frontend, backend) with model-specific types
  - Routes to streamResponse for actual LLM processing
- **Model-Specific Type Handling**: Dynamically creates appropriate message history types based on the LLM model (anthropic SDK types for Claude, OpenAI types for others).
- **Stream Processing**: Delegates to streamResponse function for handling streaming responses from the LLM.
- **Session Context**: Passes the session ID through the entire pipeline for conversation continuity.

---

# imagine-server/mcp_server/unified/buildHistory.go

## Point-wise Summary:

- **buildhistory Function**: Retrieves and builds conversation history from the database for a given session.
- **Database Query**: Queries the messages table for all messages belonging to a specific session ID, ordered by creation time ascending (chronological order).
- **Message Retrieval**: Fetches all previous messages in the conversation from the database.
- **History Construction**: Converts database message records into Anthropic SDK message format (MessageParam):
  - Creates TextBlock for each message content
  - Maps "user" role to NewUserMessage
  - Maps "ai" role to NewAssistantMessage
- **Prompt Appending**: Appends the current user prompt as the last message in the history.
- **Return Value**: Returns the complete conversation history as a slice of MessageParam for sending to the LLM.
- **Memory Considerations**: Loads all messages from the database into memory - for very long conversations, this could consume significant memory. Consider implementing message windowing/token limits for production use.
- **Error Handling**: Returns database errors if message retrieval fails.

---

# imagine-server/mcp_server/unified/stream.go

## Point-wise Summary:

- **streamResponse Function**: Core function that handles streaming LLM responses to the client via WebSocket, managing the entire conversation lifecycle with the AI.
- **Anthropic Client Initialization**: Creates an Anthropic SDK client with API key from environment configuration.
- **Input Token Billing**: Calls ReduceUserBalanceForInput to deduct credits for input tokens before processing.
- **Deferred Cleanup**: Uses recover() and defer to ensure WebSocket connection is closed even if panics occur.
- **Tool Definitions**: Defines multiple MCP tools (analyse_user_idea, research_user_idea, scopeofwork_user_idea, icp_user_idea, mvp_features_idea, frontend_code_generator, generate_backend_code, task_maker, update_prd, update_task) that the LLM can invoke.
- **System Prompt Loading**: Loads system prompt from mcpSystemPrompt.txt file for configuring AI behavior.
- **Ephemeral Caching**: Uses Anthropic's CacheControlEphemeralParam to optimize token usage for system prompts.
- **Streaming Loop**: Main loop that continuously sends messages to the LLM and processes responses:
  - Sends "Starting generation" event to client
  - Creates a streaming message request with history, system prompt, and tools
  - Accumulates events from the stream
- **Event Processing**: Handles different Anthropic event types:
  - ContentBlockStartEvent: Logs tool usage, updates session status, sends tool start event to client
  - ContentBlockDeltaEvent: Accumulates text deltas, parses for suggestions tag, sends text to client
- **Suggestions Parsing**: Extracts <suggestions>...</suggestions> tags from AI response and sends them separately to the client.
- **Tool Execution**: When the LLM calls a tool:
  - Processes the tool use via processToolUse function
  - Creates tool result blocks with the tool's output
  - Sends tool response events to the client
  - Appends tool results to conversation history for the next iteration
- **History Management**: Appends AI messages and tool results to the history slice for conversation continuity across multiple LLM turns.
- **Conversation Loop**: Continues until no more tool calls are needed (len(toolResults) == 0).
- **Output Token Billing**: After successful processing, deducts credits for output tokens via ReduceUserBalanceForOutput.
- **Transaction Logging**: Logs user and assistant messages to the database via jobs.LogUserTransaction and jobs.LogAssistantMessage.
- **Session Status Update**: Updates session status to "completed" on successful generation.
- **saveConversation Function**: Saves partial conversation if an error occurs during streaming, ensuring credit deduction and message persistence even on failure.
- **Memory Management**: The conversation history grows with each turn - the *history slice is passed by reference and appended to throughout the conversation, which allows for context maintenance but could grow large for long conversations.

---

# imagine-server/utils/jwt.go

## Point-wise Summary:

- **JWTUser Struct**: Defines the user data structure stored in JWT tokens (ID, email, user type, name, verification status, plan ID, country, impersonation info).
- **CustomClaims Struct**: Extends jwt.RegisteredClaims with custom JWTUser data for storing user information in JWT tokens.
- **GenerateJWT Function**: Creates a standard JWT token with 24-hour expiration for regular user authentication.
- **GenerateImpersonationJWT Function**: Creates a special JWT token with 1-hour expiration when an admin impersonates a user, includes the admin ID in the token.
- **GenerateRefreshToken Function**: Creates a refresh token with 7-day expiration for long-term session maintenance.
- **ParseAndCacheJWT Function**: Parses JWT tokens and caches the claims:
  - First checks the in-memory cache (GetFromCache) to avoid repeated parsing
  - If not in cache, parses the JWT using jwt.ParseWithClaims
  - Validates the token signature using the JWT secret from environment
  - On successful validation, caches the claims (SetToCache) for subsequent requests
  - Returns cached or freshly parsed CustomClaims
- **Token Caching**: This is a key memory management technique - parsed JWT claims are cached in memory to avoid repeated parsing and database lookups for each API request.
- **Cache Invalidation**: The cache doesn't have explicit expiration (tokens are cached indefinitely until the server restarts) - relies on JWT expiration for validity.

---

# imagine-server/Chat/socket.go

## Point-wise Summary:

- **Global Client Map**: Maintains a global map (clients) of userID to WebSocket connections for real-time messaging between developers, support, and users.
- **Thread-Safe Client Management**: Uses mutex (clientsMu) to protect concurrent access to the clients map.
- **UnifiedSocketHandler Function**: Handles WebSocket connections for both developer and support chat types:
  - Upgrades HTTP to WebSocket connection
  - Stores connection in clients map with userID as key
  - Removes connection from map on disconnect (deferred cleanup)
  - Routes messages based on chat type (developer/support)
- **Developer Chat Handling**: Parses ChatMessage model, sets sender ID and role, delivers via DeveloperMessageSend.
- **Support Chat Handling**: Parses SupportMessageRequest with different message types (SupportMessage, UserSupportInfo), delivers via appropriate functions.
- **DeveloperMessageSend Function**: Saves chat message to database, attempts to deliver via WebSocket if receiver is connected, otherwise increments unread count in database.
- **SupportMessageSend Function**: Saves support message to database, delivers via WebSocket if online, otherwise increments unread count in support session.
- **UserSupportInfoSend Function**: Sends user information to support staff via WebSocket (doesn't persist to database).
- **DeliverMessage Function**: Routes messages to appropriate handler based on provider type (developer/support).
- **SupportNewSessionNotify Function**: Notifies support staff about new support sessions via WebSocket if connected.
- **Unread Count Management**: When recipient is offline, increments unread count in database (assigner_unread_count or assignee_unread_count for developer chat, user_unread_count or support_unread_count for support).
- **Connection Tracking**: The clients map serves as an in-memory registry of online users for real-time message delivery.

---

# imagine-server/session/sessionManagement.go

## Point-wise Summary:

- **Session Structure**: Defines a Session struct with ID and Expiry time for tracking session lifecycle.
- **SessionHeap Implementation**: Uses a min-heap data structure (container/heap) to efficiently manage sessions sorted by expiry time - the session with the earliest expiry will be at the top for cleanup.
- **Session Activity Tracking**: Maintains a `sessionLastSeen` map to track when each session was last active, and uses a heap to store session expiry times for efficient cleanup.
- **UpdateSessionActivity Function**: Updates a session's activity by setting its expiry to 1 hour from now and pushing it onto the session heap for tracking.
- **StartSessionCleaner Function**: Launches a background goroutine that runs continuously to clean up expired sessions:
  - It sleeps until the next session expiry time if any exist in the heap
  - Pops expired sessions from the heap and removes them from the session map
  - Cleans up associated project directories from the filesystem using `utils.GetProjectPath`
  - Logs both successful cleanup and any errors during directory removal
- **Thread Safety**: Uses mutex (mu) to protect shared data structures (sessionLastSeen map and sessionHeap) from concurrent access.
- **One-time Initialization**: Uses `sync.Once` to ensure the cleaner goroutine is only started once.

---

# imagine-server/middleware/auth.go

## Point-wise Summary:

- **AuthorizeRoles Function**: Middleware factory that creates role-based authorization middleware.
- **JWT Parsing**: Extracts Bearer token from Authorization header and uses utils.ParseAndCacheJWT to parse and cache token claims.
- **Role Authorization**: Checks if the user's role is in the allowedRoles slice using slices.Contains.
- **Context Injection**: Injects parsed JWT claims into request context with UserContextKey for downstream handlers.
- **Memory Management**: Leverages JWT caching in ParseAndCacheJWT to avoid repeated token parsing for the same token within a request cycle.

---

# imagine-server/handlers/sessiontransactionlog.go

## Point-wise Summary:

- **SessionTransactionLog Handler**: HTTP handler that retrieves transaction history (messages with token usage and credits) for a specific session.
- **Query Parameters**: Expects session_id as a query parameter.
- **Database Query**: Queries the messages table directly using raw SQL with Select for specific fields (role, msg, token, credits_deducted).
- **Ordering**: Returns messages ordered by created_at ASC (chronological).
- **Response**: Returns ChatTransactionHistory view struct with transaction details including role, message content, tokens used, and credits deducted.

---

# imagine-server/utils/session_status.go

## Point-wise Summary:

- **UpdateSessionStatus Function**: Updates the status of a session in the database and optionally notifies the client via WebSocket.
- **Database Update**: Updates the "status" field of the session record.
- **Socket Notification**: If WebSocket connection is provided, sends a status change event to the client.
- **UpdateSessionFailed Function**: Marks a session as failed with failed_stage and failure_reason in a single database update.
- **Failure Notification**: Sends failure status event to client via WebSocket if connection is available.
- **Error Logging**: Logs database update errors without failing the request.
