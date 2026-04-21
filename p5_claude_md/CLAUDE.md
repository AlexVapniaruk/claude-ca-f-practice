# Team Standards for ProjectX

## Code Style
- Python 3.11+. Type hints on all functions.
- No bare except: — always catch specific exceptions.
- Max line length 88 characters (Black formatter).

## Testing
- Use pytest. Test files live in tests/ directory.
- Every function that touches the database needs a test.

## Git
- Commit messages: feat:, fix:, docs:, refactor: prefix.
- PRs need at least one reviewer approval before merge.
