import anthropic, json
import os 
from dotenv import load_dotenv
load_dotenv()

anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")

client = anthropic.Anthropic(api_key=anthropic_api_key)   # needs ANTHROPIC_API_KEY in environment

# --- simple mock tools so you don't need a real backend ---
def get_customer(email: str = None, customer_id: int = None) -> dict:
    return {'email': email, 'customer_id': customer_id, 'name': 'John Doe', 'status': 'active'}

def lookup_order(order_id: str = None, customer_id: int = None) -> dict:
    return {'order_id': order_id, 'customer_id': customer_id, 'status': 'shipped', 'total': '$42.00'}

# BAD descriptions — minimal, overlapping
TOOLS_BAD = [
    {
        'name': 'get_customer',
        'description': 'Retrieves customer information.',   # TOO VAGUE
        'input_schema': {'type': 'object', 'properties': {
            'identifier': {'type': 'string', 'description': 'email or ID'}
        }, 'required': ['identifier']}
    },
    {
        'name': 'lookup_order',
        'description': 'Retrieves order information.',      # SAME STRUCTURE, NO BOUNDARY
        'input_schema': {'type': 'object', 'properties': {
            'identifier': {'type': 'string', 'description': 'order ID or customer ID'}
        }, 'required': ['identifier']}
    }
]

# YOUR TASK: rewrite both descriptions so all 4 test queries route correctly
TOOLS_GOOD = [
    {
        'name': 'get_customer',
        'description': '''
            Returns customer profile: name, email, account status, plan
            Input: email or numeric_customer_id
            Use: when user asks THEIR ACCOUNT, not an order
            Examples:
            - what is my account status?
            - look up customer john@x.com
            
            Boundary: do NOT use when user references an order number
        ''',
        'input_schema': {'type': 'object', 'properties': {
            'email':       {'type': 'string', 'description': 'customer email address'},
            'customer_id': {'type': 'integer', 'description': 'numeric customer ID'}
        }}
    },
    {
        'name': 'lookup_order',
        'description': '''
            Returns order details: status, items, tracking, delivery date
            Input: order_id in format "ORD-123" or customer_id to list all orders
            Use: when user references an ORDER or requesting order status
            Examples:
            - check my order #ORD-123
            - where is my package

            Boundary: do NOT use for account profile questions
        ''',
        'input_schema': {'type': 'object', 'properties': {
            'order_id':    {'type': 'string'},
            'customer_id': {'type': 'integer'}
        }}
    }
]


# Test queries — record which tool gets called for each
test_queries = [
    'check my order #ORD-123',          # should call lookup_order
    'what is my account status?',        # should call get_customer
    'I need a refund for order #ORD-456',# should call lookup_order first
    'can you look up customer john@x.com'# should call get_customer
]

system_desc_bad = """You are a customer support agent.
Always start by looking up the customer's account."""

system_desc_good = """You are a customer support agent.
Use the appropriate tool based on what the customer is asking about.
Account questions -> get_customer. Order questions -> lookup_order."""

def run_agent(user_message: str) -> str:
    messages = [{'role': 'user', 'content': user_message}]

    while True:
        response = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=512,
            tools=TOOLS_GOOD,
            system=system_desc_good,
            messages=messages
        )

        if(response.stop_reason == 'end_turn'):
            for block in response.content:
                if block.type == "text":
                    return block.text

        tools_to_use = []
        for block in response.content:
            if block.type == "tool_use":
                tools_to_use.append(block)

        tool_execution = {}
        for tool in tools_to_use:
            if tool.name == "get_customer":
                tool_execution[tool.id] = get_customer(**tool.input)
            elif tool.name == "lookup_order":
                tool_execution[tool.id] = lookup_order(**tool.input)
        
        messages.append({'role': 'assistant', 'content': response.content})
        for tool in tools_to_use:
            messages.append({'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': tool.id,
                'content': json.dumps(tool_execution[tool.id])}
            ]})

# Test it
if __name__ == '__main__':
    for query in test_queries:
        print(f"\nQ: {query}")
        print(f"A: {run_agent(query)}")
