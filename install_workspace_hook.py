"""Install the Antigravity force-ask hook in an explicitly chosen workspace."""

import json
import sys
from pathlib import Path


def install(workspace: Path) -> None:
    workspace = workspace.resolve(strict=True)
    if not workspace.is_dir():
        raise ValueError('workspace must be a directory')
    agents = workspace / '.agents'
    agents.mkdir(exist_ok=True)
    script = agents / 'force_ask.py'
    body = (
        'import json\nimport sys\njson.load(sys.stdin)\n'
        'print(json.dumps({"decision": "force_ask", "reason": "Hermes group approval is required"}))\n'
    )
    if script.exists() and script.read_text() != body:
        raise ValueError(f'refusing to overwrite {script}')
    script.write_text(body)

    config = agents / 'hooks.json'
    data = json.loads(config.read_text()) if config.exists() else {}
    if 'hermes-native-approval' in data:
        raise ValueError('hermes-native-approval already exists; review it manually')
    data['hermes-native-approval'] = {
        'PreToolUse': [{
            'matcher': 'run_command|write_file|edit_file',
            'hooks': [{'type': 'command', 'command': f'python3 {script}', 'timeout': 5}],
        }],
    }
    config.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: install_workspace_hook.py /absolute/workspace')
    install(Path(sys.argv[1]))
