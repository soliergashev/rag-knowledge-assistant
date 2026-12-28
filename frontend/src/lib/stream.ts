import type { Origin, Source } from '../types/api';

export type StreamEvent =
  | { type: 'start'; message_id: string; model: string }
  | { type: 'delta'; content: string }
  | { type: 'tool_start'; tool: string }
  | { type: 'tool_end'; tool: string }
  | { type: 'origin'; origin: Origin }
  | { type: 'sources'; sources: Source[]; origin: Origin | null }
  | { type: 'title'; title: string }
  | { type: 'done' }
  | { type: 'error'; message: string };

export async function* parseSSE(
  response: Response,
): AsyncGenerator<StreamEvent> {
  if (!response.body) throw new Error('no response body');
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() ?? '';
    for (const line of lines) {
      if (!line.startsWith('data: ')) continue;
      try {
        yield JSON.parse(line.slice(6)) as StreamEvent;
      } catch {
        // ignore malformed lines
      }
    }
  }
}
