# Dedicated Hermes runtime for Antigravity ACP

## Goal

Give a Hermes profile backed by the official `agy acp` process the same turn
ownership model as Hermes' Codex app-server runtime: one native agent session
per Hermes conversation, native tool execution, progress events, request-bound
approval, and a sandbox chosen by Antigravity. This is a Hermes core change;
the model-provider plugin alone cannot install a new turn dispatcher.

## Current state

The optional native mode in this repository runs the official ACP agent and
returns its completed turn to Hermes. It no longer advertises Hermes tools or
starts a Hermes MCP endpoint in that mode. It still enters Hermes through a
`kind: model-provider` profile and uses a private Hermes gateway approval
function. The legacy Parked-MCP mode remains available for existing users and
must not be silently selected for a native-agent profile.

## Core integration points

1. Add an explicit `antigravity_acp` runtime selection in Hermes' config and
   runtime resolver. Do not reuse `codex_app_server` or `codex_responses`.
2. Dispatch a complete turn before the generic model/tool loop in
   `agent/conversation_loop.py`, as `codex_app_server` currently does. The
   adapter receives the session identity, current user input, stream callback,
   cancellation token, model choice, and workspace. It returns a final Hermes
   turn result; native ACP tools never become Hermes `tool_calls`.
3. Move the ACP connection, session lifecycle, model selection, stream
   projection, and cancellation code behind this runtime. Persist the ACP
   session id against the Hermes conversation id for resume after a gateway
   restart. Bind group and direct conversations to separate identities.
4. Add a public Hermes host-approval request surface for an external runtime.
   It must preserve the ACP request id, tool title and full arguments, expose
   only a one-time decision, enforce the host timeout, redact display text,
   and deny on missing session or transport. The existing
   `register_approval_transport` is only a presenter for approvals that Hermes
   has already created and cannot originate these requests.
5. Configure and verify `agy acp --sandbox --add-dir <workspace>` separately
   from Codex sandbox profiles. Workspace edits and sandboxed commands follow
   Antigravity's own policy; out-of-bound actions require host approval.
6. Route the same runtime through both a direct Hermes session and a group
   member profile. Keep display, conversation storage, and model picker in
   Hermes, while Antigravity owns its coding tool loop.

## Acceptance checks

- Direct and group conversations each resume their own ACP session; no
  cross-conversation history or tool result is visible.
- Model selection changes the ACP session's model for the next turn.
- A workspace edit and sandboxed command succeed under the configured policy.
- An out-of-workspace write requests one-time approval; denial leaves the
  target untouched, and a missing approval channel also denies.
- Restarting the gateway resumes a completed ACP session without replaying
  or duplicating a tool action.
- Cancelling a turn stops the ACP prompt and does not leave a live tool call.
- In the native runtime no Hermes tool schema, loopback MCP server, or
  Hermes `tool_calls` is provided to the Antigravity agent.

The local plugin's native mode is an intermediate compatibility path until
these Hermes core changes are implemented and tested.
