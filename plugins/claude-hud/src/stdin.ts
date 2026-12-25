import type { ContextWindowObject, StdinData } from './types.js';

export async function readStdin(): Promise<StdinData | null> {
  if (process.stdin.isTTY) {
    return null;
  }

  const chunks: Buffer[] = [];
  for await (const chunk of process.stdin) {
    chunks.push(chunk);
  }

  const input = Buffer.concat(chunks).toString('utf8').trim();
  if (!input) {
    return null;
  }

  try {
    return JSON.parse(input) as StdinData;
  } catch {
    return null;
  }
}

function isContextWindowObject(value: unknown): value is ContextWindowObject {
  return typeof value === 'object' && value !== null;
}

export function getContextPercent(stdin: StdinData): number {
  const { context_window, input_tokens, cache_creation_input_tokens, cache_read_input_tokens } = stdin;

  // Newer releases: context_window is an object carrying pre-computed usage.
  if (isContextWindowObject(context_window)) {
    if (typeof context_window.used_percentage === 'number') {
      return context_window.used_percentage;
    }

    const size = context_window.context_window_size || 0;
    if (size === 0) {
      return 0;
    }

    const total = context_window.total_input_tokens
      ?? (context_window.current_usage
        ? (context_window.current_usage.input_tokens || 0)
          + (context_window.current_usage.cache_creation_input_tokens || 0)
          + (context_window.current_usage.cache_read_input_tokens || 0)
        : 0);

    return (total / size) * 100;
  }

  // Older releases: context_window is a plain token count.
  if (!context_window || context_window === 0) {
    return 0;
  }

  const total = (input_tokens || 0) + (cache_creation_input_tokens || 0) + (cache_read_input_tokens || 0);
  return (total / context_window) * 100;
}

export function getTokenBreakdown(stdin: StdinData): { input: number; cache: number } {
  const usage = isContextWindowObject(stdin.context_window)
    ? stdin.context_window.current_usage
    : undefined;

  if (usage) {
    return {
      input: usage.input_tokens || 0,
      cache: (usage.cache_creation_input_tokens || 0) + (usage.cache_read_input_tokens || 0),
    };
  }

  return {
    input: stdin.input_tokens || 0,
    cache: (stdin.cache_creation_input_tokens || 0) + (stdin.cache_read_input_tokens || 0),
  };
}

export function getModelName(stdin: StdinData): string {
  return stdin.model?.display_name || stdin.model?.id || 'Unknown';
}
