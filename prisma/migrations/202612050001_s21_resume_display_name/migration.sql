-- Historical names were not retained. Keep NULL rather than inventing a name.
ALTER TABLE resume_version ADD COLUMN display_name varchar(255);
ALTER TABLE resume_version ADD CONSTRAINT resume_version_display_name_nonempty
 CHECK (display_name IS NULL OR length(btrim(display_name)) > 0);
