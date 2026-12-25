import { describe, test, after } from 'node:test';
import assert from 'node:assert/strict';
import { getContextPercent, getTokenBreakdown, getModelName } from '../dist/stdin.js';
import { renderSessionLine } from '../dist/render/session-line.js';
import { renderAgentsLines } from '../dist/render/agents-line.js';
import { renderTodosLine } from '../dist/render/todos-line.js';
import { renderToolsLine } from '../dist/render/tools-line.js';
import { render } from '../dist/render/index.js';
import {
  cleanupTmp,
  writeTranscript,
  assistantWith,
  toolResultBlock,
  userResultWith,
  notice,
  queueEnqueue,
} from './helpers.mjs';

after(cleanupTmp);

function baseCtx(overrides = {}) {
  return {
    stdin: {
      transcript_path: '',
      cwd: '',
      model: { display_name: 'Claude Sonnet 5.5' },
      context_window: 200000,
      input_tokens: 0,
    },
    transcript: { tools: [], agents: [], todos: [] },
    claudeMdCount: 0,
    rulesCount: 0,
    mcpCount: 0,
    hooksCount: 0,
    sessionDuration: '',
    ...overrides,
  };
}

describe('stdin context window calculations', () => {
  test('legacy number context_window', () => {
    const plain = getContextPercent({ context_window: 200000, input_tokens: 50000, cache_read_input_tokens: 50000 });
    assert.equal(plain, 50);

    const zero = getContextPercent({ context_window: 0, input_tokens: 100 });
    assert.equal(zero, 0);
    assert.equal(getContextPercent({}), 0);
  });

  test('context_window object prefers used_percentage', () => {
    const percent = getContextPercent({
      context_window: {
        context_window_size: 200000,
        total_input_tokens: 1000,
        used_percentage: 42.5,
        remaining_percentage: 57.5,
      },
    });
    assert.equal(percent, 42.5);
  });

  test('context_window object without used_percentage uses total_input_tokens or current_usage', () => {
    const fromTotal = getContextPercent({
      context_window: { context_window_size: 200000, total_input_tokens: 80000 },
    });
    assert.equal(fromTotal, 40);

    const fromUsage = getContextPercent({
      context_window: {
        context_window_size: 100000,
        current_usage: {
          input_tokens: 10000,
          cache_creation_input_tokens: 20000,
          cache_read_input_tokens: 30000,
        },
      },
    });
    assert.equal(fromUsage, 60);

    const zeroSize = getContextPercent({ context_window: { context_window_size: 0, used_percentage: null } });
    assert.equal(zeroSize, 0);

    const noData = getContextPercent({ context_window: {} });
    assert.equal(noData, 0);
  });

  test('getTokenBreakdown supports both context window shapes', () => {
    assert.deepEqual(
      getTokenBreakdown({
        context_window: {
          context_window_size: 200000,
          current_usage: { input_tokens: 1000, cache_creation_input_tokens: 200, cache_read_input_tokens: 800 },
        },
      }),
      { input: 1000, cache: 1000 }
    );

    assert.deepEqual(
      getTokenBreakdown({
        context_window: 200000,
        input_tokens: 500,
        cache_creation_input_tokens: 100,
        cache_read_input_tokens: 400,
      }),
      { input: 500, cache: 500 }
    );
  });

  test('getModelName falls back through display_name, id, Unknown', () => {
    assert.equal(getModelName({ model: { display_name: 'Display', id: 'id' } }), 'Display');
    assert.equal(getModelName({ model: { id: 'model-id' } }), 'model-id');
    assert.equal(getModelName({}), 'Unknown');
  });

  test('renderSessionLine percentage is never NaN', () => {
    const objectLine = renderSessionLine(
      baseCtx({
        stdin: {
          model: { display_name: 'Claude Sonnet 5.5' },
          context_window: {
            context_window_size: 200000,
            current_usage: {
              input_tokens: 10000,
              cache_creation_input_tokens: 30000,
              cache_read_input_tokens: 40000,
            },
          },
        },
      })
    );
    assert.match(objectLine, /40%/);
    assert.doesNotMatch(objectLine, /NaN/);

    const legacyLine = renderSessionLine(
      baseCtx({ stdin: { model: { display_name: 'Claude Sonnet 5.5' }, context_window: 200000, input_tokens: 90000 } })
    );
    assert.match(legacyLine, /45%/);
    assert.doesNotMatch(legacyLine, /NaN/);

    const missingLine = renderSessionLine(baseCtx({ stdin: { model: { display_name: 'X' } } }));
    assert.match(missingLine, /0%/);
    assert.doesNotMatch(missingLine, /NaN/);
  });

  test('renderSessionLine shows token breakdown at high usage and COMPACT at critical', () => {
    const line = renderSessionLine(
      baseCtx({
        stdin: {
          model: { display_name: 'Claude Sonnet 5.5' },
          context_window: {
            context_window_size: 200000,
            used_percentage: 96,
            current_usage: {
              input_tokens: 20000,
              cache_creation_input_tokens: 100000,
              cache_read_input_tokens: 60000,
            },
          },
        },
      })
    );
    assert.match(line, /96%/);
    assert.match(line, /\[20k input \+ 160k cache\]/);
    assert.match(line, /COMPACT/);
  });
});

describe('render lines', () => {
  test('renderAgentsLines renders one line per subagent with type, model, description and status', () => {
    const lines = renderAgentsLines(
      baseCtx({
        transcript: {
          tools: [],
          todos: [],
          agents: [
            {
              id: 'a1',
              type: 'Explore',
              model: 'haiku',
              description: 'Scan repo',
              status: 'running',
              startTime: Date.now() - 3000,
            },
            { id: 'a2', type: 'Plan', description: 'Done work', status: 'completed', startTime: 1, endTime: 2 },
          ],
        },
      })
    );
    assert.equal(lines.length, 2);
    assert.match(lines[0], /Explore/);
    assert.match(lines[0], /\(haiku\)/);
    assert.match(lines[0], /Scan repo/);
    assert.match(lines[1], /Plan/);
    assert.match(lines[1], /Done work/);
    // Each subagent is on its own line rather than joined with ` | `.
    assert.doesNotMatch(lines.join('\n'), / \| /);
  });

  test('renderAgentsLines adds one output line per visible subagent', () => {
    const lines = [];
    const original = console.log;
    console.log = (...args) => lines.push(args.join(' '));
    try {
      render(
        baseCtx({
          transcript: {
            tools: [],
            todos: [],
            agents: [
              { id: 'a1', type: 'Explore', description: 'First', status: 'completed', startTime: 1, endTime: 2 },
              { id: 'a2', type: 'Plan', description: 'Second', status: 'completed', startTime: 3, endTime: 4 },
            ],
          },
        })
      );
    } finally {
      console.log = original;
    }
    // session line + one line per agent (no tools/todos)
    assert.equal(lines.length, 3);
    assert.match(lines[1], /Explore/);
    assert.match(lines[2], /Plan/);
  });

  test('renderTodosLine shows in-progress progress and all-complete', () => {
    const inProgress = renderTodosLine(
      baseCtx({
        transcript: {
          tools: [],
          agents: [],
          todos: [
            { content: 'First', status: 'completed' },
            { content: 'Working on it', status: 'in_progress' },
            { content: 'Later', status: 'pending' },
          ],
        },
      })
    );
    assert.ok(inProgress);
    assert.match(inProgress, /Working on it/);
    assert.match(inProgress, /\(1\/3\)/);

    const complete = renderTodosLine(
      baseCtx({
        transcript: {
          tools: [],
          agents: [],
          todos: [
            { content: 'A', status: 'completed' },
            { content: 'B', status: 'completed' },
          ],
        },
      })
    );
    assert.ok(complete);
    assert.match(complete, /All todos complete/);
    assert.match(complete, /\(2\/2\)/);

    const pendingOnly = renderTodosLine(
      baseCtx({ transcript: { tools: [], agents: [], todos: [{ content: 'A', status: 'pending' }] } })
    );
    assert.equal(pendingOnly, null);

    const empty = renderTodosLine(baseCtx());
    assert.equal(empty, null);
  });

  test('renderToolsLine lists running and completed tools', () => {
    const line = renderToolsLine(
      baseCtx({
        transcript: {
          agents: [],
          todos: [],
          tools: [
            { id: 't1', name: 'Bash', status: 'running', target: 'npm test', startTime: Date.now() },
            { id: 't2', name: 'Read', status: 'completed', startTime: 1, endTime: 2 },
            { id: 't3', name: 'Read', status: 'completed', startTime: 3, endTime: 4 },
          ],
        },
      })
    );
    assert.ok(line);
    assert.match(line, /Bash/);
    assert.match(line, /Read/);
    assert.match(line, /×2/);
  });

  test('render() emits session, tools, agents and todos lines', async () => {
    const lines = [];
    const original = console.log;
    console.log = (...args) => lines.push(args.join(' '));
    try {
      render(
        baseCtx({
          transcript: {
            tools: [{ id: 't1', name: 'Read', status: 'completed', startTime: 1, endTime: 2 }],
            agents: [
              { id: 'a1', type: 'Explore', model: 'haiku', description: 'Scan', status: 'completed', startTime: 1, endTime: 2 },
            ],
            todos: [
              { content: 'Done', status: 'completed' },
              { content: 'Active', status: 'in_progress' },
            ],
          },
          stdin: { model: { display_name: 'Claude Sonnet 5.5' }, context_window: 200000, input_tokens: 100000 },
        })
      );
    } finally {
      console.log = original;
    }

    const joined = lines.join('\n').replace(/\u00A0/g, ' ');
    assert.match(joined, /\[Claude Sonnet 5\.5\]/);
    assert.match(joined, /50%/);
    assert.match(joined, /Explore/);
    assert.match(joined, /Active/);
    assert.match(joined, /\(1\/2\)/);
    assert.match(joined, /Read/);
    assert.doesNotMatch(joined, /NaN/);
  });
});

describe('end-to-end CLI', () => {
  test('node dist/index.js prints agents, todos and valid context percent', async () => {
    const file = writeTranscript([
      assistantWith(
        [
          { type: 'tool_use', id: 'call_agent_e2e', name: 'Agent', input: {
            subagent_type: 'Explore',
            description: 'Scan repository',
            model: 'haiku',
            run_in_background: true,
          } },
          { type: 'tool_use', id: 'tc_e2e_1', name: 'TaskCreate', input: { subject: 'Write tests' } },
          { type: 'tool_use', id: 'tc_e2e_2', name: 'TaskCreate', input: { subject: 'Ship feature' } },
        ],
        '2026-06-01T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_agent_e2e', { content: 'Async agent launched successfully.' })],
        '2026-06-01T10:00:00.500Z',
        { isAsync: true, status: 'async_launched', agentId: 'agent-e2e' }
      ),
      assistantWith(
        [
          { type: 'tool_use', id: 'tu_e2e_1', name: 'TaskUpdate', input: { taskId: '1', status: 'completed' } },
          { type: 'tool_use', id: 'tu_e2e_2', name: 'TaskUpdate', input: { taskId: '2', status: 'in_progress' } },
        ],
        '2026-06-01T10:00:02.000Z'
      ),
      queueEnqueue(
        notice({ taskId: 'agent-e2e', toolUseId: 'call_agent_e2e' }),
        '2026-06-01T10:00:03.000Z'
      ),
    ]);

    const { spawnSync } = await import('node:child_process');
    const path = await import('node:path');
    const { fileURLToPath } = await import('node:url');
    const pluginRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
    const entry = path.join(pluginRoot, 'dist', 'index.js');

    const stdin = JSON.stringify({
      transcript_path: file,
      cwd: '/tmp',
      model: { display_name: 'Claude Sonnet 5.5' },
      context_window: {
        context_window_size: 200000,
        total_input_tokens: 50000,
        used_percentage: 25,
        current_usage: {
          input_tokens: 5000,
          cache_creation_input_tokens: 0,
          cache_read_input_tokens: 45000,
        },
      },
    });

    const result = spawnSync(process.execPath, [entry], {
      input: stdin,
      encoding: 'utf8',
      timeout: 15000,
      cwd: pluginRoot,
    });

    assert.equal(result.status, 0, result.stderr);
    const stdout = result.stdout.replace(/\u00A0/g, ' ');
    assert.match(stdout, /\[Claude Sonnet 5\.5\]/);
    assert.match(stdout, /25%/);
    assert.doesNotMatch(stdout, /NaN/);
    assert.match(stdout, /Explore/);
    assert.match(stdout, /Scan repository/);
    assert.match(stdout, /Ship feature/);
    assert.match(stdout, /\(1\/2\)/);
    assert.doesNotMatch(stdout, /\bAgent\b/);
    assert.doesNotMatch(stdout, /TaskCreate/);
  });

  test('node dist/index.js handles legacy numeric context_window without NaN', async () => {
    const { spawnSync } = await import('node:child_process');
    const path = await import('node:path');
    const { fileURLToPath } = await import('node:url');
    const pluginRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
    const entry = path.join(pluginRoot, 'dist', 'index.js');

    const stdin = JSON.stringify({
      transcript_path: '',
      cwd: '/tmp',
      model: { id: 'legacy-model' },
      context_window: 200000,
      input_tokens: 60000,
    });

    const result = spawnSync(process.execPath, [entry], {
      input: stdin,
      encoding: 'utf8',
      timeout: 15000,
      cwd: pluginRoot,
    });

    assert.equal(result.status, 0, result.stderr);
    const stdout = result.stdout.replace(/\u00A0/g, ' ');
    assert.match(stdout, /legacy-model/);
    assert.match(stdout, /30%/);
    assert.doesNotMatch(stdout, /NaN/);
  });
});
