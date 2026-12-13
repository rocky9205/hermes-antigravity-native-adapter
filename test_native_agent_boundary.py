"""The native ACP agent must not receive Hermes' model-loop tools."""

import unittest
from unittest.mock import Mock

from parked.conversation import mcp_tools, session_mcp_tools
from parked.session import new_session, resume_session


class NativeAgentBoundaryTests(unittest.TestCase):
    def test_native_session_starts_and_resumes_without_hermes_mcp(self):
        conn = Mock(cwd="/tmp/workspace", supports_session_resume=True)
        conn.request.side_effect = [
            {"sessionId": "native-session"},
            {"sessionId": "native-session"},
        ]
        gate = Mock()
        new_session(conn, mcp_server=None, gate=gate, native_tools=True)
        resume_session(conn, session_id="native-session", mcp_server=None, gate=gate, native_tools=True)
        for call in conn.request.call_args_list:
            self.assertEqual(call.args[1]["mcpServers"], [])
            self.assertNotIn("eagerMcpServers", call.args[1]["_meta"]["antigravity"])

    def test_native_agent_does_not_advertise_hermes_tools(self):
        hermes_tools = [{"name": "terminal", "description": "Run a command"}]
        self.assertEqual(session_mcp_tools(hermes_tools, native_tools=True), [])
        self.assertEqual(
            session_mcp_tools(hermes_tools, native_tools=False),
            mcp_tools(hermes_tools),
        )


if __name__ == "__main__":
    unittest.main()
