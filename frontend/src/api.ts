export type AnalysisEventType = "start" | "planning" | "tool" | "final" | "complete" | "error";

export type EvidenceRow = Record<string, unknown>;

export type AnalysisEvent = {
  type: AnalysisEventType;
  title: string;
  content: string;
  tool?: string;
  source?: string;
  rows?: EvidenceRow[];
  conversation_id?: string;
};

export async function* streamMandate(mandate: string): AsyncGenerator<AnalysisEvent> {
  const response = await fetch("/api/v1/mandates/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ mandate }),
  });

  if (!response.ok || !response.body) {
    throw new Error(`The analyst could not start (${response.status}).`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() ?? "";

    for (const chunk of chunks) {
      const data = chunk
        .split("\n")
        .find((line) => line.startsWith("data: "))
        ?.slice(6);
      if (data) yield JSON.parse(data) as AnalysisEvent;
    }

    if (done) break;
  }
}