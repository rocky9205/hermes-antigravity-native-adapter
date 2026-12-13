"""Check the ACP workspace policy fails closed on configuration drift."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


spec = importlib.util.spec_from_file_location(
    "workspace_permissions", Path(__file__).parent / "parked" / "workspace_permissions.py"
)
permissions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(permissions)


class WorkspacePermissionsTests(unittest.TestCase):
    def test_requires_acp_sandbox_arguments(self):
        args = ("acp", "--sandbox", "--add-dir", str(Path("/tmp/workspace").resolve()))
        self.assertTrue(permissions.workspace_mode_for_args(args, native_tools=True, native_cwd="/tmp/workspace"))
        self.assertFalse(permissions.workspace_mode_for_args(("acp",), native_tools=True, native_cwd="/tmp/workspace"))
        self.assertFalse(permissions.workspace_mode_for_args(args, native_tools=False, native_cwd="/tmp/workspace"))
        self.assertFalse(permissions.workspace_mode_for_args(args, native_tools=True, native_cwd="/tmp/other"))

    def test_rejects_policy_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            base = {
                "agentMode": "accept-edits",
                "enableTerminalSandbox": True,
                "toolPermission": "proceed-in-sandbox",
                "permissions": {"allow": [f"write_file({Path('/tmp/workspace').resolve()})"]},
            }
            path.write_text(json.dumps(base))
            permissions.require_workspace_settings("/tmp/workspace", path)
            for patch in (
                {"toolPermission": "always-proceed"},
                {"agentMode": "auto"},
                {"permissions": {"allow": ["command(*)"]}},
                {"allowNonWorkspaceAccess": True},
            ):
                with self.subTest(patch=patch), self.assertRaises(ValueError):
                    path.write_text(json.dumps(base | patch))
                    permissions.require_workspace_settings("/tmp/workspace", path)


if __name__ == "__main__":
    unittest.main()
