import * as fs from 'fs';
import * as readline from 'readline';
const AGENT_TOOLS = new Set(['Task', 'Agent']);
const TASK_CREATE_TOOLS = new Set(['TaskCreate']);
const TASK_UPDATE_TOOLS = new Set(['TaskUpdate']);
export async function parseTranscript(transcriptPath) {
    const state = {
        tools: new Map(),
        agents: new Map(),
        todos: [],
        taskIndex: new Map(),
        taskCreateRows: new Map(),
        nextTaskId: 1,
        agentTaskIds: new Map(),
        pendingStops: new Map(),
        notices: [],
    };
    let sessionStart;
    if (!transcriptPath || !fs.existsSync(transcriptPath)) {
        return { tools: [], agents: [], todos: [] };
    }
    try {
        const fileStream = fs.createReadStream(transcriptPath);
        const rl = readline.createInterface({
            input: fileStream,
            crlfDelay: Infinity,
        });
        for await (const line of rl) {
            if (!line.trim())
                continue;
            try {
                const entry = JSON.parse(line);
                if (!entry || typeof entry !== 'object')
                    continue;
                const timestampMs = parseTimestamp(entry.timestamp);
                if (timestampMs !== undefined && !sessionStart) {
                    sessionStart = new Date(timestampMs);
                }
                const at = timestampMs ?? Date.now();
                processEntry(entry, state, at);
            }
            catch {
                // Skip malformed JSON lines
            }
        }
    }
    catch {
        // Return partial results on error
    }
    finalizeState(state);
    return {
        tools: Array.from(state.tools.values()).slice(-20),
        agents: Array.from(state.agents.values()).slice(-10),
        todos: state.todos,
        sessionStart,
    };
}
function parseTimestamp(value) {
    if (typeof value !== 'string' || !value)
        return undefined;
    const ms = Date.parse(value);
    return Number.isFinite(ms) ? ms : undefined;
}
function processEntry(entry, state, at) {
    // Background agents signal completion through a task-notification carried by
    // a queue-operation enqueue, a queued_command attachment, or a user turn.
    const notice = extractTaskNotification(entry);
    if (notice) {
        const { toolUseId, taskId } = parseTaskNotification(notice);
        if (toolUseId || taskId) {
            state.notices.push({ toolUseId, taskId, at });
        }
    }
    // Only real turns carry activity. Other entries (notably api-request-blob)
    // replay earlier messages' blocks and must not mutate state.
    if (entry.type === 'assistant') {
        const content = entry.message?.content;
        if (!Array.isArray(content))
            return;
        for (const block of content) {
            if (block?.type === 'tool_use' && block.id && block.name) {
                processToolUse(block, state, at);
            }
        }
    }
    else if (entry.type === 'user') {
        const content = entry.message?.content;
        if (!Array.isArray(content))
            return;
        for (const block of content) {
            if (block?.type === 'tool_result' && block.tool_use_id) {
                processToolResult(block, entry, state, at);
            }
        }
    }
}
function extractTaskNotification(entry) {
    if (entry.type === 'queue-operation' && entry.operation === 'enqueue' && typeof entry.content === 'string') {
        return entry.content;
    }
    if (entry.type === 'attachment' && entry.attachment?.type === 'queued_command' && typeof entry.attachment.prompt === 'string') {
        return entry.attachment.prompt;
    }
    if (entry.type === 'user' && entry.origin?.kind === 'task-notification' && typeof entry.message?.content === 'string') {
        return entry.message.content;
    }
    return undefined;
}
function parseTaskNotification(notice) {
    return {
        taskId: matchTag(notice, 'task-id'),
        toolUseId: matchTag(notice, 'tool-use-id'),
    };
}
function matchTag(notice, tag) {
    const match = new RegExp(`<${tag}>([^<]+)</${tag}>`).exec(notice);
    const value = match?.[1]?.trim();
    return value || undefined;
}
function processToolUse(block, state, at) {
    const id = block.id;
    const name = block.name;
    const input = block.input;
    if (AGENT_TOOLS.has(name)) {
        // Task (legacy) / Agent (current) launches a subagent.
        state.agents.set(id, {
            id,
            type: firstNonEmptyString(input?.subagent_type) ?? 'unknown',
            description: firstNonEmptyString(input?.description),
            model: firstNonEmptyString(input?.model),
            status: 'running',
            startTime: at,
            background: input?.run_in_background === true,
        });
        return;
    }
    if (name === 'TodoWrite') {
        if (Array.isArray(input?.todos)) {
            replaceTodos(state, input.todos);
        }
        return;
    }
    if (TASK_CREATE_TOOLS.has(name)) {
        const content = resolveTaskContent(input) ?? 'Untitled task';
        const status = taskStatus(input?.status) ?? 'pending';
        state.todos.push({ content, status });
        const index = state.todos.length - 1;
        // Sequential fallback (1, 2, 3...) works even without a tool_result; the
        // real id from toolUseResult.task.id is added when the result arrives.
        state.taskIndex.set(String(state.nextTaskId++), index);
        state.taskIndex.set(id, index);
        state.taskCreateRows.set(id, index);
        const explicit = taskIdValue(input?.taskId) ?? taskIdValue(input?.['task-id']);
        if (explicit)
            state.taskIndex.set(explicit, index);
        return;
    }
    if (TASK_UPDATE_TOOLS.has(name)) {
        const taskId = taskIdValue(input?.taskId) ?? taskIdValue(input?.['task-id']);
        const index = findTask(state, taskId);
        if (index === null)
            return;
        if (input?.status === 'deleted') {
            state.todos.splice(index, 1);
            moveTasks(state, (i) => (i === index ? -1 : i > index ? i - 1 : i));
            return;
        }
        const status = taskStatus(input?.status);
        if (status)
            state.todos[index].status = status;
        const content = resolveUpdateContent(input);
        if (content)
            state.todos[index].content = content;
        return;
    }
    if (name === 'TaskStop') {
        const target = taskIdValue(input?.task_id) ?? taskIdValue(input?.taskId);
        if (target)
            state.pendingStops.set(id, target);
        // Fall through so TaskStop is also shown as a regular tool.
    }
    state.tools.set(id, {
        id,
        name,
        status: 'running',
        target: extractTarget(name, input),
        startTime: at,
    });
}
function processToolResult(block, entry, state, at) {
    const toolUseId = block.tool_use_id;
    const result = asToolUseResult(entry.toolUseResult);
    const tool = state.tools.get(toolUseId);
    if (tool) {
        tool.status = block.is_error ? 'error' : 'completed';
        tool.endTime = at;
    }
    const agent = state.agents.get(toolUseId);
    if (agent) {
        const agentId = taskIdValue(result?.agentId);
        if (agentId) {
            agent.agentId = agentId;
            state.agentTaskIds.set(agentId, toolUseId);
        }
        const resultTaskId = taskIdValue(result?.taskId);
        if (resultTaskId) {
            state.agentTaskIds.set(resultTaskId, toolUseId);
        }
        // resolvedModel is what the subagent actually ran on, so it beats the caller's alias.
        const resolvedModel = firstNonEmptyString(result?.resolvedModel);
        if (resolvedModel)
            agent.model = resolvedModel;
        if (result?.isAsync === true || result?.status === 'async_launched') {
            agent.background = true;
        }
        // A foreground task ends at its result; a background launch keeps running
        // until its task-notification (or TaskStop) arrives. An error result never
        // leaves an agent running.
        if (!agent.background || block.is_error) {
            agent.status = 'completed';
            agent.endTime = at;
        }
        return;
    }
    // TaskCreate result: carry the real task id ("1", "2", ...) back to its row.
    const createIndex = state.taskCreateRows.get(toolUseId);
    if (createIndex !== undefined && !block.is_error) {
        const createdTaskId = taskIdValue(result?.task?.id) ??
            parseCreatedTaskId(blockContentText(block.content));
        if (createdTaskId) {
            state.taskIndex.set(createdTaskId, createIndex);
        }
    }
    // TaskStop result: a successful stop ends the targeted background agent.
    const stopped = state.pendingStops.get(toolUseId);
    if (stopped !== undefined) {
        state.pendingStops.delete(toolUseId);
        if (!block.is_error) {
            const targetToolUseId = state.agentTaskIds.get(stopped) ?? (state.agents.has(stopped) ? stopped : undefined);
            const stoppedAgent = targetToolUseId ? state.agents.get(targetToolUseId) : undefined;
            if (stoppedAgent)
                stopAgentAt(stoppedAgent, at);
        }
    }
}
function stopAgentAt(agent, at) {
    if (agent.endTime !== undefined && agent.endTime <= at)
        return false;
    agent.endTime = at;
    agent.status = 'completed';
    return true;
}
function finalizeState(state) {
    // Apply background-agent completion notices, keeping the earliest timestamp
    // when the same notification is logged by several carriers.
    for (const notice of state.notices) {
        const toolUseId = notice.toolUseId ??
            (notice.taskId ? state.agentTaskIds.get(notice.taskId) : undefined);
        if (!toolUseId)
            continue;
        const agent = state.agents.get(toolUseId);
        if (!agent || !agent.background)
            continue;
        stopAgentAt(agent, notice.at);
    }
}
function asToolUseResult(value) {
    if (value && typeof value === 'object' && !Array.isArray(value)) {
        return value;
    }
    return undefined;
}
function blockContentText(content) {
    if (typeof content === 'string')
        return content;
    if (Array.isArray(content)) {
        const parts = [];
        for (const item of content) {
            if (item && typeof item === 'object' && typeof item.text === 'string') {
                parts.push(item.text);
            }
        }
        if (parts.length > 0)
            return parts.join('\n');
    }
    return undefined;
}
function parseCreatedTaskId(text) {
    if (!text)
        return undefined;
    const match = /Task #(\S+) created(?: successfully)?/i.exec(text);
    return taskIdValue(match?.[1]);
}
function taskIdValue(value) {
    if (typeof value === 'string') {
        const trimmed = value.trim();
        return trimmed || undefined;
    }
    if (typeof value === 'number' && Number.isFinite(value)) {
        return String(value);
    }
    return undefined;
}
function firstNonEmptyString(...values) {
    for (const value of values) {
        if (typeof value === 'string' && value.trim() !== '') {
            return value;
        }
    }
    return undefined;
}
function resolveTaskContent(input) {
    return firstNonEmptyString(input?.subject, input?.title, input?.name, input?.activeForm, input?.active_form, input?.description);
}
function resolveUpdateContent(input) {
    return firstNonEmptyString(input?.subject, input?.title, input?.name, input?.description);
}
function taskStatus(status) {
    switch (status) {
        case 'pending':
        case 'not_started':
            return 'pending';
        case 'in_progress':
        case 'running':
            return 'in_progress';
        case 'completed':
        case 'complete':
        case 'done':
            return 'completed';
        default:
            return null;
    }
}
function replaceTodos(state, next) {
    // TodoWrite replaces the list. Each new todo takes over the ids of the first
    // unclaimed old todo with the same content so duplicate-content todos keep
    // their own ids; dropped todos' ids retire.
    const oldByContent = new Map();
    state.todos.forEach((todo, index) => {
        const list = oldByContent.get(todo.content);
        if (list)
            list.push(index);
        else
            oldByContent.set(todo.content, [index]);
    });
    const moved = new Map();
    next.forEach((todo, index) => {
        const old = oldByContent.get(todo.content)?.shift();
        if (old !== undefined)
            moved.set(old, index);
    });
    state.todos = [...next];
    moveTasks(state, (index) => moved.get(index) ?? -1);
}
function moveTasks(state, to) {
    for (const [id, index] of state.taskIndex) {
        if (index >= 0)
            state.taskIndex.set(id, to(index));
    }
    for (const [id, index] of state.taskCreateRows) {
        state.taskCreateRows.set(id, to(index));
    }
}
function findTask(state, taskId) {
    if (!taskId)
        return null;
    const mapped = state.taskIndex.get(taskId);
    if (mapped !== undefined) {
        return mapped >= 0 && mapped < state.todos.length ? mapped : null;
    }
    // TaskUpdate may name a task by its 1-based position when no id mapping exists.
    if (/^\d+$/.test(taskId)) {
        const position = Number(taskId) - 1;
        if (position >= 0 && position < state.todos.length)
            return position;
    }
    return null;
}
function extractTarget(toolName, input) {
    if (!input)
        return undefined;
    switch (toolName) {
        case 'Read':
        case 'Write':
        case 'Edit':
            return input.file_path;
        case 'Glob':
            return input.pattern;
        case 'Grep':
            return input.pattern;
        case 'Bash':
            return input.command;
        default:
            return undefined;
    }
}
//# sourceMappingURL=transcript.js.map