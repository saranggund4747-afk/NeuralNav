"""Graph model constants (align Cypher with this as you evolve the schema)."""

# Logical Neo4j property `id`: Repository is `repo::{name}`. Every other label uses
# `{repository_id}/{local_id}` where local_id is e.g. `folder::src`, `file::a.py`,
# `{file_path}::{class}`, or function_node_id output — see `scoped_graph_id` in node_schema.

LABEL_FUNCTION = "Function"
REL_CALLS = "CALLS"
