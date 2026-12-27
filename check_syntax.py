import ast
from pathlib import Path

root = Path(__file__).resolve().parent
targets: list[Path] = []
for server_dir in sorted((root / "mcp_servers").iterdir()):
    server_file = server_dir / "server.py"
    if server_file.is_file():
        targets.append(server_file)

for folder in ("agents", "tests"):
    folder_path = root / folder
    if folder_path.is_dir():
        targets.extend(sorted(folder_path.glob("*.py")))

run_agent = root / "run_agent.py"
if run_agent.is_file():
    targets.append(run_agent)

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
