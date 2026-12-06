cd /home/user/docmem; W=/home/user/work; mkdir -p $W/runs/h55n1_oresat; rm -rf $W/oresat/kb_h55n1_oresat; cp -r $W/oresat/kb $W/oresat/kb_h55n1_oresat; rm -f $W/oresat/kb_h55n1_oresat/.sessions/*.facts.json
export PATH=/home/user/rsysdsl/target/release:$PATH
ANTHROPIC_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_BASE=https://api.anthropic.com/v1/ DOCMEM_MODEL=claude-haiku-5-5 DOCMEM_TOOL_TIMEOUT=600 \
.venv/bin/python tools/modeling_agent_loop.py --provider anthropic --api-base https://api.anthropic.com \
  --model claude-haiku-5-5 --max-steps 40 --loop-version 3 --coverage on --cache on \
  --kb $W/oresat/kb_h55n1_oresat --scope oresat_prose --crate-dir $W/models/h55n1_oresat --crate-name oresat_bus \
  --rsysdsl-repo /home/user/rsysdsl --log-dir $W/runs/h55n1_oresat \
  --goal "Model the OreSat CubeSat product line: one modular OreSat card bus and three satellites built from it, OreSat0 (1U), OreSat0.5 (2U) and OreSat1 (called just 'OreSat' on its page, 2U). Define each card or module once and reuse it across satellites: C3 onboard computer, battery card, solar modules, star tracker, GPS, ADCS, reaction wheels, DxWiFi, CFC processor and CFC sensor, end cards/antenna, frame. Give each satellite exactly the cards it flies, with counts as multiplicity (e.g. solar modules, reaction wheels) and mission-specific differences (processor, card versions, payload) where the sources state them. Include key quantitative attributes (radio frequencies, battery capacity, orbit altitude, size) with sources, the main interfaces (CAN bus between cards, radio links), and requirements actually stated, with TBD where no number is given. Aim for roughly 15-25 parts." \
  --exclude-note "Exclude ground stations, outreach events and news posts, and the CANopen object-dictionary YAML files." > $W/runs/h55n1_oresat/console.log 2>&1
echo EXIT $? >> $W/runs/h55n1_oresat/console.log
