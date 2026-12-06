cd /home/user/docmem; W=/home/user/work; mkdir -p $W/runs/h55n2_apollo; rm -rf $W/apollo/kb_h55n2_apollo; cp -r $W/apollo/kb $W/apollo/kb_h55n2_apollo; rm -f $W/apollo/kb_h55n2_apollo/.sessions/*.facts.json
export PATH=/home/user/rsysdsl/target/release:$PATH
ANTHROPIC_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_BASE=https://api.anthropic.com/v1/ DOCMEM_MODEL=claude-haiku-5-5 DOCMEM_TOOL_TIMEOUT=600 \
.venv/bin/python tools/modeling_agent_loop.py --provider anthropic --api-base https://api.anthropic.com \
  --model claude-haiku-5-5 --max-steps 40 --loop-version 3 \
  --kb $W/apollo/kb_h55n2_apollo --scope apollo_11_13 --crate-dir $W/models/h55n2_apollo --crate-name h55n2_apollo \
  --rsysdsl-repo /home/user/rsysdsl --log-dir $W/runs/h55n2_apollo \
  --goal "Model ONLY the Apollo 11 and Apollo 13 missions with their shared hardware: Saturn V (S-IC, S-II, S-IVB stages; F-1 and J-2 engines; Instrument Unit), CSM (command module, service module incl. service propulsion and electrical power / fuel cells / oxygen tanks), Lunar Module (descent stage with descent propulsion system, ascent stage), Apollo Guidance Computer. Include key quantitative attributes from the KB, the main interfaces, and a few requirements actually stated in the sources, with TBD where no number is given. Aim for roughly 10-20 parts. Model the two missions as two mission parts (Apollo 11, Apollo 13) that reuse the same Saturn V, CSM, LM and AGC definitions; put mission-specific facts (e.g. the Apollo 13 oxygen tank failure, the Apollo 11 landing) on the mission parts, not on the shared hardware." \
  --exclude-note "Exclude Apollo 1, 8, 10, 12, 14, 15, 16, 17." > $W/runs/h55n2_apollo/console.log 2>&1
echo EXIT $? >> $W/runs/h55n2_apollo/console.log
