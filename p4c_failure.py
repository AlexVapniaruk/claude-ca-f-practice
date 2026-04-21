import anthropic, os, concurrent.futures, json
from dotenv import load_dotenv
load_dotenv()

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


def partition_research_topic(topic: str) -> dict:
    return {
        'agent_1_focus': 'solar energy: capacity growth, cost trends, policy incentives',
        'agent_2_focus': 'wind energy: offshore vs onshore, grid integration, market share',
        'shared_criteria': 'only include data from 2020-2024, European countries only'
    }

def research_agent(agent_id: str, focus: str, shared_criteria: str) -> dict:
    print(f'Agent {agent_id} researching: {focus}')

    prompt = f"""You are a research agent. Your task is to generate research findings.

FOCUS: {focus}
CRITERIA: {shared_criteria}

Return exactly 2 findings as a JSON array:
[
  {{"claim": "...", "source": "source-name"}},
  {{"claim": "...", "source": "source-name"}}
]

Respond with JSON only, no extra text."""

    response = client.messages.create(
        model='claude-haiku-4-5-20251001',
        max_tokens=256,
        messages=[{'role': 'user', 'content': prompt}]
    )

    text = response.content[0].text.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip()
    findings = json.loads(text)
    return {
        'agent_id': agent_id,
        'focus': focus,
        'findings': findings,
        'status': 'success'
    }

def research_agent_with_error(agent_id: str, focus: str, fail: bool = False) -> dict:
    if fail:
        # Return structured error — do NOT raise an exception
        # do NOT return empty results and pretend success
        return {
            'agent_id': agent_id,
            'status': 'error',
            'failure_type': 'timeout',        # 'timeout' != 'no results found'
            'attempted_focus': focus,
            'partial_findings': [],
            'is_retryable': True
        }
    return research_agent(agent_id, focus, '')

def synthesise(topic: str, results: list) -> str:
    findings_text = '\n'.join(
        f"- [{r['focus'][:30]}] {f['claim']} (source: {f['source']})"
        for r in results for f in r['findings']
    )

    prompt = f"""You are a research coordinator. Synthesise the following findings into a 2-paragraph summary.

TOPIC: {topic}

FINDINGS:
{findings_text}

Write a clear, factual summary."""

    response = client.messages.create(
        model='claude-haiku-4-5-20251001',
        max_tokens=512,
        messages=[{'role': 'user', 'content': prompt}]
    )
    return response.content[0].text

def coordinator_handles_failure(topic: str) -> str:
    partition = partition_research_topic(topic)

    with concurrent.futures.ThreadPoolExecutor() as ex:
        f1 = ex.submit(research_agent_with_error, 'agent_1', partition['agent_1_focus'])
        f2 = ex.submit(research_agent_with_error, 'agent_2',
                       partition['agent_2_focus'], fail=True)  # agent 2 fails
        results = [f1.result(), f2.result()]

    # Do NOT terminate if one agent fails.
    # Collect successful findings + note the coverage gap.
    successful = [r for r in results if r['status'] == 'success']
    failed     = [r for r in results if r['status'] == 'error']

    summary = synthesise(topic, successful) if successful else '(no findings available)'

    report = f'Report based on {len(successful)} of {len(results)} agents.\n\n'
    report += summary + '\n'
    for f in failed:
        retryable = '(retryable)' if f['is_retryable'] else '(permanent)'
        report += f'\nCOVERAGE GAP: {f["attempted_focus"]} — reason: {f["failure_type"]} {retryable}'

    return report


if __name__ == '__main__':
    output = coordinator_handles_failure('renewable energy')
    print('\n' + output)
