---
paths:
  - "**/*.py"
---

# Python file rules
# Visible to: all team members
# Loads ONLY when Claude is working on .py files (matched via paths frontmatter)

- Always add type hints to function signatures
- Use f-strings, not .format() or %
- Prefer `pathlib.Path` over `os.path`
