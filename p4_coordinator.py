import anthropic, os
from dotenv import load_dotenv
load_dotenv()

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

# The coordinator has discovered this information
coordinator_context = {
    'topic': 'renewable energy adoption in Europe',
    'time_period': '2020-2024',
    'focus': 'solar and wind only (not nuclear or hydro)'
}

# Mock findings a real coordinator would have gathered first
mock_findings = {
    'web_search': [
        'EU solar capacity grew 40% between 2020-2023 (IEA, 2023)',
        'Germany and Spain led wind installations with 8GW added in 2022',
        'Supply chain disruptions slowed adoption in 2021-2022',
    ],
    'documents': [
        'EU Green Deal targets: 45% renewables by 2030',
        'Solar panel costs dropped 12% year-on-year across the period',
        'Grid integration remains the top cited barrier in policy reports',
    ]
}


def call_subagent(prompt: str) -> str:
    response = client.messages.create(
        model='claude-haiku-4-5-20251001',
        max_tokens=512,
        messages=[{'role': 'user', 'content': prompt}]
    )
    return response.content[0].text


# --- APPROACH 1: BAD — no context injected ---
bad_prompt = 'Summarise the research findings.'

# --- APPROACH 2: GOOD — full context injected ---
good_prompt = f"""
You are a research synthesis agent.

Your task: summarise research findings on the following topic.

TOPIC: {coordinator_context['topic']}
TIME PERIOD: {coordinator_context['time_period']}
SCOPE: {coordinator_context['focus']}

WEB SEARCH FINDINGS:
{chr(10).join(f'- {f}' for f in mock_findings['web_search'])}

DOCUMENT ANALYSIS FINDINGS:
{chr(10).join(f'- {f}' for f in mock_findings['documents'])}

Write a 3-paragraph summary covering: key trends, notable data points, gaps in findings.
"""

# --- APPROACH 3: PARTITIONED — coordinator splits work before delegating ---
# KEY LESSON: partition the research space BEFORE delegation so subagents
# don't overlap or miss coverage.
partitions = [
    {
        'agent': 'trends_agent',
        'prompt': f"""You are a trends analysis agent.
TOPIC: {coordinator_context['topic']}
TIME PERIOD: {coordinator_context['time_period']}
SCOPE: {coordinator_context['focus']}

FINDINGS:
{chr(10).join(f'- {f}' for f in mock_findings['web_search'] + mock_findings['documents'])}

YOUR TASK: Write 1 paragraph on KEY TRENDS only. Do not cover data points or gaps."""
    },
    {
        'agent': 'data_agent',
        'prompt': f"""You are a data analysis agent.
TOPIC: {coordinator_context['topic']}
TIME PERIOD: {coordinator_context['time_period']}
SCOPE: {coordinator_context['focus']}

FINDINGS:
{chr(10).join(f'- {f}' for f in mock_findings['web_search'] + mock_findings['documents'])}

YOUR TASK: Write 1 paragraph on NOTABLE DATA POINTS only. Do not cover trends or gaps."""
    },
    {
        'agent': 'gaps_agent',
        'prompt': f"""You are a research gaps agent.
TOPIC: {coordinator_context['topic']}
TIME PERIOD: {coordinator_context['time_period']}
SCOPE: {coordinator_context['focus']}

FINDINGS:
{chr(10).join(f'- {f}' for f in mock_findings['web_search'] + mock_findings['documents'])}

YOUR TASK: Write 1 paragraph on GAPS IN FINDINGS only. Do not cover trends or data points."""
    }
]


if __name__ == '__main__':
    print('=' * 60)
    print('APPROACH 1: BAD — no context (hallucination risk)')
    print('=' * 60)
    print(f'Prompt length: {len(bad_prompt)} chars')
    bad_result = call_subagent(bad_prompt)
    print(f'Response:\n{bad_result}\n')

    print('=' * 60)
    print('APPROACH 2: GOOD — full context injected')
    print('=' * 60)
    print(f'Prompt length: {len(good_prompt)} chars')
    good_result = call_subagent(good_prompt)
    print(f'Response:\n{good_result}\n')

    print('=' * 60)
    print('APPROACH 3: PARTITIONED — coordinator splits work first')
    print('=' * 60)
    results = {}
    for partition in partitions:
        print(f'  Running {partition["agent"]}...')
        results[partition['agent']] = call_subagent(partition['prompt'])

    print('\nCombined output (coordinator merges results):')
    for agent, output in results.items():
        print(f'\n[{agent}]\n{output}')
