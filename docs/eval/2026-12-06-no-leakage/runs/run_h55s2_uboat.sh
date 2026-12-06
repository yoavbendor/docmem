cd /home/user/docmem; W=/home/user/work; mkdir -p $W/runs/h55s2_uboat; rm -rf $W/uboat/kb_h55s2_uboat; cp -r $W/uboat/kb $W/uboat/kb_h55s2_uboat; rm -f $W/uboat/kb_h55s2_uboat/.sessions/*.facts.json
export PATH=/home/user/rsysdsl/target/release:$PATH
ANTHROPIC_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_BASE=https://api.anthropic.com/v1/ DOCMEM_MODEL=claude-haiku-5-5 DOCMEM_TOOL_TIMEOUT=600 \
.venv/bin/python tools/modeling_agent_loop.py --provider anthropic --api-base https://api.anthropic.com \
  --model claude-haiku-5-5 --max-steps 40 --loop-version 3 \
  --kb $W/uboat/kb_h55s2_uboat --scope type_vii --crate-dir $W/models/h55s2_uboat --crate-name type_vii_uboat \
  --rsysdsl-repo /home/user/rsysdsl --log-dir $W/runs/h55s2_uboat \
  --product "the German Type VII submarines, including the boats U-47 and U-96" \
  --exclude-note "Exclude Type II, Type IX, Type XXI, Elektroboot, Walter." > $W/runs/h55s2_uboat/console.log 2>&1
echo EXIT $? >> $W/runs/h55s2_uboat/console.log
