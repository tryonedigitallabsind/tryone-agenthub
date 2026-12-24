import { describe, expect, it } from 'vitest';
import { makesLoop, newKey, removeNode } from './graph';
import type { Workflow } from './types';

const flow: Workflow = {
  name: 'x', description: '', max_steps: 10, max_seconds: 60,
  nodes: [{ key: 'tool_1', type: 'tool', label: '', settings: {}, x: 0, y: 0 }, { key: 'agent_1', type: 'agent', label: '', settings: {}, x: 0, y: 0 }],
  connections: [{ source: 'tool_1', target: 'agent_1', branch: '' }],
};

describe('workflow graph', () => {
  it('gives new nodes unused names', () => expect(newKey('tool', flow.nodes)).toBe('tool_2'));
  it('detects loops', () => {
    expect(makesLoop(flow.connections, 'agent_1', 'tool_1')).toBe(true);
    expect(makesLoop(flow.connections, 'agent_1', 'agent_1')).toBe(true);
    expect(makesLoop(flow.connections, 'tool_1', 'agent_1')).toBe(false);
  });
  it('removes a node together with its connections', () => {
    const next = removeNode(flow, 'agent_1');
    expect(next.nodes).toHaveLength(1);
    expect(next.connections).toHaveLength(0);
  });
});
