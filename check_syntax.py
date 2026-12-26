import ast
from pathlib import Path

root = Path(__file__).resolve().parent
for server_dir in sorted((root / "mcp_servers").iterdir()):
    server_file = server_dir / "server.py"
    if server_file.is_file():
        try:
            ast.parse(server_file.read_text(encoding="utf-8"))
            print(f"OK: {server_file.relative_to(root)}")
        except SyntaxError as exc:
            print(f"FAIL: {server_file.relative_to(root)} — {exc}")
