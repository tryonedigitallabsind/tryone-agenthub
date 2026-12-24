import type { WConnection, WNode, Workflow } from './types';

export function newKey(type: WNode['type'], nodes: WNode[]): string {
  let n = 1;
  while (nodes.some((node) => node.key === `${type}_${n}`)) n++;
  return `${type}_${n}`;
}

/** True when adding source -> target would create a loop. */
export function makesLoop(connections: WConnection[], source: string, target: string): boolean {
  if (source === target) return true;
  const stack = [target];
  const seen = new Set<string>();
  while (stack.length) {
    const key = stack.pop()!;
    if (key === source) return true;
    if (seen.has(key)) continue;
    seen.add(key);
    connections.filter((c) => c.source === key).forEach((c) => stack.push(c.target));
  }
  return false;
}

export function removeNode(flow: Workflow, key: string): Workflow {
  return {
    ...flow,
    nodes: flow.nodes.filter((n) => n.key !== key),
    connections: flow.connections.filter((c) => c.source !== key && c.target !== key),
  };
}
