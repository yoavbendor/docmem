#!/usr/bin/env bash
# usage: run_one.sh <tag> <corpus: uboat|apollo|oresat> <docmem_dir> <rsysdsl_dir> [extra loop args...]
tag=$1; corpus=$2; DM=$3; RS=$4; shift 4
W=/home/user/work; name=${tag}_${corpus}
case $corpus in
  uboat) scope=type_vii; crate=type_vii_uboat; product="the German Type VII submarines, including the boats U-47 and U-96"; excl="Exclude Type II, Type IX, Type XXI, Elektroboot, Walter.";;
  apollo) scope=apollo_11_13; crate=apollo_missions; product="the Apollo 11 and Apollo 13 missions"; excl="Exclude Apollo 1, 8, 10, 12, 14, 15, 16, 17.";;
  oresat) scope=oresat_prose; crate=oresat_bus; product="the OreSat satellites OreSat0, OreSat0.5 and OreSat1"; excl="Exclude ground stations, outreach events and news posts, and the CANopen object-dictionary YAML files.";;
esac
mkdir -p $W/runs/$name; rm -rf $W/$corpus/kb_$name $W/models/$name; cp -r $W/$corpus/kb $W/$corpus/kb_$name; rm -f $W/$corpus/kb_$name/.sessions/*.facts.json
cd $DM
export PATH=$RS/target/release:$PATH
export PYTHONPATH=$DM
ANTHROPIC_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_KEY="$EVAL_ANTHROPIC_API_KEY" DOCMEM_API_BASE=https://api.anthropic.com/v1/ DOCMEM_MODEL=claude-haiku-5-5 DOCMEM_TOOL_TIMEOUT=600 \
PYTHONPATH=$DM /home/user/docmem/.venv/bin/python tools/modeling_agent_loop.py --provider anthropic --api-base https://api.anthropic.com \
  --model claude-haiku-5-5 --max-steps 40 --loop-version 3 --coverage on --cache on \
  --kb $W/$corpus/kb_$name --scope $scope --crate-dir $W/models/$name --crate-name $crate \
  --rsysdsl-repo $RS --log-dir $W/runs/$name --product "$product" --exclude-note "$excl" "$@" > $W/runs/$name/console.log 2>&1
echo EXIT $? >> $W/runs/$name/console.log
