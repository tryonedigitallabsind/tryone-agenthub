export interface Grant { tool_id: string; require_approval: boolean }
export interface Condition { value: string; op: string; expect: string }
export interface PlayStep { tool: string; args: Record<string, unknown>; save_as: string; when: Condition | null; retries: number }
export interface Agent {
  id: number; name: string; role: string; instructions: string; capabilities: string[]; mode: 'rules' | 'llm'; active: boolean;
  tools: Grant[]; playbook: PlayStep[]; output_template: string; max_steps: number; max_seconds: number;
  memory_enabled: boolean; remember_history: boolean; retention_days: number; model_id: number | null;
}
export interface Tool {
  id: string; name: string; description: string; input_schema: { properties?: Record<string, unknown>; required?: string[] };
  output_schema: unknown; permissions: string[]; timeout_seconds: number; source: string; enabled: boolean; triable: boolean;
}
export interface WNode { key: string; type: 'agent' | 'tool' | 'condition'; label: string; settings: Record<string, any>; x: number; y: number }
export interface WConnection { source: string; target: string; branch: '' | 'true' | 'false' }
export interface Workflow { id?: number; name: string; description: string; max_steps: number; max_seconds: number; nodes: WNode[]; connections: WConnection[] }
export interface Approval { id: number; task_id: number; tool_id: string; reason: string; status: string; decided_by: string; decided_at: string | null; created_at: string; args: unknown }
export interface Step { key: string; number: number; kind: string; agent_id: number | null; tool_id: string; args: unknown; output: unknown; status: string; error: string; duration_ms: number }
export interface Task {
  id: number; title: string; agent_id: number | null; workflow_id: number | null; status: string; error: string; input: unknown;
  output: any; created_at: string; duration_seconds: number; steps?: Step[]; approvals?: Approval[];
}
export interface User { id: number; username: string; is_admin: boolean }
