cd /home/user/docmem; W=/home/user/work
export PATH=/home/user/rsysdsl/target/release:$PATH
unset DOCMEM_API_BASE DOCMEM_MODEL DOCMEM_API_KEY
ANTHROPIC_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_TOOL_TIMEOUT=600 \
.venv/bin/python tools/modeling_agent_loop.py --provider anthropic --api-base https://api.anthropic.com \
  --model claude-haiku-5-5 --max-steps 40 --seed-facts $W/gemma_subset/uboat_seed.json \
  --kb $W/uboat/kb --scope type_vii_subset --crate-dir $W/models/gemma_uboat --crate-name type_vii_uboat \
  --rsysdsl-repo /home/user/rsysdsl --log-dir $W/runs/gemma_uboat \
  --goal "Model the German Type VII submarine (focus Type VIIC, Type VIIB as a variant where sources distinguish them): pressure hull, diesel-electric propulsion (diesels, electric motors, batteries), snorkel, torpedo armament (tubes, G7a and G7e torpedoes), 8.8 cm SK C/35 deck gun. Include key quantitative attributes from the KB, main interfaces, and requirements actually stated (e.g. snorkel limitations, diving depth), with TBD where no number is given. Note the KB lost the Wikipedia spec table. Aim for roughly 10-20 parts." \
  --exclude-note "Exclude Type II, Type IX, Type XXI, Elektroboot, Walter." > $W/runs/gemma_uboat/console.log 2>&1
echo EXIT $? >> $W/runs/gemma_uboat/console.log
