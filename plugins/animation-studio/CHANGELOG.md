# animation-studio

## 0.1.0

First release.

- `kit/` (portable): skill `animation-studio:story-film` with five reference files, and
  MCP servers `fal` (Streamable HTTP, OAuth) and `blender` (`uvx blender-mcp`, gated on
  Blender being installed, `untrusted`).
- `guard/` (native): `pre_llm_call` skill nudge, `pre_tool_call` video-request lint and
  spend approval, `post_tool_call` generation ledger. Settings: `nudge`, `lint`,
  `approve_spend`.
- Tests for the hook logic and the package structure.
