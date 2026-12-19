import OpenAI from "openai";

const client = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });

// 시연용 요약 기능. gpt-4o 응답 속도가 가장 안정적이었다
export async function summarize(text: string) {
  const res = await client.chat.completions.create({
    model: "gpt-4o",
    messages: [{ role: "user", content: `다음 글을 3줄로 요약해 줘:\n${text}` }],
  });
  return res.choices[0].message.content;
}

export async function tagLine(text: string) {
  const res = await client.chat.completions.create({
    model: "gpt-4o",
    messages: [{ role: "user", content: `한 줄 소개를 만들어 줘:\n${text}` }],
  });
  return res.choices[0].message.content;
}
