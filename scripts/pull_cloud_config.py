"""Write the Cloud Run service's runtime configuration to a local, git-ignored file for reference.

    uv run python scripts/pull_cloud_config.py [--project ID] [--region R] [--service NAME] [--out PATH]

Needs gcloud, signed in with access to the project. The project defaults to the repository variable
FZULG_GCP_PROJECT (read with the gh CLI). Secret values are never downloaded; the file only names the
Secret Manager secret each one comes from. The file is a snapshot: change the configuration on
Cloud Run (see docs/HOSTING.md), then pull again.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(*cmd: str) -> str:
    """Run a CLI command and return its stdout; exit with its stderr if it fails.

    Args:
        *cmd: Program and arguments, e.g. ``"gh", "variable", "get", "NAME"``.
    """
    exe = shutil.which(cmd[0])  # resolves gcloud.cmd / gh.exe on Windows
    if exe is None:
        sys.exit(f"{cmd[0]} not found on PATH")
    result = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"{' '.join(cmd[:3])} failed:\n{result.stderr.strip()}")
    return result.stdout.strip()


def main() -> None:
    """Parse the arguments, read the service description and write the snapshot file."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", help="GCP project (default: repo variable FZULG_GCP_PROJECT)")
    parser.add_argument("--region", default="europe-west1")
    parser.add_argument("--service", default="fzulg-demo")
    parser.add_argument("--out", type=Path, default=ROOT / ".env.cloudrun")
    args = parser.parse_args()

    project = args.project or run("gh", "variable", "get", "FZULG_GCP_PROJECT")
    service = json.loads(
        run("gcloud", "run", "services", "describe", args.service,
            "--project", project, "--region", args.region, "--format=json")
    )
    container = service["spec"]["template"]["spec"]["containers"][0]
    revision = service.get("status", {}).get("latestReadyRevisionName", "unknown")
    pulled = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    lines = [
        f"# Runtime config of Cloud Run service {args.service} ({project}, {args.region})",
        f"# Revision {revision}, pulled {pulled}. Read-only snapshot: edit on Cloud Run, then pull again.",
        "",
    ]
    for env in container.get("env", []):
        name = env["name"]
        if "value" in env:
            if name == "FZULG_ALLOWED_EMAILS":
                lines += [f"#   {e.strip()}" for e in env["value"].split(",") if e.strip()]
            lines.append(f"{name}='{env['value']}'")
        else:
            ref = env.get("valueFrom", {}).get("secretKeyRef", {})
            lines.append(f"# {name}: secret {ref.get('name')} (version {ref.get('key')}), value not downloaded")

    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {args.out} (revision {revision})")


if __name__ == "__main__":
    main()
