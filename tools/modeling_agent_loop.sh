#!/usr/bin/env bash
# Reusable wrapper to run a Big-Brain modeling agent (Claude Haiku, corporate GPT-6-Luna,
# or Gemini) driving `docmem` + `rsysdsl` with unified full trace logging.
#
# Examples:
#   # 1. Corporate OpenAI-compatible gateway (e.g. GPT-6-Luna or Haiku via token-cmd):
#   export DOCMEM_AUTH=token-cmd DOCMEM_TOKEN_CMD="corp-auth get-token"
#   export DOCMEM_API_BASE="https://llm.corp.example/v1"
#   ./tools/modeling_agent_loop.sh \
#     --kb "$HOME/.local/share/docmem/kb" --scope apollo_11_13 \
#     --crate-dir /tmp/apollo_model --crate-name apollo_11_13 \
#     --log-dir /tmp/apollo_logs --model gpt-6-luna \
#     --goal "Model ONLY Apollo 11 & Apollo 13 with shared Saturn V/CSM/LM parts." \
#     --exclude-note "Exclude Apollo 1, 8, 10, 12, 14, 15, 17."
#
#   # 2. Native Anthropic API (Claude Haiku):
#   export ANTHROPIC_API_KEY="..."
#   ./tools/modeling_agent_loop.sh --provider anthropic --model claude-haiku-4-5 ...
#
#   # 3. Google AI Studio (Gemini Flash):
#   export GEMINI_API_KEY="..."
#   ./tools/modeling_agent_loop.sh --model gemini-flash-latest --reasoning-effort low ...

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PYTHON="${REPO_ROOT}/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="python3"
fi
exec "$PYTHON" -u "${SCRIPT_DIR}/modeling_agent_loop.py" "$@"
