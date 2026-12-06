cd /home/user/docmem; W=/home/user/work; mkdir -p $W/runs/h55s2_apollo; rm -rf $W/apollo/kb_h55s2_apollo; cp -r $W/apollo/kb $W/apollo/kb_h55s2_apollo; rm -f $W/apollo/kb_h55s2_apollo/.sessions/*.facts.json
export PATH=/home/user/rsysdsl/target/release:$PATH
ANTHROPIC_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_BASE=https://api.anthropic.com/v1/ DOCMEM_MODEL=claude-haiku-5-5 DOCMEM_TOOL_TIMEOUT=600 \
.venv/bin/python tools/modeling_agent_loop.py --provider anthropic --api-base https://api.anthropic.com \
  --model claude-haiku-5-5 --max-steps 40 --loop-version 3 \
  --kb $W/apollo/kb_h55s2_apollo --scope apollo_11_13 --crate-dir $W/models/h55s2_apollo --crate-name h55s2_apollo \
  --rsysdsl-repo /home/user/rsysdsl --log-dir $W/runs/h55s2_apollo \
  --product "the Apollo 11 and Apollo 13 missions" \
  --exclude-note "Exclude Apollo 1, 8, 10, 12, 14, 15, 16, 17." > $W/runs/h55s2_apollo/console.log 2>&1
echo EXIT $? >> $W/runs/h55s2_apollo/console.log
