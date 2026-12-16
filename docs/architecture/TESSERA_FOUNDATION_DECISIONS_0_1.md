# Tessera Foundation Decisions v0.1

| ID | Decision | Rationale / constraint |
|---|---|---|
| TFD-001 | Project folder is the portable unit | Inspectable, versionable and transferable |
| TFD-002 | Do not mandate database-free runtime | Existing Tessera has SQLite-backed prototypes; portable format and runtime persistence differ |
| TFD-003 | Agent is a proposal client | No agent authority over revisions, policy or evidence |
| TFD-004 | Central MCP gateway for governed operations | Consistent admission, permissions and provenance |
| TFD-005 | Plugin capabilities do not grant permissions | Project policy controls authorization |
| TFD-006 | CAL remains independent | Avoid duplicate assurance logic and circular trust |
| TFD-007 | Execution, verification and approval are separate | Clear provenance and accountability |
| TFD-008 | Unknown external outcome is not success | Prevent unsafe duplicate execution |
| TFD-009 | CLI and vertical slice precede rich UI | Solo-developer scope control |
| TFD-010 | Dify/LangGraph are optional adapters | Framework-independent core and project format |
| TFD-011 | Hashes identify content; signatures authenticate statements | Avoid overstating hash-chain guarantees |
| TFD-012 | Conservative invalidation is default | Stale evidence must not be silently reused |

## Deferred
Public plugin SDK stability; exact CAL field mapping for each supported release; signed checkpoints/external anchoring; platform-specific OS sandbox; multi-user/hosted deployment; visual editor/desktop shell/marketplace; and any full file-only replacement of existing SQLite prototypes.
