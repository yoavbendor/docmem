cd /home/user/docmem; W=/home/user/work; mkdir -p $W/runs/h55n1_uboat; rm -rf $W/uboat/kb_h55n1_uboat; cp -r $W/uboat/kb $W/uboat/kb_h55n1_uboat; rm -f $W/uboat/kb_h55n1_uboat/.sessions/*.facts.json
export PATH=/home/user/rsysdsl/target/release:$PATH
ANTHROPIC_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_BASE=https://api.anthropic.com/v1/ DOCMEM_MODEL=claude-haiku-5-5 DOCMEM_TOOL_TIMEOUT=600 \
.venv/bin/python tools/modeling_agent_loop.py --provider anthropic --api-base https://api.anthropic.com \
  --model claude-haiku-5-5 --max-steps 40 --loop-version 3 \
  --kb $W/uboat/kb_h55n1_uboat --scope type_vii --crate-dir $W/models/h55n1_uboat --crate-name type_vii_uboat \
  --rsysdsl-repo /home/user/rsysdsl --log-dir $W/runs/h55n1_uboat \
  --goal "Model the German Type VII submarine (focus Type VIIC, Type VIIB as a variant where sources distinguish them): pressure hull, diesel-electric propulsion (diesels, electric motors, batteries), snorkel, torpedo armament (tubes, G7a and G7e torpedoes), 8.8 cm SK C/35 deck gun. Include key quantitative attributes from the KB, main interfaces, and requirements actually stated (e.g. snorkel limitations, diving depth), with TBD where no number is given. Note the KB lost the Wikipedia spec table. Aim for roughly 10-20 parts. Also model two concrete boats as instances of the shared definitions: U-47 (a Type VIIB) and U-96 (a Type VIIC), each specializing its subclass and reusing the common Type VII hardware; put boat-specific facts from their articles on the boat parts." \
  --exclude-note "Exclude Type II, Type IX, Type XXI, Elektroboot, Walter." > $W/runs/h55n1_uboat/console.log 2>&1
echo EXIT $? >> $W/runs/h55n1_uboat/console.log
