#!/usr/bin/env python3
"""Add the Tactical RMM and RustDesk roles to a checkout of saltyorg/Sandbox.

Usage: add-to-sandbox.py /opt/sandbox

Copies the roles and registers them the way Sandbox expects it: the apps between
"# Apps Start" and "# Apps End", and their parts under "# No CI" with the tag never.
"""

import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MAINS = ("rustdesk", "tactical_rmm")


def insert_sorted(lines, start, end, key_pattern, name, new):
    """Insert new before the first entry between start and end that sorts after name."""
    position = end
    for index in range(start, end):
        match = re.match(key_pattern, lines[index])
        if match and match.group(1) > name:
            position = index
            break
    lines[position:position] = new


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sandbox = Path(sys.argv[1]).resolve()
    playbook = sandbox / "sandbox.yml"
    if not playbook.is_file():
        sys.exit(f"{sandbox} is not a Sandbox checkout")

    roles = sorted(path.name for path in (REPO / "roles").iterdir())
    for role in roles:
        target = sandbox / "roles" / role
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(REPO / "roles" / role, target)
        for source in target.rglob("*.yml"):
            text = source.read_text(encoding="utf-8")
            text = re.sub(
                r"^# Title:         (?!Sandbox)(.*?) *#$",
                lambda m: f"# Title:         Sandbox: {m.group(1)}".ljust(73) + "#",
                text,
                flags=re.M,
            )
            text = re.sub(
                r"^# URL:.*$",
                "# URL:           https://github.com/saltyorg/Sandbox".ljust(73) + "#",
                text,
                flags=re.M,
            )
            source.write_text(text, encoding="utf-8", newline="\n")

    names = "|".join(roles)
    parts = [role for role in roles if role not in MAINS]

    entry = r" *- \{ role: (\w+),"
    lines = playbook.read_text(encoding="utf-8").splitlines()
    lines = [line for line in lines if not re.match(rf" *- \{{ role: ({names}),", line)]
    for role in MAINS:
        start = next(i for i, line in enumerate(lines) if "# Apps Start" in line)
        end = next(i for i, line in enumerate(lines) if "# Apps End" in line)
        tag = role.replace("_", "-")
        insert_sorted(lines, start + 1, end, entry, role, [f"    - {{ role: {role}, tags: ['{tag}'] }}"])
    for role in parts:
        start = next(i for i, line in enumerate(lines) if "# No CI" in line)
        insert_sorted(lines, start + 1, len(lines), entry, role, [f"    - {{ role: {role}, tags: ['never'] }}"])
    playbook.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    matrix = sandbox / ".github" / "ci-role-matrix.yml"
    text = matrix.read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if not re.match(rf' *- "({names})"$', line)]
    start = lines.index("ignored_roles:")
    for role in parts:
        insert_sorted(lines, start + 1, len(lines), r' *- "(\w+)"', role, [f'  - "{role}"'])
    matrix.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    case = sandbox / ".github" / "conformance" / "defaults.yml"
    text = case.read_text(encoding="utf-8")
    text = re.sub(rf"^  ({names}):\n(?:    .*\n)+", "", text, flags=re.M)
    lines = text.splitlines()
    start = lines.index("expect:")
    for role in roles:
        name = role.replace("_", "-")
        location = f"/opt/{name}" if role in MAINS else ""
        insert_sorted(lines, start + 1, len(lines), r"  (\w+):$", role,
                      [f"  {role}:", "    instances:", f'      {name}: "{location}"'])
    case.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"Added {len(roles)} roles to {sandbox}")


if __name__ == "__main__":
    main()
