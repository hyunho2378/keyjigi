from openai import OpenAI

client = OpenAI()


def reply(msg: str) -> str:
    res = client.chat.completions.create(model="gpt-4o", messages=[{"role": "user", "content": msg}])
    return res.choices[0].message.content
