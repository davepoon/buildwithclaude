import { describe, test, after } from 'node:test';
import assert from 'node:assert/strict';
import { parseTranscript } from '../dist/transcript.js';
import {
  cleanupTmp,
  writeTranscript,
  assistantWith,
  toolResultBlock,
  userResultWith,
  notice,
  queueEnqueue,
  queuedCommandAttachment,
  userTaskNotification,
} from './helpers.mjs';

after(cleanupTmp);

const ts = (value) => Date.parse(value);

describe('Agent tracking', () => {
  test('foreground Agent enters agents, not tools, and completes on tool_result', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_agent_1', name: 'Agent', input: {
          subagent_type: 'Explore',
          description: 'Scan repository',
          model: 'haiku',
          run_in_background: false,
        } }],
        '2026-03-01T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_agent_1', { content: 'done' })],
        '2026-03-01T10:00:05.000Z'
      ),
      assistantWith(
        [{ type: 'tool_use', id: 'call_regular', name: 'Bash', input: { command: 'ls' } }],
        '2026-03-01T10:00:06.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_regular')],
        '2026-03-01T10:00:07.000Z',
        { stdout: '', stderr: '' }
      ),
    ]);

    const data = await parseTranscript(file);

    assert.equal(data.agents.length, 1);
    const agent = data.agents[0];
    assert.equal(agent.id, 'call_agent_1');
    assert.equal(agent.type, 'Explore');
    assert.equal(agent.description, 'Scan repository');
    assert.equal(agent.model, 'haiku');
    assert.equal(agent.status, 'completed');
    assert.equal(agent.startTime, ts('2026-03-01T10:00:00.000Z'));
    assert.equal(agent.endTime, ts('2026-03-01T10:00:05.000Z'));
    assert.equal(agent.background, false);

    assert.deepEqual(data.tools.map((t) => t.name), ['Bash']);
    assert.equal(data.tools[0].status, 'completed');
    assert.equal(data.tools[0].startTime, ts('2026-03-01T10:00:06.000Z'));
    assert.equal(data.tools[0].endTime, ts('2026-03-01T10:00:07.000Z'));

    assert.equal(data.sessionStart?.getTime(), ts('2026-03-01T10:00:00.000Z'));
  });

  test('legacy Task tool name is still treated as an agent', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_task_1', name: 'Task', input: {
          subagent_type: 'general-purpose',
          description: 'Legacy subagent',
        } }],
        '2026-03-01T11:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_task_1', { content: 'legacy done' })],
        '2026-03-01T11:00:02.000Z'
      ),
    ]);

    const data = await parseTranscript(file);

    assert.equal(data.agents.length, 1);
    const agent = data.agents[0];
    assert.equal(agent.type, 'general-purpose');
    assert.equal(agent.description, 'Legacy subagent');
    assert.equal(agent.status, 'completed');
    assert.equal(agent.endTime, ts('2026-03-01T11:00:02.000Z'));
    assert.deepEqual(data.tools, []);
  });

  test('background Agent stays running after tool_result and completes via queue-operation enqueue', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_bg_1', name: 'Agent', input: {
          subagent_type: 'general-purpose',
          description: 'Background scan',
          run_in_background: true,
        } }],
        '2026-03-02T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_bg_1', { content: 'Async agent launched successfully.' })],
        '2026-03-02T10:00:00.500Z',
        { isAsync: true, status: 'async_launched', agentId: 'agent-abc123' }
      ),
      queueEnqueue(
        notice({ taskId: 'agent-abc123', toolUseId: 'call_bg_1', status: 'completed' }),
        '2026-03-02T10:05:00.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    const agent = data.agents[0];

    assert.equal(agent.background, true);
    assert.equal(agent.agentId, 'agent-abc123');
    assert.equal(agent.status, 'completed');
    assert.equal(agent.startTime, ts('2026-03-02T10:00:00.000Z'));
    assert.equal(agent.endTime, ts('2026-03-02T10:05:00.000Z'));
  });

  test('background Agent stays running until a notification arrives', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_bg_2', name: 'Agent', input: {
          subagent_type: 'Explore',
          description: 'Still working',
          run_in_background: true,
        } }],
        '2026-03-02T11:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_bg_2', { content: 'Async agent launched successfully.' })],
        '2026-03-02T11:00:00.400Z',
        { isAsync: true, status: 'async_launched', agentId: 'agent-pending' }
      ),
    ]);

    const data = await parseTranscript(file);
    const agent = data.agents[0];

    assert.equal(agent.background, true);
    assert.equal(agent.status, 'running');
    assert.equal(agent.endTime, undefined);
  });

  test('attachment queued_command carrier completes background Agent', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_bg_3', name: 'Agent', input: {
          subagent_type: 'Explore',
          description: 'Attachment carrier',
          run_in_background: true,
        } }],
        '2026-03-03T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_bg_3', { content: 'Async agent launched successfully.' })],
        '2026-03-03T10:00:00.400Z',
        { isAsync: true, status: 'async_launched', agentId: 'agent-attach' }
      ),
      queuedCommandAttachment(
        notice({ taskId: 'agent-attach', toolUseId: 'call_bg_3' }),
        '2026-03-03T10:03:00.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.equal(data.agents[0].status, 'completed');
    assert.equal(data.agents[0].endTime, ts('2026-03-03T10:03:00.000Z'));
  });

  test('user task-notification carrier completes background Agent', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_bg_4', name: 'Agent', input: {
          subagent_type: 'Plan',
          description: 'User carrier',
          run_in_background: true,
        } }],
        '2026-03-04T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_bg_4', { content: 'Async agent launched successfully.' })],
        '2026-03-04T10:00:00.400Z',
        { isAsync: true, status: 'async_launched', agentId: 'agent-user' }
      ),
      userTaskNotification(
        notice({ taskId: 'agent-user', toolUseId: 'call_bg_4' }),
        '2026-03-04T10:04:00.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.equal(data.agents[0].status, 'completed');
    assert.equal(data.agents[0].endTime, ts('2026-03-04T10:04:00.000Z'));
  });

  test('notification without tool-use-id resolves via task-id -> agentId mapping', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_bg_5', name: 'Agent', input: {
          subagent_type: 'Explore',
          description: 'No tool-use-id notice',
          run_in_background: true,
        } }],
        '2026-03-05T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_bg_5', { content: 'Async agent launched successfully.' })],
        '2026-03-05T10:00:00.300Z',
        { isAsync: true, status: 'async_launched', agentId: 'agent-only-id' }
      ),
      queueEnqueue(
        notice({ taskId: 'agent-only-id' }),
        '2026-03-05T10:06:00.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    const agent = data.agents[0];
    assert.equal(agent.background, true);
    assert.equal(agent.status, 'completed');
    assert.equal(agent.endTime, ts('2026-03-05T10:06:00.000Z'));
  });

  test('duplicate notifications across carriers use the earliest timestamp', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_bg_6', name: 'Agent', input: {
          subagent_type: 'Explore',
          description: 'Duplicate notices',
          run_in_background: true,
        } }],
        '2026-03-06T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_bg_6', { content: 'Async agent launched successfully.' })],
        '2026-03-06T10:00:00.200Z',
        { isAsync: true, status: 'async_launched', agentId: 'agent-dup' }
      ),
      // Later timestamp appears first in the file; earliest one comes last.
      queueEnqueue(
        notice({ taskId: 'agent-dup', toolUseId: 'call_bg_6' }),
        '2026-03-06T10:08:00.000Z'
      ),
      queuedCommandAttachment(
        notice({ taskId: 'agent-dup', toolUseId: 'call_bg_6' }),
        '2026-03-06T10:02:00.000Z'
      ),
      userTaskNotification(
        notice({ taskId: 'agent-dup', toolUseId: 'call_bg_6' }),
        '2026-03-06T10:05:00.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.equal(data.agents[0].status, 'completed');
    assert.equal(data.agents[0].endTime, ts('2026-03-06T10:02:00.000Z'));
  });

  test('killed/failed/stopped notification statuses also complete the agent', async () => {
    for (const status of ['killed', 'failed', 'stopped']) {
      const file = writeTranscript([
        assistantWith(
          [{ type: 'tool_use', id: `call_bg_${status}`, name: 'Agent', input: {
            subagent_type: 'Explore',
            description: status,
            run_in_background: true,
          } }],
          '2026-03-07T10:00:00.000Z'
        ),
        userResultWith(
          [toolResultBlock(`call_bg_${status}`, { content: 'Async agent launched successfully.' })],
          '2026-03-07T10:00:00.200Z',
          { isAsync: true, status: 'async_launched', agentId: `agent-${status}` }
        ),
        queueEnqueue(
          notice({ taskId: `agent-${status}`, toolUseId: `call_bg_${status}`, status }),
          '2026-03-07T10:01:00.000Z'
        ),
      ]);

      const data = await parseTranscript(file);
      assert.equal(data.agents[0].status, 'completed', `status ${status} should complete`);
      assert.equal(data.agents[0].endTime, ts('2026-03-07T10:01:00.000Z'));
    }
  });

  test('notification does not overwrite a foreground agent completion time', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_fg_notice', name: 'Agent', input: {
          subagent_type: 'Explore',
          description: 'Foreground',
        } }],
        '2026-03-08T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_fg_notice', { content: 'done' })],
        '2026-03-08T10:00:01.000Z'
      ),
      queueEnqueue(
        notice({ taskId: 'task-fg', toolUseId: 'call_fg_notice' }),
        '2026-03-08T10:09:00.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.equal(data.agents[0].status, 'completed');
    assert.equal(data.agents[0].endTime, ts('2026-03-08T10:00:01.000Z'));
  });

  test('TaskStop success result completes the targeted background agent', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_bg_stop', name: 'Agent', input: {
          subagent_type: 'Explore',
          description: 'To be stopped',
          run_in_background: true,
        } }],
        '2026-03-09T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_bg_stop', { content: 'Async agent launched successfully.' })],
        '2026-03-09T10:00:00.200Z',
        { isAsync: true, status: 'async_launched', agentId: 'agent-stopme' }
      ),
      assistantWith(
        [{ type: 'tool_use', id: 'call_stop_tool', name: 'TaskStop', input: {
          task_id: 'agent-stopme',
        } }],
        '2026-03-09T10:01:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_stop_tool', { content: 'Successfully stopped task: agent-stopme' })],
        '2026-03-09T10:01:01.000Z',
        { message: 'Successfully stopped task: agent-stopme' }
      ),
    ]);

    const data = await parseTranscript(file);
    assert.equal(data.agents[0].status, 'completed');
    assert.equal(data.agents[0].endTime, ts('2026-03-09T10:01:01.000Z'));
    const stopTool = data.tools.find((t) => t.name === 'TaskStop');
    assert.equal(stopTool?.status, 'completed');
  });

  test('TaskStop error does not complete the agent', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_bg_stop_err', name: 'Agent', input: {
          subagent_type: 'Explore',
          description: 'Stop fails',
          run_in_background: true,
        } }],
        '2026-03-09T11:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_bg_stop_err', { content: 'Async agent launched successfully.' })],
        '2026-03-09T11:00:00.200Z',
        { isAsync: true, status: 'async_launched', agentId: 'agent-stoperr' }
      ),
      assistantWith(
        [{ type: 'tool_use', id: 'call_stop_err', name: 'TaskStop', input: {
          task_id: 'agent-stoperr',
        } }],
        '2026-03-09T11:01:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_stop_err', { content: 'No such task', isError: true })],
        '2026-03-09T11:01:01.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.equal(data.agents[0].status, 'running');
    assert.equal(data.agents[0].endTime, undefined);
  });

  test('background Agent resolvedModel from toolUseResult is used', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'call_bg_model', name: 'Agent', input: {
          subagent_type: 'Explore',
          description: 'Model resolution',
          model: 'sonnet',
          run_in_background: true,
        } }],
        '2026-03-10T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('call_bg_model', { content: 'Async agent launched successfully.' })],
        '2026-03-10T10:00:00.200Z',
        {
          isAsync: true,
          status: 'async_launched',
          agentId: 'agent-model',
          resolvedModel: 'glm-5.3-flash[1m]',
        }
      ),
      queuedCommandAttachment(
        notice({ taskId: 'agent-model', toolUseId: 'call_bg_model' }),
        '2026-03-10T10:02:00.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.equal(data.agents[0].model, 'glm-5.3-flash[1m]');
    assert.equal(data.agents[0].status, 'completed');
  });
});

describe('Todo tracking (TaskCreate / TaskUpdate / TodoWrite)', () => {
  test('TaskCreate with result ids, field fallbacks and default status', async () => {
    const file = writeTranscript([
      assistantWith(
        [
          { type: 'tool_use', id: 'tc_1', name: 'TaskCreate', input: {
            subject: 'First subject', title: 'ignored', description: 'first desc', activeForm: 'Doing first',
          } },
          { type: 'tool_use', id: 'tc_2', name: 'TaskCreate', input: { title: 'Second title' } },
        ],
        '2026-04-01T10:00:00.000Z'
      ),
      // Results can arrive in separate user entries and may carry toolUseResult.task.
      userResultWith(
        [toolResultBlock('tc_1', { content: 'Task #1 created successfully: First subject' })],
        '2026-04-01T10:00:01.000Z',
        { task: { id: '1', subject: 'First subject' } }
      ),
      // No result for tc_2: sequential fallback id "2" still works.
      assistantWith(
        [
          { type: 'tool_use', id: 'tc_3', name: 'TaskCreate', input: { name: 'Third name' } },
          { type: 'tool_use', id: 'tc_4', name: 'TaskCreate', input: { description: 'Fourth description' } },
        ],
        '2026-04-01T10:00:02.000Z'
      ),
      userResultWith(
        [toolResultBlock('tc_3', { content: 'Task #3 created successfully: Third name' })],
        '2026-04-01T10:00:03.000Z',
        { task: { id: '3', subject: 'Third name' } }
      ),
      assistantWith(
        [
          { type: 'tool_use', id: 'tc_5', name: 'TaskCreate', input: { activeForm: 'Fifth active' } },
          { type: 'tool_use', id: 'tc_6', name: 'TaskCreate', input: { active_form: 'Sixth active form', description: 'sixth desc' } },
          { type: 'tool_use', id: 'tc_7', name: 'TaskCreate', input: {} },
        ],
        '2026-04-01T10:00:04.000Z'
      ),
    ]);

    const data = await parseTranscript(file);

    assert.deepEqual(
      data.todos.map((t) => [t.content, t.status]),
      [
        ['First subject', 'pending'],
        ['Second title', 'pending'],
        ['Third name', 'pending'],
        ['Fourth description', 'pending'],
        ['Fifth active', 'pending'],
        ['Sixth active form', 'pending'],
        ['Untitled task', 'pending'],
      ]
    );
    assert.deepEqual(data.tools, []);
  });

  test('TaskUpdate id mapping, status aliases, subject update, unknown id and deleted', async () => {
    const file = writeTranscript([
      assistantWith(
        [
          { type: 'tool_use', id: 'tc_1', name: 'TaskCreate', input: { subject: 'One' } },
          { type: 'tool_use', id: 'tc_2', name: 'TaskCreate', input: { subject: 'Two' } },
          { type: 'tool_use', id: 'tc_3', name: 'TaskCreate', input: { subject: 'Three' } },
          { type: 'tool_use', id: 'tc_4', name: 'TaskCreate', input: { subject: 'Four' } },
        ],
        '2026-04-02T10:00:00.000Z'
      ),
      userResultWith(
        [
          toolResultBlock('tc_1', { content: 'Task #1 created successfully: One' }),
          toolResultBlock('tc_2', { content: 'Task #2 created successfully: Two' }),
          toolResultBlock('tc_3', { content: 'Task #3 created successfully: Three' }),
          toolResultBlock('tc_4', { content: 'Task #4 created successfully: Four' }),
        ],
        '2026-04-02T10:00:01.000Z',
        undefined
      ),
      // Run some updates, mixing taskId / task-id and status aliases.
      assistantWith(
        [
          { type: 'tool_use', id: 'tu_1', name: 'TaskUpdate', input: { taskId: '1', status: 'in_progress' } },
          { type: 'tool_use', id: 'tu_2', name: 'TaskUpdate', input: { 'task-id': '2', status: 'running' } },
          { type: 'tool_use', id: 'tu_3', name: 'TaskUpdate', input: { taskId: '3', status: 'in_progress' } },
          { type: 'tool_use', id: 'tu_4', name: 'TaskUpdate', input: { taskId: '999', status: 'completed' } },
        ],
        '2026-04-02T10:00:02.000Z'
      ),
      assistantWith(
        [
          { type: 'tool_use', id: 'tu_5', name: 'TaskUpdate', input: { taskId: '1', subject: 'One updated' } },
          { type: 'tool_use', id: 'tu_6', name: 'TaskUpdate', input: { taskId: '3', status: 'complete' } },
          { type: 'tool_use', id: 'tu_7', name: 'TaskUpdate', input: { taskId: '4', status: 'done' } },
          { type: 'tool_use', id: 'tu_8', name: 'TaskUpdate', input: { taskId: '2', status: 'not_started' } },
        ],
        '2026-04-02T10:00:03.000Z'
      ),
    ]);

    const data = await parseTranscript(file);

    assert.deepEqual(
      data.todos.map((t) => [t.content, t.status]),
      [
        ['One updated', 'in_progress'],
        ['Two', 'pending'],
        ['Three', 'completed'],
        ['Four', 'completed'],
      ]
    );
    assert.deepEqual(data.tools, []);
  });

  test('TaskUpdate deleted removes a todo and shifts later id mappings', async () => {
    const file = writeTranscript([
      assistantWith(
        [
          { type: 'tool_use', id: 'tc_a', name: 'TaskCreate', input: { subject: 'A' } },
          { type: 'tool_use', id: 'tc_b', name: 'TaskCreate', input: { subject: 'B' } },
          { type: 'tool_use', id: 'tc_c', name: 'TaskCreate', input: { subject: 'C' } },
        ],
        '2026-04-03T10:00:00.000Z'
      ),
      userResultWith(
        [
          toolResultBlock('tc_a', { content: 'Task #1 created successfully: A' }),
          toolResultBlock('tc_b', { content: 'Task #2 created successfully: B' }),
          toolResultBlock('tc_c', { content: 'Task #3 created successfully: C' }),
        ],
        '2026-04-03T10:00:01.000Z'
      ),
      assistantWith(
        [{ type: 'tool_use', id: 'tu_del', name: 'TaskUpdate', input: { taskId: '2', status: 'deleted' } }],
        '2026-04-03T10:00:02.000Z'
      ),
      // Task id 3 shifted to index 1; task id 2 is retired and must be ignored.
      assistantWith(
        [
          { type: 'tool_use', id: 'tu_c', name: 'TaskUpdate', input: { taskId: '3', status: 'completed' } },
          { type: 'tool_use', id: 'tu_retired', name: 'TaskUpdate', input: { taskId: '2', status: 'completed' } },
        ],
        '2026-04-03T10:00:03.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.deepEqual(
      data.todos.map((t) => [t.content, t.status]),
      [
        ['A', 'pending'],
        ['C', 'completed'],
      ]
    );
  });

  test('TaskUpdate can resolve via sequential fallback when TaskCreate has no result', async () => {
    const file = writeTranscript([
      assistantWith(
        [
          { type: 'tool_use', id: 'tc_nr_1', name: 'TaskCreate', input: { subject: 'No result one' } },
          { type: 'tool_use', id: 'tc_nr_2', name: 'TaskCreate', input: { subject: 'No result two' } },
        ],
        '2026-04-04T10:00:00.000Z'
      ),
      assistantWith(
        [{ type: 'tool_use', id: 'tu_nr_2', name: 'TaskUpdate', input: { taskId: '2', status: 'completed' } }],
        '2026-04-04T10:00:01.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.deepEqual(
      data.todos.map((t) => [t.content, t.status]),
      [
        ['No result one', 'pending'],
        ['No result two', 'completed'],
      ]
    );
  });

  test('TaskUpdate can update content via title/name/description', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'tc_u', name: 'TaskCreate', input: { subject: 'Original' } }],
        '2026-04-05T10:00:00.000Z'
      ),
      assistantWith(
        [{ type: 'tool_use', id: 'tu_u', name: 'TaskUpdate', input: { taskId: '1', name: 'Renamed by name' } }],
        '2026-04-05T10:00:01.000Z'
      ),
    ]);

    let data = await parseTranscript(file);
    assert.equal(data.todos[0].content, 'Renamed by name');

    const file2 = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'tc_u2', name: 'TaskCreate', input: { subject: 'Original 2' } }],
        '2026-04-05T10:00:00.000Z'
      ),
      assistantWith(
        [{ type: 'tool_use', id: 'tu_u2', name: 'TaskUpdate', input: { taskId: '1', description: 'Renamed by description' } }],
        '2026-04-05T10:00:01.000Z'
      ),
    ]);
    data = await parseTranscript(file2);
    assert.equal(data.todos[0].content, 'Renamed by description');
  });

  test('TaskCreate explicit taskId input is mapped', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'tc_exp', name: 'TaskCreate', input: { subject: 'Explicit id', taskId: '10' } }],
        '2026-04-06T10:00:00.000Z'
      ),
      assistantWith(
        [{ type: 'tool_use', id: 'tu_exp', name: 'TaskUpdate', input: { taskId: '10', status: 'completed' } }],
        '2026-04-06T10:00:01.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.equal(data.todos.length, 1);
    assert.equal(data.todos[0].status, 'completed');
  });

  test('TaskCreate/TaskUpdate do not appear in tools line; regular tools still do', async () => {
    const file = writeTranscript([
      assistantWith(
        [
          { type: 'tool_use', id: 'tc_mix', name: 'TaskCreate', input: { subject: 'Mix' } },
          { type: 'tool_use', id: 'tu_mix', name: 'TaskUpdate', input: { taskId: '1', status: 'in_progress' } },
          { type: 'tool_use', id: 'bash_mix', name: 'Bash', input: { command: 'echo hi' } },
        ],
        '2026-04-07T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('bash_mix')],
        '2026-04-07T10:00:01.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.deepEqual(data.tools.map((t) => t.name), ['Bash']);
    assert.equal(data.todos[0].status, 'in_progress');
  });

  test('TodoWrite legacy path replaces the list and does not enter tools', async () => {
    const file = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'todo_1', name: 'TodoWrite', input: {
          todos: [
            { content: 'Old one', status: 'in_progress', activeForm: 'Doing old one' },
            { content: 'Old two', status: 'completed' },
            { content: 'Old three', status: 'pending' },
          ],
        } }],
        '2026-04-08T10:00:00.000Z'
      ),
    ]);

    let data = await parseTranscript(file);
    assert.deepEqual(
      data.todos.map((t) => ({ content: t.content, status: t.status })),
      [
        { content: 'Old one', status: 'in_progress' },
        { content: 'Old two', status: 'completed' },
        { content: 'Old three', status: 'pending' },
      ]
    );
    assert.deepEqual(data.tools, []);

    const file2 = writeTranscript([
      assistantWith(
        [{ type: 'tool_use', id: 'todo_2', name: 'TodoWrite', input: {
          todos: [{ content: 'Replaced', status: 'pending' }],
        } }],
        '2026-04-08T10:00:01.000Z'
      ),
    ]);
    data = await parseTranscript(file2);
    assert.deepEqual(data.todos, [{ content: 'Replaced', status: 'pending' }]);
  });

  test('TodoWrite preserves matching task ids across replacement', async () => {
    const file = writeTranscript([
      assistantWith(
        [
          { type: 'tool_use', id: 'tc_tw_a', name: 'TaskCreate', input: { subject: 'Keep me' } },
          { type: 'tool_use', id: 'tc_tw_b', name: 'TaskCreate', input: { subject: 'Drop me' } },
        ],
        '2026-04-09T10:00:00.000Z'
      ),
      assistantWith(
        [{ type: 'tool_use', id: 'todo_tw', name: 'TodoWrite', input: {
          todos: [
            { content: 'Keep me', status: 'in_progress' },
            { content: 'Added', status: 'pending' },
          ],
        } }],
        '2026-04-09T10:00:01.000Z'
      ),
      // id "1" should follow "Keep me" to index 0; retired id "2" (content changed) must not alias "Added".
      assistantWith(
        [
          { type: 'tool_use', id: 'tu_tw_a', name: 'TaskUpdate', input: { taskId: '1', status: 'completed' } },
          { type: 'tool_use', id: 'tu_tw_b', name: 'TaskUpdate', input: { taskId: '2', status: 'completed' } },
        ],
        '2026-04-09T10:00:02.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.deepEqual(
      data.todos.map((t) => [t.content, t.status]),
      [
        ['Keep me', 'completed'],
        ['Added', 'pending'],
      ]
    );
  });
});

describe('Entry type filtering', () => {
  test('api-request-blob replay and non assistant/user entries do not change state', async () => {
    const file = writeTranscript([
      assistantWith(
        [
          { type: 'tool_use', id: 'bash_real', name: 'Bash', input: { command: 'echo real' } },
          { type: 'tool_use', id: 'tc_real', name: 'TaskCreate', input: { subject: 'Real task' } },
        ],
        '2026-05-01T10:00:00.000Z'
      ),
      userResultWith(
        [toolResultBlock('bash_real', { content: 'real ok' })],
        '2026-05-01T10:00:01.000Z'
      ),
      // Replays earlier blocks (including an Agent call and an error tool_result) — must be ignored.
      {
        type: 'api-request-blob',
        timestamp: '2026-05-01T10:00:02.000Z',
        message: {
          role: 'user',
          content: [
            { type: 'tool_use', id: 'replay_agent', name: 'Agent', input: { subagent_type: 'Explore', description: 'Ghost agent' } },
            { type: 'tool_use', id: 'replay_todo', name: 'TaskCreate', input: { subject: 'Ghost task' } },
            { type: 'tool_use', id: 'replay_task', name: 'Task', input: { subagent_type: 'Plan' } },
            { type: 'tool_result', tool_use_id: 'bash_real', content: 'ghost error', is_error: true },
          ],
        },
      },
      // Other entry types with message.content must be ignored as well.
      {
        type: 'system',
        timestamp: '2026-05-01T10:00:03.000Z',
        message: {
          content: [
            { type: 'tool_use', id: 'system_agent', name: 'Agent', input: { subagent_type: 'Explore' } },
            { type: 'tool_result', tool_use_id: 'bash_real', content: 'error', is_error: true },
          ],
        },
      },
      {
        type: 'queue-operation',
        operation: 'remove',
        timestamp: '2026-05-01T10:00:04.000Z',
        content: notice({ taskId: 'ghost-task', toolUseId: 'replay_agent' }),
      },
    ]);

    const data = await parseTranscript(file);

    assert.equal(data.agents.length, 0);
    assert.deepEqual(data.todos.map((t) => t.content), ['Real task']);
    assert.equal(data.tools.length, 1);
    assert.equal(data.tools[0].name, 'Bash');
    assert.equal(data.tools[0].status, 'completed');
  });

  test('malformed lines and missing files are handled gracefully', async () => {
    const file = writeTranscript([
      '{not valid json',
      assistantWith(
        [{ type: 'tool_use', id: 'tc_ok', name: 'TaskCreate', input: { subject: 'After malformed' } }],
        '2026-05-02T10:00:00.000Z'
      ),
    ]);

    const data = await parseTranscript(file);
    assert.deepEqual(data.todos.map((t) => t.content), ['After malformed']);

    const empty = await parseTranscript('/nonexistent/claude-hud-transcript.jsonl');
    assert.deepEqual(empty, { tools: [], agents: [], todos: [] });
  });

  test('timestamps fall back to Date.now() when missing or invalid', async () => {
    const file = writeTranscript([
      {
        type: 'assistant',
        timestamp: 'not-a-date',
        message: {
          role: 'assistant',
          content: [
            { type: 'tool_use', id: 'tc_notime', name: 'TaskCreate', input: { subject: 'No timestamp' } },
            { type: 'tool_use', id: 'agent_notime', name: 'Agent', input: { subagent_type: 'Explore' } },
          ],
        },
      },
    ]);
    const before = Date.now();
    const data = await parseTranscript(file);
    const after = Date.now();

    assert.equal(data.agents[0].startTime >= before && data.agents[0].startTime <= after, true);
    assert.equal(data.sessionStart, undefined);
  });

  test('sessionStart uses the first valid timestamp entry', async () => {
    const file = writeTranscript([
      { type: 'mode', timestamp: 'garbage' },
      { type: 'mode', timestamp: '2026-05-03T09:00:00.000Z' },
      { type: 'assistant', timestamp: '2026-05-03T09:05:00.000Z', message: { content: [] } },
    ]);

    const data = await parseTranscript(file);
    assert.equal(data.sessionStart?.getTime(), ts('2026-05-03T09:00:00.000Z'));
  });
});
