cd /home/user/docmem; W=/home/user/work; mkdir -p $W/runs/h55s1_oresat; rm -rf $W/oresat/kb_h55s1_oresat; cp -r $W/oresat/kb $W/oresat/kb_h55s1_oresat; rm -f $W/oresat/kb_h55s1_oresat/.sessions/*.facts.json
export PATH=/home/user/rsysdsl/target/release:$PATH
ANTHROPIC_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_BASE=https://api.anthropic.com/v1/ DOCMEM_MODEL=claude-haiku-5-5 DOCMEM_TOOL_TIMEOUT=600 \
.venv/bin/python tools/modeling_agent_loop.py --provider anthropic --api-base https://api.anthropic.com \
  --model claude-haiku-5-5 --max-steps 40 --loop-version 3 --coverage on --cache on \
  --kb $W/oresat/kb_h55s1_oresat --scope oresat_prose --crate-dir $W/models/h55s1_oresat --crate-name oresat_bus \
  --rsysdsl-repo /home/user/rsysdsl --log-dir $W/runs/h55s1_oresat \
  --product "the OreSat satellites OreSat0, OreSat0.5 and OreSat1" \
  --exclude-note "Exclude ground stations, outreach events and news posts, and the CANopen object-dictionary YAML files." > $W/runs/h55s1_oresat/console.log 2>&1
echo EXIT $? >> $W/runs/h55s1_oresat/console.log
