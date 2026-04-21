import anthropic, json
import os 
from dotenv import load_dotenv
load_dotenv()

anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")

client = anthropic.Anthropic(api_key=anthropic_api_key)   # needs ANTHROPIC_API_KEY in environment

# --- simple mock tools so you don't need a real backend ---
def get_weather(city: str) -> dict:
    return {'city': city, 'temp': '22°C', 'condition': 'sunny'}

def get_time(timezone: str) -> dict:
    return {'timezone': timezone, 'current_time': '14:32'}

TOOLS = [
    {
        'name': 'get_weather',
        'description': 'Returns current weather for a city. Use when the user asks about weather.',
        'input_schema': {'type': 'object',
                         'properties': {'city': {'type': 'string'}},
                         'required': ['city']}
    },
    {
        'name': 'get_time',
        'description': 'Returns the current time in a timezone. Use when the user asks about time.',
        'input_schema': {'type': 'object',
                         'properties': {'timezone': {'type': 'string'}},
                         'required': ['timezone']}
    }
]

def run_agent(user_message: str) -> str:
    messages = [{'role': 'user', 'content': user_message}]

    while True:
        response = client.messages.create(
            model='claude-haiku-4-5-20251001',
            max_tokens=512,
            tools=TOOLS,
            messages=messages
        )

        # TODO 1: Check response.stop_reason
        # If 'end_turn'  -> extract the text and return it
        # If 'tool_use'  -> continue to tool execution below
        # Hint: response.stop_reason is a string

        if(response.stop_reason == 'end_turn'):
            for block in response.content:
                if block.type == "text":
                    return block.text
        
        
        # TODO 2: Find all tool_use blocks in response.content
        # Each block has: block.type == 'tool_use', block.name, block.input, block.id

        tools_to_use = []
        for block in response.content:
            if block.type == "tool_use":
                tools_to_use.append(block)


        # TODO 3: For each tool_use block, call the right function
        # get_weather(**block.input) or get_time(**block.input)

        tool_execution = {}
        for tool in tools_to_use:
            if tool.name == "get_weather":
                tool_execution[tool.id] = get_weather(**tool.input)
            if tool.name == "get_time":
                tool_execution[tool.id] = get_time(tool.input)

        # TODO 4: Append the assistant response and tool results to messages
        # messages.append({'role': 'assistant', 'content': response.content})
        # messages.append({'role': 'user', 'content': [
        #     {'type': 'tool_result', 'tool_use_id': block.id,
        #      'content': json.dumps(result)}
        # ]})
        
        messages.append({'role': 'assistant', 'content': response.content})
        for tool in tools_to_use:
            messages.append({'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': tool.id,
                'content': json.dumps(tool_execution[tool.id])}
            ]})

        # TODO 5: Loop back to the API call (the while True handles this)


# Test it
if __name__ == '__main__':
    print(run_agent('What is the weather in Paris and what time is it in UTC?'))
