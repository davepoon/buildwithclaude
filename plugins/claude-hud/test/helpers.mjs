import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';

const TMP_ROOT = fs.mkdtempSync(path.join(os.tmpdir(), 'claude-hud-test-'));
let seq = 0;

export function cleanupTmp() {
  fs.rmSync(TMP_ROOT, { recursive: true, force: true });
}

export function writeTranscript(entries) {
  const file = path.join(TMP_ROOT, `transcript-${++seq}.jsonl`);
  const lines = entries.map((entry) => (typeof entry === 'string' ? entry : JSON.stringify(entry)));
  fs.writeFileSync(file, lines.join('\n') + '\n');
  return file;
}

export function assistantWith(blocks, timestamp = '2026-01-01T00:00:00.000Z') {
  return {
    type: 'assistant',
    timestamp,
    message: { role: 'assistant', content: blocks },
  };
}

export function toolResultBlock(toolUseId, { content = 'ok', isError = false } = {}) {
  const block = { type: 'tool_result', tool_use_id: toolUseId, content };
  if (isError) block.is_error = true;
  return block;
}

export function userResultWith(blocks, timestamp = '2026-01-01T00:00:01.000Z', toolUseResult) {
  const entry = {
    type: 'user',
    timestamp,
    message: { role: 'user', content: blocks },
  };
  if (toolUseResult !== undefined) entry.toolUseResult = toolUseResult;
  return entry;
}

export function notice({
  taskId,
  toolUseId,
  status = 'completed',
  summary = 'Agent "x" finished',
} = {}) {
  const lines = ['<task-notification>'];
  if (taskId) lines.push(`<task-id>${taskId}</task-id>`);
  if (toolUseId) lines.push(`<tool-use-id>${toolUseId}</tool-use-id>`);
  lines.push(`<status>${status}</status>`);
  lines.push(`<summary>${summary}</summary>`);
  lines.push('</task-notification>');
  return lines.join('\n');
}

export function queueEnqueue(content, timestamp) {
  return { type: 'queue-operation', operation: 'enqueue', timestamp, content };
}

export function queuedCommandAttachment(prompt, timestamp) {
  return {
    type: 'attachment',
    timestamp,
    attachment: { type: 'queued_command', prompt },
  };
}

export function userTaskNotification(content, timestamp) {
  return {
    type: 'user',
    timestamp,
    origin: { kind: 'task-notification' },
    message: { role: 'user', content },
  };
}
