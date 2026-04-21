---
context: fork
allowed-tools:
  - Read
  - Glob
  - Grep
argument-hint: "<directory or package name to summarise>"
---

# Codebase Summariser

Explore $ARGUMENTS and produce a concise summary.

Steps:
1. Glob to find all source files
2. Grep to identify main entry points and public exports
3. Read the 3-5 most important files
4. Return: purpose, key files, main dependencies, architecture notes

Do NOT return raw file contents. Return a structured summary only.

Note: context: fork means this runs in isolation.
The verbose exploration output will NOT appear in the main conversation.
