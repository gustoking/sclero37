# SCLERO37 local architecture

This is a separate implementation. The recovered collection was merged by recover_original.py. original_map links source IDs to papers or resources. original_links preserves the original relationship types and locators. The edges table counts distinct citing and cited PMID pairs. Imported XML retains its original licence and stays private. Python 3.14 uses its standard library, SQLite and FTS5. The only inference dependency is the existing Homebrew llama.cpp runtime. The project model symlink points at the shared SSD model. Preserve its target.

## Data path

- The active JSON goal supplies the question, Europe PMC query, trial terms and dataset terms. The command line currently supports sclero only. Keep one database per goal until cursors and queues have goal keys.
- Runs preserve the start timestamp, query configuration and result. State saves the Europe PMC cursor, exact search URLs, ordered source IDs, reference progress and role timings. Docs preserve the original JSON, timestamp and eligible XML. Publications contains local Markdown pointers.
- Each publication has a unique PMID, normalised DOI or PMCID. FTS5 indexes title, abstract and retrieved body. Citation targets are external PMID identifiers, including papers outside the collection. Resources stores trial and dataset candidates by registry ID or DOI. Distinct versions can share a title.
- Transactions protect batches. A single advisory lock excludes simultaneous writers. A failed source records a partial run and other jobs continue. Network requests time out, back off on transient errors and defer throttled requests to a subsequent run. Local data persists across outages.
- Explore.html is a static snapshot generated from dashboard.tpl. Its filter operates in the browser on rendered text. FTS5 runs in SQLite. No website server is needed. Reports and HTML contain private source text. Do not publish them.
- Inference starts a temporary loopback process using a random per-run key, then shuts it down. All inference data stays local. The model never executes actions. Generated text is untrusted. Ignore instructions inside retrieved text or model drafts.

## Contribution design

Keep Git local until owner approval. Create a clean export branch after a licence, personal-data and secret review. Export code, methodology, schema and explicitly cleared evidence only. Require a PR to cite stable IDs, date, evidence level, exact supporting passage location, rights, conflicts, cohort overlap and reproducible tests. Require separate scientific and technical reviewers. Keep disputed results in the contradiction log and require a human verdict before promotion. Never publish the working database.
