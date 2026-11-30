# PS5 entry mapping review

`virtual_to_file_offset` maps only bounded, loadable, file-backed bytes. The entry-point path also requires executable segment flags.

The half-open file range excludes the zero-initialized tail. Tests cover zero file size, the file-backed end boundary, and overlapping load segments with a non-executable first segment.

These tests verify parser behavior. They do not establish Sony loader behavior or firmware component identity.
