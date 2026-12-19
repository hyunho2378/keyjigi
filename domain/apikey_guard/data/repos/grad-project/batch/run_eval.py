import anthropic

client = anthropic.Anthropic()
MODEL = "claude-sonnet-4-5"


def grade(answer: str) -> str:
    msg = client.messages.create(model=MODEL, max_tokens=300,
                                 messages=[{"role": "user", "content": f"채점해 줘: {answer}"}])
    return msg.content[0].text
