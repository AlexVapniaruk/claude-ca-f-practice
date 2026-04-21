import os
import time
import anthropic
from dotenv import load_dotenv

load_dotenv()

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

# ---------------------------------------------------------------------------
# Part A — Non-Interactive CI Mode
#
# Claude Code in CI must use -p (--print) or it hangs waiting for user input.
#
# Flag              Effect
# -p / --print      Non-interactive: process prompt, write to stdout, exit
# --output-format   json | text | stream-json
# CLAUDE_HEADLESS   Alternative env-var to enable non-interactive mode
# < /dev/null       Pipe empty stdin (belt-and-suspenders)
#
# The correct CI command pattern:
#   claude -p --output-format json \
#     "Review this diff. Check for: missing error handling, undefined vars,
#      security issues, functions >50 lines.
#      For each issue: file, line, severity (high/medium/low), description, fix.
#      Diff:\n${DIFF}"
#
# This script replicates that pattern via the Python SDK so it can be called
# from a CI step without the Claude Code CLI installed.
# ---------------------------------------------------------------------------

CI_REVIEW_SCHEMA = {
    'type': 'object',
    'properties': {
        'issues': {
            'type': 'array',
            'items': {
                'type': 'object',
                'properties': {
                    'file':        {'type': 'string'},
                    'line':        {'type': ['integer', 'null']},
                    'severity':    {'type': 'string', 'enum': ['high', 'medium', 'low']},
                    'category':    {'type': 'string',
                                   'enum': ['error_handling', 'undefined_variable',
                                            'security', 'function_length', 'other']},
                    'description': {'type': 'string'},
                    'fix':         {'type': 'string'},
                },
                'required': ['file', 'severity', 'category', 'description', 'fix']
            }
        },
        'summary': {'type': 'string'},
        'passed':  {'type': 'boolean'},
    },
    'required': ['issues', 'summary', 'passed']
}


def ci_review(diff: str) -> dict:
    """Run a structured code review — equivalent to the -p --output-format json CI command."""
    response = client.messages.create(
        model='claude-haiku-4-5-20251001',
        max_tokens=1024,
        tools=[{
            'name': 'code_review',
            'description': 'Structured code review result for CI pipeline.',
            'input_schema': CI_REVIEW_SCHEMA,
        }],
        tool_choice={'type': 'tool', 'name': 'code_review'},
        messages=[{
            'role': 'user',
            'content': (
                'Review this code diff. Check for: missing error handling, '
                'undefined variables, security vulnerabilities, functions over 50 lines. '
                'Set passed=true only if there are no high-severity issues.\n\n'
                f'Diff:\n{diff}'
            )
        }]
    )
    block = next(b for b in response.content if b.type == 'tool_use')
    return block.input


# ---------------------------------------------------------------------------
# Part B — Batch API
#
# Use batch when:                      Use synchronous when:
# ≥10 independent requests             <10 requests or result needed immediately
# Cost matters (50% cheaper)          User is waiting for response
# Latency tolerance >1 min            Latency must be <30 s
# Nightly jobs, bulk eval, ETL        Interactive chat, real-time CI gate
#
# Batch lifecycle: create → poll until ended → retrieve results
# ---------------------------------------------------------------------------

SAMPLE_DIFFS = {
    'auth.py': """\
-def login(user, pwd):
-    db.query(f"SELECT * FROM users WHERE pwd='{pwd}'")
+def login(user, pwd):
+    db.query("SELECT * FROM users WHERE pwd=?", (pwd,))
""",
    'utils.py': """\
+def process(data):
+    result = data['value']
+    return result
""",
    'api.py': """\
+def handle_request(req):
+    resp = requests.get(req.url)
+    return resp.json()
""",
}


def run_batch_review(diffs: dict) -> list:
    """
    Submit all diffs as a single batch request — 50% cheaper, processed async.
    Returns list of (filename, review_result) tuples.
    """
    requests_list = [
        {
            'custom_id': filename.replace('.', '_'),
            'params': {
                'model': 'claude-haiku-4-5-20251001',
                'max_tokens': 512,
                'tools': [{
                    'name': 'code_review',
                    'description': 'Structured code review result for CI pipeline.',
                    'input_schema': CI_REVIEW_SCHEMA,
                }],
                'tool_choice': {'type': 'tool', 'name': 'code_review'},
                'messages': [{
                    'role': 'user',
                    'content': (
                        f'Review this diff for {filename}. Check for: missing error handling, '
                        'undefined variables, security vulnerabilities, functions over 50 lines. '
                        f'Diff:\n{diff}'
                    )
                }]
            }
        }
        for filename, diff in diffs.items()
    ]

    batch = client.messages.batches.create(requests=requests_list)
    print(f'Batch created: {batch.id}  status={batch.processing_status}')

    # Poll until complete
    while batch.processing_status == 'in_progress':
        time.sleep(5)
        batch = client.messages.batches.retrieve(batch.id)
        print(f'  polling... status={batch.processing_status}')

    results = []
    for result in client.messages.batches.results(batch.id):
        filename = result.custom_id
        if result.result.type == 'succeeded':
            content = result.result.message.content
            block = next(b for b in content if b.type == 'tool_use')
            results.append((filename, block.input))
        else:
            results.append((filename, {'error': result.result.type}))
    return results


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    print('=== Part A: CI Review (synchronous) ===')
    sample_diff = SAMPLE_DIFFS['auth.py']
    review = ci_review(sample_diff)
    print(f'Passed: {review["passed"]}')
    print(f'Summary: {review["summary"]}')
    for issue in review['issues']:
        print(f'  [{issue["severity"].upper()}] {issue["category"]}: {issue["description"]}')
        print(f'    Fix: {issue["fix"]}')

    print()
    print('=== Part B: Batch Review (async, 50% cheaper) ===')
    # Batch makes sense here: 3 independent files, no user waiting
    results = run_batch_review(SAMPLE_DIFFS)
    for filename, review in results:
        if 'error' in review:
            print(f'{filename}: ERROR — {review["error"]}')
        else:
            status = 'PASS' if review['passed'] else 'FAIL'
            print(f'{filename} [{status}]: {review["summary"]}')
            for issue in review.get('issues', []):
                print(f'  [{issue["severity"].upper()}] {issue["description"]}')
