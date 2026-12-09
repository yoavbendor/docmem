["source_title", "source_uri", "source_section", "source_line", "link_text", "target",
 "fragment", "status", "indexed_destination_uris", "destination_section_statuses"],
(.links[] | [
    .source_title, .source_uri, .source_path, .source_line, .anchor, .target,
    .fragment, .status, ([.destinations[].uri] | join(" | ")),
    ([.destinations[].section_status // empty] | join(" | "))
])
| @tsv
