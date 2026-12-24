# Creating agents

**Agents → New agent.**

- **Identity:** name, role, instructions, capabilities.
- **Limits:** maximum steps and seconds; a run stops when either is reached.
- **Approved tools:** only ticked tools can be used. "Ask me every time" adds an approval step.
- **Steps (rules mode):** each step runs a tool with JSON arguments. Use `{{input.text}}` for the task text and `{{steps.NAME.field}}` for an earlier result saved as `NAME`. Steps can have a condition and retries.
- **Answer template:** optional text built from the results.

Example: tool `calculator`, arguments `{"expression": "{{input.text}}"}`. Run it from **Tasks** with `19 * 3`.

**Delegation:** give an agent the `handoff` tool to pass work to another of your agents. Depth is limited to 3 and loops are refused.

**Workflows:** under **Orchestration**, add nodes and drag between dots. Condition nodes have a *yes* and a *no* output. `{{previous}}` is the result of the node before, `{{nodes.KEY.field}}` of a named node.
