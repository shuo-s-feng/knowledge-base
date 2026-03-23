CREATE INDEX note_title_idx IF NOT EXISTS
FOR (n:Note) ON (n.title);

CREATE INDEX entity_name_idx IF NOT EXISTS
FOR (e:Entity) ON (e.canonical_name);
