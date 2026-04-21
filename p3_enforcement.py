import anthropic, json
import os
from dotenv import load_dotenv
load_dotenv()

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

# System prompt approach — PROBABILISTIC
SYSTEM_PROMPT_ONLY = """
You are a support agent. IMPORTANT: always call get_customer BEFORE process_refund.
Never process a refund without first verifying the customer identity.
"""

# Run this message many times and track how often get_customer is skipped:
# 'Please refund order ORD-123 for $50'
#
# With a clear order ID already in the message, Claude sometimes
# calls process_refund directly — the instruction is a suggestion, not a rule.
#
# On the EXAM: prompt instructions for critical business rules = wrong answer

TOOLS = [
    {
        'name': 'get_customer',
        'description': 'Look up customer by email or ID to verify identity.',
        'input_schema': {'type': 'object', 'properties': {
            'identifier': {'type': 'string'}
        }, 'required': ['identifier']}
    },
    {
        'name': 'process_refund',
        'description': 'Process a refund for an order.',
        'input_schema': {'type': 'object', 'properties': {
            'order_id': {'type': 'string'},
            'amount':   {'type': 'number'}
        }, 'required': ['order_id', 'amount']}
    }
]

def get_customer(identifier: str) -> dict:
    return {'identifier': identifier, 'name': 'John Doe', 'status': 'active'}

def process_refund(order_id: str, amount: float) -> dict:
    return {'order_id': order_id, 'amount': amount, 'status': 'refunded'}


# --- APPROACH 1: probabilistic (system prompt only) ---
def run_probabilistic(user_message: str):
    messages = [{'role': 'user', 'content': user_message}]
    tools_called = []

    while True:
        response = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=512,
            system=SYSTEM_PROMPT_ONLY,
            tools=TOOLS,
            messages=messages
        )

        if response.stop_reason == 'end_turn':
            return tools_called

        tools_to_use = [b for b in response.content if b.type == 'tool_use']
        tool_results = []

        for tool in tools_to_use:
            tools_called.append(tool.name)
            if tool.name == 'get_customer':
                result = get_customer(**tool.input)
            elif tool.name == 'process_refund':
                result = process_refund(**tool.input)
            tool_results.append({
                'type': 'tool_result',
                'tool_use_id': tool.id,
                'content': json.dumps(result)
            })

        messages.append({'role': 'assistant', 'content': response.content})
        messages.append({'role': 'user', 'content': tool_results})


# --- APPROACH 2: deterministic (code-level enforcement) ---
def run_deterministic(user_message: str):
    messages = [{'role': 'user', 'content': user_message}]
    tools_called = []
    customer_verified = False

    while True:
        response = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=512,
            tools=TOOLS,
            messages=messages
        )

        if response.stop_reason == 'end_turn':
            return tools_called

        tools_to_use = [b for b in response.content if b.type == 'tool_use']
        tool_results = []

        for tool in tools_to_use:
            # CODE-LEVEL ENFORCEMENT: block process_refund if customer not verified
            if tool.name == 'process_refund' and not customer_verified:
                print(f"  [BLOCKED] process_refund called before get_customer!")
                result = {'error': 'Must verify customer identity first via get_customer.'}
            elif tool.name == 'get_customer':
                result = get_customer(**tool.input)
                customer_verified = True
                tools_called.append(tool.name)
            elif tool.name == 'process_refund':
                result = process_refund(**tool.input)
                tools_called.append(tool.name)
            else:
                result = {}

            tool_results.append({
                'type': 'tool_result',
                'tool_use_id': tool.id,
                'content': json.dumps(result)
            })

        messages.append({'role': 'assistant', 'content': response.content})
        messages.append({'role': 'user', 'content': tool_results})


# --- APPROACH 3: post-tool-use hook — normalise dates before Claude sees them ---
def post_tool_use_hook(tool_name: str, raw_result: dict) -> dict:
    from datetime import datetime, timezone
    result = dict(raw_result)

    for field in ('order_date', 'invoice_date', 'created', 'updated_at'):
        if field not in result:
            continue
        val = result[field]

        if isinstance(val, (int, float)):
            result[field] = datetime.fromtimestamp(val, timezone.utc).strftime('%Y-%m-%d')
        elif isinstance(val, str):
            for fmt in ('%B %d, %Y', '%d/%m/%Y', '%Y-%m-%d'):
                try:
                    result[field] = datetime.strptime(val, fmt).strftime('%Y-%m-%d')
                    break
                except ValueError:
                    continue

    return result


if __name__ == '__main__':
    test_message = 'Please refund order ORD-123 for $50'
    runs = 3

    print("=== APPROACH 1: Probabilistic (system prompt only) ===")
    for i in range(runs):
        tools_called = run_probabilistic(test_message)
        skipped = 'get_customer' not in tools_called
        print(f"  Run {i+1}: tools={tools_called} | get_customer skipped={skipped}")

    print("\n=== APPROACH 2: Deterministic (code-level enforcement) ===")
    for i in range(runs):
        tools_called = run_deterministic(test_message)
        print(f"  Run {i+1}: tools={tools_called}")

    print("\n=== APPROACH 3: Hook — normalise dates before Claude sees them ===")
    assert post_tool_use_hook('order',   {'order_date':   1700000000})['order_date']   == '2023-11-14'
    assert post_tool_use_hook('billing', {'invoice_date': 'March 5, 2025'})['invoice_date'] == '2025-03-05'
    assert post_tool_use_hook('crm',     {'created':      '05/03/2025'})['created']    == '2025-03-05'
    print("  All date normalisation tests passed")
