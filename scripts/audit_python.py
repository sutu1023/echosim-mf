"""Audit the complete locked production set in an isolated temporary directory."""
import subprocess
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix="echosim-mf-audit-") as temp:
    requirements = Path(temp) / "requirements.txt"
    subprocess.run(["uv", "export", "--frozen", "--no-dev", "--no-emit-project", "--no-hashes", "--quiet",
                    "--format", "requirements-txt", "--output-file", str(requirements)], check=True)
    subprocess.run(["uv", "run", "--frozen", "pip-audit", "--no-deps", "--disable-pip",
                    "-r", str(requirements)], check=True)
