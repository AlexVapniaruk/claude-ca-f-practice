import os
import random
import anthropic
from dotenv import load_dotenv

load_dotenv()

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

# ---------------------------------------------------------------------------
# Part A — Structured MCP Error Responses
#
# Error Category  | When to use
# transient       | Timeout, temporary service outage, rate limit
# validation      | Invalid input format, missing required field
# business        | Policy violation, return window expired, quota exceeded
# permission      | Authentication failure, access denied
#
# Key rule: empty result (found nothing) is NOT an error.
#           timeout (could not even check) IS an error.
# ---------------------------------------------------------------------------

def search_orders(customer_id: int, query: str) -> dict:
    scenario = random.choice([
        'success_with_results', 'success_empty',
        'timeout', 'auth_failure', 'invalid_input'
    ])

    if scenario == 'success_with_results':
        return {
            'isError': False,
            'orders': [{'id': 'ORD-1'}, {'id': 'ORD-2'}]
        }

    if scenario == 'success_empty':
        # Query ran fine — customer just has no matching orders
        return {
            'isError': False,
            'orders': []
        }

    if scenario == 'timeout':
        return {
            'isError': True,
            'errorCategory': 'transient',
            'isRetryable': True,
            'message': 'Order service timed out — the request may succeed if retried',
            'attempted_query': query
        }

    if scenario == 'auth_failure':
        return {
            'isError': True,
            'errorCategory': 'permission',
            'isRetryable': False,
            'message': 'Authentication failed — check API credentials before retrying'
        }

    if scenario == 'invalid_input':
        return {
            'isError': True,
            'errorCategory': 'validation',
            'isRetryable': False,
            'message': f'Invalid customer_id "{customer_id}" — must be a positive integer'
        }


# ---------------------------------------------------------------------------
# Part B — Escalation decision: autonomous vs human
#
# Escalate when:  irreversible action, ambiguous intent, policy boundary,
#                 repeated transient failures, or sensitive data at risk.
# Resolve alone:  transient errors (retry), validation errors (fix input),
#                 clearly scoped read-only operations.
# ---------------------------------------------------------------------------

ESCALATION_TOOL = {
    'name': 'decide_escalation',
    'description': 'Decide whether to escalate a failed tool result to a human.',
    'input_schema': {
        'type': 'object',
        'properties': {
            'should_escalate': {'type': 'boolean'},
            'reason': {'type': 'string'},
            'suggested_action': {
                'type': 'string',
                'enum': ['retry', 'fix_input', 'escalate_to_human', 'return_empty']
            }
        },
        'required': ['should_escalate', 'reason', 'suggested_action']
    }
}


def ask_claude_to_escalate(error_response: dict, context: str) -> dict:
    """Ask Claude to decide whether to escalate or resolve autonomously."""
    response = client.messages.create(
        model='claude-haiku-4-5-20251001',
        max_tokens=512,
        tools=[ESCALATION_TOOL],
        tool_choice={'type': 'tool', 'name': 'decide_escalation'},
        messages=[{
            'role': 'user',
            'content': (
                f'Context: {context}\n\n'
                f'Tool returned this error:\n{error_response}\n\n'
                'Should this be escalated to a human, or can the agent resolve it autonomously?'
            )
        }]
    )
    block = next(b for b in response.content if b.type == 'tool_use')
    return block.input


# ---------------------------------------------------------------------------
# Part B2 — Escalation Decision Framework
#
# Correct triggers (and non-triggers):
#   'speak to a person'           → ESCALATE immediately, no investigation first
#   policy gap (has_policy=False) → ESCALATE, agent cannot invent policy
#   agent stuck after investigation → ESCALATE with structured handoff
#   angry / frustrated customer   → DO NOT escalate — acknowledge and resolve
#   low agent confidence          → DO NOT escalate — confidence unreliable
#   claim contradicts system data → DO NOT escalate — share data, investigate
#   within policy and capability  → RESOLVE autonomously
# ---------------------------------------------------------------------------

def should_escalate(situation: str, customer_message: str, has_policy: bool) -> tuple:
    """Return (escalate: bool, reason: str)"""

    human_keywords = ('speak to a person', 'talk to a person', 'talk to a real person',
                      'human agent', 'real person', 'speak to someone')
    if any(kw in customer_message.lower() for kw in human_keywords):
        return (True, 'customer explicitly requested human')

    if not has_policy:
        return (True, 'no policy found for this request type')

    if 'TERRIBLE' in customer_message or '!!!' in customer_message:
        # High emotion is not an escalation trigger — acknowledge and resolve
        return (False, 'high emotion but solvable issue')

    return (False, 'within agent capability')


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    print('=== Part A: search_orders scenarios ===')
    seen = set()
    # Run until we've seen all five scenarios
    while len(seen) < 5:
        result = search_orders(customer_id=42, query='recent')
        category = result.get('errorCategory', 'success_empty' if result.get('orders') == [] else 'success_with_results')
        if category not in seen:
            seen.add(category)
            label = 'ERROR' if result['isError'] else 'OK'
            print(f'[{label}] {result}')

    print()
    print('=== Part B: escalation decisions ===')
    cases = [
        (
            {'isError': True, 'errorCategory': 'transient', 'isRetryable': True,
             'message': 'Timeout', 'attempted_query': 'recent'},
            'Customer asked for order history; first attempt timed out'
        ),
        (
            {'isError': True, 'errorCategory': 'permission', 'isRetryable': False,
             'message': 'Auth failed'},
            'Agent tried to access orders but credentials were rejected'
        ),
        (
            {'isError': True, 'errorCategory': 'validation', 'isRetryable': False,
             'message': 'Invalid customer_id "-1"'},
            'User provided a negative customer ID'
        ),
    ]

    for error, context in cases:
        decision = ask_claude_to_escalate(error, context)
        print(f'Category: {error["errorCategory"]}')
        print(f'  escalate={decision["should_escalate"]}  action={decision["suggested_action"]}')
        print(f'  reason: {decision["reason"]}')
        print()

    print('=== Part B2: Escalation Decision Framework ===')
    tests = [
        ('I need a refund',        'I want to talk to a real person please', True),
        ('price match request',    'I saw it cheaper at CompetitorX',        False),
        ('delayed order',          'THIS IS ABSOLUTELY TERRIBLE SERVICE!!!', True),
        ('return request',         'I would like to return my order',        True),
    ]
    for situation, message, has_policy in tests:
        escalate, reason = should_escalate(situation, message, has_policy)
        print(f'Escalate: {escalate} | Reason: {reason}')
        print(f'  Message: {message[:60]}')
        print()
