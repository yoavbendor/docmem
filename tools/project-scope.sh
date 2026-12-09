# Shared scope discovery and Confluence credentials for the two project exporters.
load_project_confluence_auth() {
    if [[ -n "${DOCMEM_CONFLUENCE_TOKEN:-}" || -z "${DOCMEM_CONFLUENCE_TOKEN_CMD:-}" ]]; then
        return
    fi
    # The configured executable prints only the token on stdout.
    DOCMEM_CONFLUENCE_TOKEN=$("$DOCMEM_CONFLUENCE_TOKEN_CMD")
    if [[ -z "$DOCMEM_CONFLUENCE_TOKEN" ]]; then
        printf 'The Confluence token helper returned an empty token.\n' >&2
        return 2
    fi
    export DOCMEM_CONFLUENCE_TOKEN
}

resolve_project_scope() {
    local scopes
    if [[ ! "$project" =~ [^[:space:]] ]]; then
        printf 'Pass a project, customer, or saved scope name.\n' >&2
        return 2
    fi
    printf 'Resolving project or scope %s in %s\n' "$project" "$db" >&2
    scopes=$("$docmem_bin" scope --db "$db" list)
    scope=$(jq -r --arg project "$project" '
        if (.scopes | index($project)) != null then $project
        else
            [.scopes[] | select(ascii_downcase == ($project | ascii_downcase))] |
            if length > 1 then error("multiple scopes match; use the exact scope name")
            else .[0] // "" end
        end
    ' <<< "$scopes")
    if [[ -n "$scope" ]]; then
        scope_manifest=$("$docmem_bin" scope --db "$db" show "$scope")
    else
        scope=$caller
        printf 'Creating scope %s from indexed title and keyword matches for %s\n' "$scope" "$project" >&2
        scope_manifest=$("$docmem_bin" scope --db "$db" save "$scope" "--title=$project" "--topic=$project")
    fi
    count=$(jq -er '.documents | arrays | length' <<< "$scope_manifest")
    if (( count == 0 )); then
        printf 'No indexed documents matched %s in %s\n' "$project" "$db" >&2
        return 2
    fi
}
