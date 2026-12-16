import anthropic

from config import get_secret

MODEL = get_secret("CLAUDE_MODEL", default="claude-sonnet-5-5")

# Dollars per million tokens for each model
PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00},
    "claude-fable-5-2": {"input": 8.00, "output": 40.00},
}


def ask_claude(prompt, system=None, max_tokens=2000):
    """Send a prompt to Claude and return the reply with usage and cost."""
    client = anthropic.Anthropic(api_key=get_secret("ANTHROPIC_API_KEY"))

    request = {
        "model": MODEL,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        request["system"] = system

    response = client.messages.create(**request)

    input_tokens = response.usage.input_tokens
    output_tokens = response.usage.output_tokens
    price = PRICES[MODEL]
    cost = (
        input_tokens * price["input"] + output_tokens * price["output"]
    ) / 1_000_000

    return {
        "text": "".join(block.text for block in response.content if block.type == "text"),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost": cost,
        "stop_reason": response.stop_reason,
    }


if __name__ == "__main__":
    result = ask_claude(
        "In one sentence, what does a company's gross margin measure?",
        system="You are a concise financial analyst.",
    )
    print(result["text"])
    print(
        f"\nTokens used: {result['input_tokens']} in, {result['output_tokens']} out"
        f"\nCost: ${result['cost']:.5f}"
    )