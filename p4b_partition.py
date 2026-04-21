import anthropic, os, concurrent.futures, json
from dotenv import load_dotenv
load_dotenv()

client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

# Simulate coordinator that partitions BEFORE delegating

def partition_research_topic(topic: str) -> dict:
    """
    Ask Claude to split the topic into non-overlapping slices.
    This runs ONCE before any subagents start.
    """
    # In a real system, call Claude here to decompose intelligently.
    # For this exercise, return a hardcoded partition so you can
    # focus on the coordination pattern, not the API call.
    return {
        'agent_1_focus': 'solar energy: capacity growth, cost trends, policy incentives',
        'agent_2_focus': 'wind energy: offshore vs onshore, grid integration, market share',
        'shared_criteria': 'only include data from 2020-2024, European countries only'
    }

def research_agent(agent_id: str, focus: str, shared_criteria: str) -> dict:
    """
    A single subagent. Note: it receives ONLY what it needs.
    It knows nothing about the other agent or coordinator history.
    """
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

def synthesise(topic: str, results: list) -> str:
    all_findings = [f for r in results for f in r['findings']]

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

def coordinator(topic: str) -> str:
    # Step 1: Partition BEFORE delegating
    partition = partition_research_topic(topic)
    print('Partition created:', json.dumps(partition, indent=2))

    # Step 2: Run both agents IN PARALLEL
    # (In Claude Agent SDK: emit both Task calls in a single coordinator response)
    # (Here: use threads to simulate parallel execution)
    with concurrent.futures.ThreadPoolExecutor() as ex:
        f1 = ex.submit(research_agent, 'agent_1',
                       partition['agent_1_focus'], partition['shared_criteria'])
        f2 = ex.submit(research_agent, 'agent_2',
                       partition['agent_2_focus'], partition['shared_criteria'])
        results = [f1.result(), f2.result()]

    # Step 3: Coordinator aggregates and synthesises
    all_findings = [f for r in results for f in r['findings']]
    print(f'\nCollected {len(all_findings)} findings from {len(results)} agents.')

    summary = synthesise(topic, results)
    return summary


if __name__ == '__main__':
    output = coordinator('renewable energy adoption in Europe 2020-2024')
    print('\nFinal synthesis:\n', output)
