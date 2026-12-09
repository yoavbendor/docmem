#!/usr/bin/env bash
set -euo pipefail
shopt -s inherit_errexit

usage='Usage: export-project-details.sh PROJECT_OR_JSONL (with DOCMEM_DB set) or export-project-details.sh DB PROJECT_OR_JSONL [OUTPUT_DIR]\n'
case $# in
    1) db=${DOCMEM_DB:-}; input=$1
       [[ -n "$db" ]] || { printf 'Set DOCMEM_DB or pass the database as the first argument.\n' >&2; exit 2; } ;;
    2|3) db=$1; input=$2 ;;
    *) printf "$usage" >&2; exit 2 ;;
esac
default_name=${input##*/}
default_name=${default_name%.jsonl}
out=${3:-"./${default_name//[^[:alnum:]_.-]/_}-details"}
docmem_bin=${DOCMEM_BIN:-docmem}
caller="project-details-${EPOCHSECONDS:-$(date +%s)}-$$"
script_dir=$(dirname -- "${BASH_SOURCE[0]}")

command -v "$docmem_bin" >/dev/null || { printf 'Set DOCMEM_BIN to the DocMem executable.\n' >&2; exit 127; }
command -v jq >/dev/null || { printf 'jq is required.\n' >&2; exit 127; }
umask 077
manifest=$(mktemp)
trap 'rm -f -- "$manifest"' EXIT
if [[ -e "$out" || -L "$out" ]]; then
    printf 'Output already exists: %s\n' "$out" >&2
    exit 2
fi
source "$script_dir/project-scope.sh"
load_project_confluence_auth
if [[ -f "$input" || "$input" == *.jsonl ]]; then
    jq -ce '{uri: (.uri | strings | select(length > 0))}' < "$input" > "$manifest"
else
    project=$input
    resolve_project_scope
    jq -ce '.documents[] | {uri: (.uri | strings | select(length > 0))}' \
        <<< "$scope_manifest" > "$manifest"
fi
mkdir -- "$out"
total=$(wc -l < "$manifest")

printf 'Exporting explicit links for %d documents\n' "$total" >&2
"$docmem_bin" linked-documents --db "$db" --export-jsonl "$manifest" > "$out/links.json.part"
mv -- "$out/links.json.part" "$out/links.json"
jq -r -f "$script_dir/project-links-tsv.jq" "$out/links.json" > "$out/links.tsv"
link_count=$(jq '.links | length' "$out/links.json")
printf 'Saved %d links to %s/links.json and %s/links.tsv\n' "$link_count" "$out" "$out" >&2

saved=0
errors=0
: > "$out/sections.jsonl"
while IFS= read -r entry; do
    uri=$(jq -r '.uri' <<< "$entry")
    saved=$((saved + 1))
    printf 'Reading sections %d/%d: %s\n' "$saved" "$total" "$uri" >&2
    if "$docmem_bin" get-next-section --db "$db" --all "$caller" "$uri" > "$out/document.part"; then
        jq -ce . "$out/document.part" >> "$out/sections.jsonl"
    else
        error=$?
        errors=$((errors + 1))
        jq -cn --arg uri "$uri" --argjson exit_code "$error" \
            '{uri:$uri,document_status:"error",exit_code:$exit_code,sections:[]}' >> "$out/sections.jsonl"
    fi
done < "$manifest"
rm -f -- "$out/document.part"
printf 'Saved results for %d documents to %s (%d command errors).\n' "$saved" "$out" "$errors" >&2
if (( errors > 0 )); then
    exit 2
fi
