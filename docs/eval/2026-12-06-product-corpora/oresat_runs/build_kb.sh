# Build the OreSat KB (docmem main after PR 10 + the CSV heading fix in this PR). W = work dir.
W=${W:-/home/user/work}; C=$W/oresat/corpus; D=/home/user/docmem/.venv/bin/docmem
mkdir -p $C/web $W/oresat/html
for p in satellites/oresat0 satellites/oresat0-5 satellites/oresat satellites/oresat/mission-1-oresat-live \
         satellites/oresat/mission-2-cfc technologies/cubesat-subsystems; do
  f=$(echo $p | tr / _); curl -sL -o $W/oresat/html/$f.html https://www.oresat.org/$p
  markitdown $W/oresat/html/$f.html > $C/web/$f.md      # markitdown in a separate venv
done
git clone --depth 1 https://github.com/oresat/oresat-configs $W/oresat/oresat-configs
cp -r $W/oresat/oresat-configs/oresat_configs $W/oresat/oresat-configs/docs $C/; find $C -name '*.py' -delete
$D scan $C --ext .yaml,.rst > $W/oresat/a.jsonl
$D scan-structured $C/oresat_configs/*/cards.csv > $W/oresat/b.jsonl
cat $W/oresat/a.jsonl $W/oresat/b.jsonl > $W/oresat/oresat.jsonl     # for verify_sources.py
$D index --db $W/oresat/kb --hierarchy --no-enrich < $W/oresat/a.jsonl
$D index --db $W/oresat/kb --hierarchy --no-enrich < $W/oresat/b.jsonl
$D scope --db $W/oresat/kb save oresat --title OreSat --title Mission --title "CubeSat Subsystems" --title cards.csv \
  --exclude-title .yaml --exclude-title .rst --exclude-title requirements
$D scope --db $W/oresat/kb save oresat_prose --title OreSat --title Mission --title "CubeSat Subsystems" \
  --exclude-title .yaml --exclude-title .rst --exclude-title requirements --exclude-title cards.csv
python docs/eval/2026-12-05-haiku-gemma/harness/list_sections.py $W/oresat/kb oresat > $W/oresat/sections.txt
