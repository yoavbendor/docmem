#!/usr/bin/env bash
set -euo pipefail
shopt -s inherit_errexit

if (( $# == 1 )); then
    db=${DOCMEM_DB:-}
    if [[ -z "$db" ]]; then
        printf 'Set DOCMEM_DB or pass the database as the first argument.\n' >&2
        exit 2
    fi
    project=$1
    out="./${project//[^[:alnum:]_.-]/_}.jsonl"
elif (( $# == 2 || $# == 3 )); then
    db=$1
    project=$2
    out=${3:-"./${project//[^[:alnum:]_.-]/_}.jsonl"}
else
    printf 'Usage: export-project.sh PROJECT (with DOCMEM_DB set) or export-project.sh DB PROJECT [OUTPUT.jsonl]\n' >&2
    exit 2
fi
docmem_bin=${DOCMEM_BIN:-docmem}
caller="project-export-${EPOCHSECONDS:-$(date +%s)}-$$"
cursor=0

if ! command -v "$docmem_bin" >/dev/null; then
    printf 'DocMem executable not found: %s. Set DOCMEM_BIN to its full path.\n' "$docmem_bin" >&2
    exit 127
fi
for dependency in jq curl; do
    if ! command -v "$dependency" >/dev/null; then
        printf '%s is required to export documents and assets.\n' "$dependency" >&2
        exit 127
    fi
done
if ! "$docmem_bin" get-next-document --help >/dev/null; then
    printf 'The selected DocMem executable does not support get-next-document.\n' >&2
    exit 2
fi

umask 077
out=$(realpath -m -- "$out")
asset_root="$out.assets"
for target in "$out" "$asset_root"; do
    if [[ -e "$target" || -L "$target" ]]; then
        printf 'Output already exists: %s\n' "$target" >&2
        exit 2
    fi
done

script_dir=$(dirname -- "${BASH_SOURCE[0]}")
source "$script_dir/project-scope.sh"
load_project_confluence_auth
resolve_project_scope

(set -o noclobber; : > "$out") || exit 2
mkdir -- "$asset_root"

save_document_files() {
    local record=$1 directory=$2 attachment kind uri expected path status index=0
    local section_file section_heading section_text
    mkdir -- "$directory"
    if jq -e 'any(.passages[]?; .status == "ok" and (.text | length) > 0)' \
            <<< "$record" >/dev/null; then
        path="$directory/text.md"
        jq -r '[.passages[]? | select(.status == "ok") | .text] | join("\n\n")' \
            <<< "$record" > "$path"
        record=$(jq -c --arg path "$path" '.text_path = $path' <<< "$record")
    fi

    if [[ $(jq -r '.source_type' <<< "$record") == visio ]]; then
        while IFS=$'\t' read -r section_file section_heading; do
            section_text=$(jq -r --arg heading "$section_heading" '
                reduce (.passages[]? | select(.status == "ok" and (.text | length) > 0)
                    | select(.path | split(" › ") | last | test($heading; "i"))) as $passage
                    ({path: null, lines: []};
                        if .path != $passage.path then
                            .path = $passage.path | .lines += ["# " + $passage.path]
                        else . end | .lines += [$passage.text])
                | .lines | join("\n\n")
            ' <<< "$record")
            if [[ -n "$section_text" ]]; then
                path="$directory/$section_file.txt"
                printf '%s\n' "$section_text" > "$path"
                record=$(jq -c --arg kind "$section_file" --arg path "$path" \
                    '.visio_text_paths[$kind] = $path' <<< "$record")
            fi
        done <<'SECTIONS'
shapes	^(Shapes|Shape text)$
connectors	^(Connections|Connectors and labels)$
vision	^AI-generated description$
SECTIONS
    fi

    while IFS= read -r attachment; do
        kind=$(jq -r '.kind' <<< "$attachment")
        uri=$(jq -r '.uri' <<< "$attachment")
        expected=$(jq -r '.size // empty' <<< "$attachment")
        case "$kind" in
            original) path="$directory/original.vsdx" ;;
            preview) path="$directory/preview.png" ;;
            *) path="$directory/attachment-$index" ;;
        esac
        printf 'Downloading %s to %s\n' "$kind" "$path" >&2
        if curl --fail --silent --show-error --proto '=http,https' --connect-timeout 10 \
                --max-time 120 --output "$path.part" -- "$uri" &&
                [[ -s "$path.part" && ( -z "$expected" || $(wc -c < "$path.part") -eq "$expected" ) ]]; then
            mv -- "$path.part" "$path"
            status=saved
        else
            rm -f -- "$path.part"
            printf 'Could not download or verify %s for document %d\n' "$kind" "$((saved + 1))" >&2
            status=failed
            path=
        fi
        record=$(jq -c --argjson index "$index" --arg path "$path" --arg status "$status" '
            .attachments[$index] |= (
                .download_status = $status |
                if $path != "" then .local_path = $path else . end
            )' <<< "$record")
        index=$((index + 1))
    done < <(jq -c '.attachments[]?' <<< "$record")

    uri=$(jq -r '.uri' <<< "$record")
    case "$uri" in
        docmem-docx://*|docmem-pdf://*)
            path="$directory/rendered"
            if "$docmem_bin" docx-pdf --db "$db" --uri "$uri" --assets "$path" >&2; then
                status=saved
            else
                status=failed
                path=
            fi
            record=$(jq -c --arg path "$path" --arg status "$status" '
                .rendered_assets = {status: $status} |
                if $path != "" then .rendered_assets.local_path = $path else . end
            ' <<< "$record")
            ;;
    esac
    printf '%s\n' "$record"
}

saved=0
started_at=$SECONDS
printf 'Exporting %d documents from scope %s to %s\n' "$count" "$scope" "$out" >&2
while :; do
    document_started_at=$SECONDS
    if response=$("$docmem_bin" get-next-document --db "$db" --progress "$caller" "$scope" "$cursor"); then
        document=$(jq -ce '.document | objects' <<< "$response")
        next_cursor=$(jq -er '.next_cursor | strings | select(length > 0)' <<< "$response")
        if [[ "$next_cursor" == "$cursor" ]]; then
            printf 'DocMem returned a cursor that did not advance. Partial output: %s\n' "$out" >&2
            exit 2
        fi
        printf -v document_dir '%s/%06d' "$asset_root" "$((saved + 1))"
        document=$(save_document_files "$document" "$document_dir")
        printf '%s\n' "$document" >> "$out"
        saved=$((saved + 1))
        read_status=$(jq -r '.status' <<< "$document")
        printf 'Saved document %d [%s] in %ds\n' "$saved" "$read_status" "$((SECONDS - document_started_at))" >&2
        cursor=$next_cursor
    else
        status=$?
        if (( status == 1 )) &&
            jq -e '.done == true and has("document") and .document == null' \
                <<< "$response" >/dev/null; then
            printf 'Export complete. Saved %d documents in %ds to %s\n' \
                "$saved" "$((SECONDS - started_at))" "$out" >&2
            break
        fi
        printf 'DocMem export failed (exit %d). Partial output: %s\n' "$status" "$out" >&2
        exit "$status"
    fi
done
