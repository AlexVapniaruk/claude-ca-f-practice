# Code Review

Review the changes in $ARGUMENTS against team standards.

Check for:
- Missing type hints on functions
- Bare except: clauses
- Missing tests for changed business logic
- API responses not matching the standard format

Report format:
- File and line number
- What is wrong
- How to fix it (be specific)

Skip: style nitpicks, minor naming differences, already-flagged patterns.
