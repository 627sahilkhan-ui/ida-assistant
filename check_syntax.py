import ast
from pathlib import Path

root = Path(__file__).resolve().parent
targets: list[Path] = []
for server_dir in sorted((root / "mcp_servers").iterdir()):
    server_file = server_dir / "server.py"
    if server_file.is_file():
        targets.append(server_file)

for folder in ("agents", "langgraph_workflow", "tools", "tests"):
    folder_path = root / folder
    if folder_path.is_dir():
        targets.extend(sorted(folder_path.glob("*.py")))

for entrypoint in ("run_agent.py", "main.py", "demo.py"):
    ep_path = root / entrypoint
    if ep_path.is_file():
        targets.append(ep_path)

failed = 0
for py_file in targets:
    try:
        ast.parse(py_file.read_text(encoding="utf-8"))
        print(f"OK: {py_file.relative_to(root)}")
    except SyntaxError as exc:
        failed += 1
        print(f"FAIL: {py_file.relative_to(root)} — {exc}")

if failed:
    raise SystemExit(1)
