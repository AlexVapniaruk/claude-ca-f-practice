import os
import anthropic
import json
from dotenv import load_dotenv

load_dotenv()

# Schema for extracting book metadata from informal text
BOOK_SCHEMA = {
    'type': 'object',
    'properties': {
        # Always present in a book description
        'title':  {'type': 'string'},
        'author': {'type': 'string'},

        # May or may not appear in the text — MUST be nullable
        'year_published': {
            'type': ['integer', 'null'],     # <-- nullable: null if not mentioned
            'description': 'Publication year as integer, or null if not found'
        },
        'isbn': {
            'type': ['string', 'null'],      # <-- nullable
            'description': 'ISBN-10 or ISBN-13, or null if not mentioned'
        },
        'page_count': {'type': ['integer', 'null']},

        # Enum with 'other' for extensibility
        'genre': {
            'type': 'string',
            'enum': ['fiction', 'non-fiction', 'biography', 'science', 'history', 'other', 'unclear']
        },
        'genre_detail': {
            'type': ['string', 'null'],
            'description': 'Describe the specific genre when genre is other or unclear'
        }
    },
    'required': ['title', 'author', 'genre']  # only fields always present
}

# EXERCISE: think about each field —
# If you made 'year_published' required instead of nullable,
# what would Claude do when extracting from text that has no publication year?
# Answer: it would FABRICATE a year to satisfy the 'required' constraint.


client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


def extract_book_metadata(text: str) -> dict:

    response = client.messages.create(
        model='claude-sonnet-4-6',
        max_tokens=1024,
        tools=[{
            'name': 'extract_book',
            'description': 'Extract structured book metadata from the provided text.',
            'input_schema': BOOK_SCHEMA,
        }],
        tool_choice={'type': 'tool', 'name': 'extract_book'},
        messages=[{
            'role': 'user',
            'content': (
                'Extract book metadata from this text. '
                'Set nullable fields to null if not mentioned.\n\n'
                f'{text}'
            )
        }]
    )

    for block in response.content:
        if block.type == 'tool_use' and block.name == 'extract_book':
            return block.input

    raise ValueError('No tool_use block in response')


SAMPLES = [
    # All fields present
    "I just finished 'Dune' by Frank Herbert. Published in 1965, it's 412 pages. "
    "ISBN 978-0-441-17271-9. A sweeping sci-fi epic — definitely science fiction.",

    # Missing year, isbn, page_count
    "My favourite biography is 'Leonardo da Vinci' by Walter Isaacson. "
    "It covers his notebooks, art, and scientific curiosity in tremendous detail.",

    # Ambiguous genre
    "Check out 'Piranesi' by Susanna Clarke — a labyrinthine house with infinite halls "
    "and statues. Published 2020, 272 pages. Hard to categorise: part mystery, part fantasy.",
]


# ---------------------------------------------------------------------------
# Exercise 2: Haiku model, minimal prompt, next() to find the tool_use block
# ---------------------------------------------------------------------------

def extract_book(text: str) -> dict:
    response = client.messages.create(
        model='claude-haiku-4-5-20251001',
        max_tokens=512,
        tools=[{
            'name': 'extract_book_metadata',
            'description': 'Extract book metadata from the provided text.',
            'input_schema': BOOK_SCHEMA
        }],
        tool_choice={'type': 'tool', 'name': 'extract_book_metadata'},
        messages=[{'role': 'user', 'content': f'Extract book metadata from: {text}'}]
    )
    tool_block = next(b for b in response.content if b.type == 'tool_use')
    return tool_block.input


text_1 = 'I just finished Dune by Frank Herbert — what a masterpiece!'
# Expected: title=Dune, author=Frank Herbert, year_published=null (not mentioned)

text_2 = 'Sapiens: A Brief History of Humankind, Yuval Noah Harari, 2011, non-fiction, 443 pages'
# Expected: title=Sapiens, author=Harari, year_published=2011, page_count=443

text_3 = 'The new cookbook by Chef Maria — recipes for every season. No ISBN listed.'
# Expected: genre=other, genre_detail='cookbook / cooking', isbn=null


# ---------------------------------------------------------------------------
# Exercise 3: Semantic validation + retry with error feedback
# ---------------------------------------------------------------------------

def validate_book(data: dict) -> list:
    """Semantic validation — checks things the schema cannot catch."""
    errors = []

    if data.get('year_published') is not None:
        if not (1400 <= data['year_published'] <= 2030):
            errors.append({
                'field': 'year_published',
                'error': f'Value {data["year_published"]} is not a plausible publication year',
                'fixable': True
            })

    if data.get('genre') in ('other', 'unclear') and not data.get('genre_detail'):
        errors.append({
            'field': 'genre_detail',
            'error': 'genre_detail is required when genre is other or unclear',
            'fixable': True
        })

    return errors


def extract_with_retry(text: str, max_retries=2) -> dict:
    result = extract_book(text)
    errors = validate_book(result)

    for attempt in range(max_retries):
        if not errors:
            return result

        correction_prompt = f"""
Extract book metadata from the text below.

The previous extraction had these specific errors — please fix them:
{chr(10).join(f'- {e["field"]}: {e["error"]}' for e in errors)}

Text: {text}
Previous extraction: {json.dumps(result)}
        """
        result = extract_book(correction_prompt)
        errors = validate_book(result)

    return result  # return best effort after retries


if __name__ == '__main__':
    print('=== Exercise 1: Sonnet ===')
    for text in SAMPLES:
        print('INPUT:', text[:80], '...' if len(text) > 80 else '')
        result = extract_book_metadata(text)
        print('OUTPUT:', json.dumps(result, indent=2))
        print()

    print('=== Exercise 2: Haiku ===')
    for text in [text_1, text_2, text_3]:
        result = extract_book(text)
        print(json.dumps(result, indent=2))
        print('---')

    print('=== Exercise 3: Validation + Retry ===')
    # text with no year — retry should NOT fabricate a year
    result = extract_with_retry('Dune by Frank Herbert, a sci-fi classic.')
    assert result.get('year_published') is None, 'Should be null, not a fabricated year'
    print('Nullable field test passed — no year fabricated')
    print(json.dumps(result, indent=2))
