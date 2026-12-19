import OpenAI from "openai";

const client = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });

export function openVoiceSession() {
  return client.realtime.connect({ model: "gpt-realtime" });
}
