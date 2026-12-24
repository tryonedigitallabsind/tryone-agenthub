# Ollama (optional)

1. Install Ollama from https://ollama.com.
2. Download a model, for example `ollama pull llama3.2`.
3. In AgentHub open **Local models**, press **Check Ollama**, then add the model: name, model, endpoint, temperature, token limit and timeout (administrator only).
4. Edit an agent, set **Mode** to *Local model*, choose the model and tick its tools.

From Docker, the endpoint is usually `http://host.docker.internal:11434`. On Linux, Ollama must listen on an address the container can reach (see the `OLLAMA_HOST` setting in Ollama's documentation); do not expose it to the internet.

If Ollama is not running, the task fails with a clear message and everything else keeps working. The model can only request tools you ticked, approvals still apply, and text returned by tools or documents is treated as data. Small models often choose tools badly, so check results.
