# Search output contract 4.1.0

Changelog: `published_hw2.edition` accepts a bounded string or null, exactly as the unchanged HW2 v1 adapter. Null means the source edition is unknown; never infer a version or effective date from it. Strict extra-field rejection and all other output bounds remain unchanged. Inputs remain v4; notebook wire contracts remain v3. Use/not-use, side effects and errors are unchanged from [v4](../v4/DESCRIPTIONS.md).

This fixes rejection of an entire mixed result when a valid PDF without an edition appeared beside a scoped overlay rule. It does not change the corpus, source metadata, retrieval strategy, top-k or index fingerprint. Old v4 schemas and run snapshots are preserved.
