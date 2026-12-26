/** Newer Claude Code releases send context_window as a structured object. */
export interface ContextWindowObject {
    total_input_tokens?: number;
    total_output_tokens?: number;
    context_window_size?: number;
    current_usage?: {
        input_tokens?: number;
        output_tokens?: number;
        cache_creation_input_tokens?: number;
        cache_read_input_tokens?: number;
    } | null;
    used_percentage?: number | null;
    remaining_percentage?: number | null;
}
export interface StdinData {
    transcript_path?: string;
    cwd?: string;
    model?: {
        id?: string;
        display_name?: string;
    };
    /** Object on newer releases, a plain number on older ones. */
    context_window?: number | ContextWindowObject;
    input_tokens?: number;
    cache_creation_input_tokens?: number;
    cache_read_input_tokens?: number;
}
export interface ToolEntry {
    id: string;
    name: string;
    status: 'running' | 'completed' | 'error';
    target?: string;
    startTime?: number;
    endTime?: number;
}
export interface AgentEntry {
    id: string;
    type: string;
    model?: string;
    description?: string;
    status: 'running' | 'completed';
    startTime?: number;
    endTime?: number;
    /** True when the agent was launched in the background (async). */
    background?: boolean;
    /** The agentId reported by the launch tool result (used to match task-notifications). */
    agentId?: string;
}
export interface TodoItem {
    content: string;
    status: 'pending' | 'in_progress' | 'completed';
}
export interface TranscriptData {
    tools: ToolEntry[];
    agents: AgentEntry[];
    todos: TodoItem[];
    sessionStart?: Date;
}
export interface RenderContext {
    stdin: StdinData;
    transcript: TranscriptData;
    claudeMdCount: number;
    rulesCount: number;
    mcpCount: number;
    hooksCount: number;
    sessionDuration: string;
}
//# sourceMappingURL=types.d.ts.map