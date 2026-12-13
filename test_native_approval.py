"""Focused tests for one-shot ACP native permission decisions."""

import importlib
import sys
import types
import unittest
from pathlib import Path


def load_bridge():
    root = Path(__file__).parent
    package = types.ModuleType("native_adapter")
    package.__path__ = [str(root)]
    sys.modules["native_adapter"] = package
    module = importlib.import_module("native_adapter.parked.native_approval")
    module.get_runtime_session_env = lambda: ("session", "group-session")
    return module


def load_gate():
    load_bridge()
    acp = types.ModuleType('native_adapter.parked.acp_connection')
    acp.CANCELLED_OUTCOME = {'outcome': {'outcome': 'cancelled'}}
    sys.modules[acp.__name__] = acp
    mcp = types.ModuleType('native_adapter.parked.parked_mcp')
    mcp.signature_key = lambda name, args: b'test'
    sys.modules[mcp.__name__] = mcp
    sys.modules.pop('native_adapter.parked.permission', None)
    return importlib.import_module('native_adapter.parked.permission').PermissionGate


class NativeApprovalTests(unittest.TestCase):
    def setUp(self):
        self.bridge = load_bridge()
        self.gate = types.ModuleType("approval.gate")
        self.wait = types.ModuleType("approval.gateway_wait")
        self.gate._gateway_notify_cb = lambda key: object()
        self.decisions = []

        def decide(*args, **kwargs):
            self.decisions.append((args, kwargs))
            return {"resolved": True, "choice": "once"}

        self.wait._await_gateway_decision = decide
        sys.modules["approval"] = types.ModuleType("approval")
        sys.modules["approval.gate"] = self.gate
        sys.modules["approval.gateway_wait"] = self.wait

    def request(self):
        return {
            "toolCall": {
                "toolCallId": "call-1",
                "title": "run_command",
                "rawInput": {"command": "pwd"},
            },
            "options": [
                {"kind": "allow_once", "optionId": "yes"},
                {"kind": "reject_once", "optionId": "no"},
            ],
        }

    def test_approves_only_exact_one_time_choice(self):
        approve = self.bridge.make_native_approval()
        self.assertTrue(approve(self.request()))
        data = self.decisions[0][0][2]
        self.assertFalse(data["allow_permanent"])
        self.assertFalse(data["allow_session"])
        self.assertIn("pwd", data["command"])
        self.wait._await_gateway_decision = lambda *a, **kw: {"resolved": True, "choice": "always"}
        self.assertFalse(approve(self.request()))

    def test_denies_missing_ui_or_malformed_request(self):
        approve = self.bridge.make_native_approval()
        self.gate._gateway_notify_cb = lambda key: None
        self.assertFalse(approve(self.request()))
        self.assertEqual(self.decisions, [])
        request = self.request()
        request["toolCall"].pop("rawInput")
        self.assertFalse(approve(request))

    def test_denies_timeout_and_oversize(self):
        approve = self.bridge.make_native_approval()
        self.wait._await_gateway_decision = lambda *a, **kw: {"resolved": False, "choice": None}
        self.assertFalse(approve(self.request()))
        request = self.request()
        request["toolCall"]["rawInput"] = {"command": "x" * 12001}
        self.assertFalse(approve(request))

    def test_native_allow_once_does_not_require_mcp_metadata(self):
        gate = load_gate()('hermes-mcp', {'tool'}, native_approval=lambda request: True)
        self.assertEqual(
            gate.decide(self.request()),
            {'outcome': {'outcome': 'selected', 'optionId': 'yes'}},
        )
        denied = load_gate()('hermes-mcp', {'tool'}, native_approval=lambda request: False)
        self.assertEqual(
            denied.decide(self.request()),
            {'outcome': {'outcome': 'selected', 'optionId': 'no'}},
        )


if __name__ == "__main__":
    unittest.main()
