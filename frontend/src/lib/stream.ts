import type { Source } from '../types/api';

export type StreamEvent =
  | { type: 'delta'; content: string }
  | { type: 'tool_start'; tool: string }
  | { type: 'tool_end'; tool: string }
  | { type: 'sources'; sources: Source[] }
  | { type: 'title'; title: string }
  | { type: 'done'; response_id: string }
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
