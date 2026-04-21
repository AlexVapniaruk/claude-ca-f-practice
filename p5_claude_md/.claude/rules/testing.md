---
paths:
  - "tests/**/*.py"
  - "**/*_test.py"
---

# Testing Conventions

Use pytest fixtures for shared setup — not class-based setUp.
Mock external HTTP calls with responses library.
Test naming: test_<function>_<scenario> e.g. test_get_user_not_found.

What to test:
- Happy path
- Not found / empty results
- Invalid inputs
- External service failures
