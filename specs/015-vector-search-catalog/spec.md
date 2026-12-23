# Feature Specification: Ask the Catalog (semantic product search)

**Feature Branch**: `feature/F15-vector-search-ask-catalog`

**Created**: 2026-12-23

**Status**: Completed (2026-12-23), workspace gates pending

**Input**: User description: "F15. Vector Search + 'ask the catalog' mini-app" (full text: `docs/plan.md`, section F15, and its Free Edition smoke test in the same file).

## User Scenarios & Testing *(mandatory)*

The user is an onboarding engineer or a demo viewer who has the retail demo running and wants to see semantic retrieval work on data they already know: the product catalog.

### User Story 1 - Know whether the platform can do it (Priority: P1)

Before any feature code, the engineer runs a smoke test on scratch objects: provision a scratch managed search endpoint, index two documents, run one similarity query with a known expected top result, and repeat that query as a non-admin test user.

**Why this priority**: Availability and quota of managed vector search on Free Edition are unproven here. A failure decides whether the primary path or the embedding-only exercise (User Story 3) ships.

**Independent Test**: Run the smoke test with a named profile the user chose (never `DEFAULT`) and read the result in `specs/015-vector-search-catalog/gates.md`.

**Acceptance Scenarios**:

1. **Given** a live workspace profile, **When** the smoke test indexes two scratch documents and queries with a text close to one of them, **Then** that document is the top result.
2. **Given** a scratch source table carrying a row filter, **When** the same query runs as a non-admin test user, **Then** rows the user may not see are absent from the results, or the gap is recorded in `gates.md` as a failure of the primary path.
3. **Given** endpoint provisioning or quota fails, **When** the result is recorded, **Then** `gates.md` names the failure and the embedding-only exercise (User Story 3) becomes the committed path.
4. **Given** no workspace is available, **When** the task is closed, **Then** it is ticked `[X] NOT RUN` with a pointer to the Unverified section of `gates.md`.

---

### User Story 2 - Search the catalog in plain language (Priority: P1)

A user types a free-text request, for example "productos para desayuno" or "bebidas sin azúcar", into a search box in a small local web app and sees the ten best-matching products, ranked by semantic similarity, with each product's name, category and score.

**Why this priority**: This is the visible result of the feature and the lesson it teaches.

**Independent Test**: Start the app against a workspace where the index (or the fallback vectors) exists, type a query, and check the grid.

**Acceptance Scenarios**:

1. **Given** a built catalog index, **When** the user searches "productos para desayuno", **Then** a grid of at most 10 products appears, sorted by descending score, each with product, category and score.
2. **Given** a result row, **When** the user opens its "why?" expander, **Then** it shows the text that was embedded for that product (name, category and description when present) and which of those fields appear in the query.
3. **Given** an empty or whitespace-only query, **When** the user submits it, **Then** no search runs and the app asks for text.
4. **Given** the index was warmed by an earlier query, **When** the user searches again, **Then** results appear in under 1 second.
5. **Given** the query asks for something the catalog cannot answer (for example "alto margen en Centro"), **Then** the app still ranks by text similarity only, and a visible note says that margin and region are not part of the searched text.

---

### User Story 3 - Embedding-only exercise when the managed service is not available (Priority: P2)

If User Story 1 fails or is deferred as unavailable, the engineer still gets a working lesson: product vectors are generated in the workspace and stored in a table `dim_product_embedding` beside the product dimension, and the app ranks them by cosine similarity in memory over the whole (small) catalog.

**Why this priority**: It keeps the tutorial runnable on Free Edition, but it teaches only embeddings, so it ranks below the primary path.

**Independent Test**: Generate the vectors, start the app in fallback mode, run one query and check the ranking and the label.

**Acceptance Scenarios**:

1. **Given** the fallback is active, **When** the app starts, **Then** a banner reads "a lesson about embeddings, not a Vector Search replacement" on every screen with results.
2. **Given** vectors exist for every product, **When** the user searches, **Then** the ten highest cosine similarities are shown, ranked, with the same grid and "why?" expander as the primary path.
3. **Given** a product has no vector, **When** the user searches, **Then** it is left out and the app shows how many products were skipped.
4. **Given** the README, **When** the reader looks for the fallback, **Then** it states that managed index sync, approximate retrieval, filtering, a serving endpoint and access-rule propagation are absent from the fallback.

---

### User Story 4 - Users only see what they are allowed to see (Priority: P1)

The app runs as the signed-in viewer, and search results respect the same access rules as the rest of the demo (F7).

**Why this priority**: An index can silently expose rows that the source table hides. The F7 rule has to be checked on the search path itself.

**Independent Test**: Run the same query as an administrator and as a non-admin test user and compare.

**Acceptance Scenarios**:

1. **Given** the app is signed in as a non-admin user, **When** the user searches, **Then** no result and no "why?" text comes from a row that the user's access rules hide, as verified by an end-to-end run as that user (not only as the owner).
2. **Given** the end-to-end run cannot be performed (no workspace, no non-admin account), **Then** it is recorded NOT RUN in `gates.md`, and no document, README line or success statement claims that access rules reach the search.

---

### Edge Cases

- The index is still syncing or building: the app says so and shows no partial ranking as final.
- The search service or vector source is unreachable, or the user's token expired: the app shows a clear message with no stack trace, and no result from an earlier query is shown as current.
- The catalog changes (a product is added, renamed or removed): after the next sync or vector refresh the results follow it; rows removed from the source disappear from results.
- A product has a null or empty description (today the product table has no description column): the embedded text is name plus category only, with no stray separators.
- Fewer than 10 products match or exist: the grid shows what exists.
- Queries in Spanish and in English both work, because catalog names are Spanish and the demo audience may type either.
- Very long query text: truncated or rejected with a message, not a crash.
- The Free Edition quota is exhausted during indexing or search: the failure message is shown and the rest of the demo is unaffected.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The smoke test of User Story 1 MUST be the first task. A failed run MUST make the embedding-only exercise (User Story 3) the committed path; a NOT RUN deferral (FR-017) does not stop local work.
- **FR-002**: A search index named `dim_product_catalog_index` MUST be built from the product dimension in the project catalog and schema, with one entry per product, keyed by `product_id`.
- **FR-003**: The embedded text of each product MUST be its name, category and description joined by single spaces, with a missing description treated as empty and no leading or trailing spaces. The same rule MUST be used by the primary path and the fallback.
- **FR-004**: The product dimension MUST gain a description for each product, or the spec's text rule MUST apply with an empty description; the choice is an assumption (see Assumptions).
- **FR-005**: A notebook `src/07_catalog_vector_index.py` MUST create the endpoint and index when absent, MUST be re-runnable without error or duplicates, and MUST trigger a sync and wait for it to finish.
- **FR-006**: The SQL that picks the embedded columns MUST live in one place that DuckDB tests can run, and tests MUST check name, category, null description, empty description and spacing.
- **FR-007**: A local web app under `apps/catalog_search/` MUST offer a search box, a results grid with product, category and score, and a "why?" expander per result.
- **FR-008**: A search MUST return at most 10 products, sorted by descending score; scores MUST be shown to a fixed number of decimals.
- **FR-009**: After the index has answered one query, later queries MUST answer in under 1 second at the app (SC-002).
- **FR-010**: The "why?" expander MUST show the embedded text and which of its fields share words with the query, and MUST say that the ranking comes from meaning, not from those words alone.
- **FR-011**: The app MUST state, next to the search box, that only product name, category and description are searched, so margin, price and region words in a query do not filter anything.
- **FR-012**: The app MUST use the F9 style of setup: settings from a local `.env` that stays out of version control, a named profile (never `DEFAULT`), and the signed-in user's own credentials. No secret is stored per user.
- **FR-013**: If the primary path is unavailable, the fallback MUST store one vector per product in a table `dim_product_embedding` beside the product dimension (the dimension is a pipeline materialized view, so it cannot take a new column), generated in the workspace, and the app MUST rank by cosine similarity in memory over that set.
- **FR-014**: The fallback MUST show the label "a lesson about embeddings, not a Vector Search replacement" wherever results appear, and the README MUST list what it lacks: managed index sync, approximate retrieval, filtering, a serving endpoint and access-rule propagation.
- **FR-015**: The primary path is not declared in the project bundle: the endpoint and index are created by the notebook of FR-005, which is run by hand (no job task, so `retail_daily` is unchanged; decision D2). The bundle is unchanged by this feature, so it validates for a user who has not enabled the service.
- **FR-016**: Search results, including the "why?" text, MUST NOT contain rows hidden from the signed-in user by the F7 rules. This MUST be verified by an end-to-end run as a non-admin user, comparing it with the administrator's results (User Story 4).
- **FR-017**: Every workspace step that was not run (smoke test, index build, latency, non-admin end-to-end run, fallback vectors) MUST be listed in an Unverified section of `gates.md`, and its task ticked `[X] NOT RUN` with a pointer to it. No step, script or example MAY use the `DEFAULT` profile; the user names one.
- **FR-018**: The README MUST describe how to run the notebook, start the app, which path is active and how the fallback differs, and MUST NOT state that row-level access rules reach the search before FR-016 has run.
- **FR-019**: Neither queries nor results MAY contain personal data; the app MUST NOT write the user's queries to any store or log beyond the session.

### Key Entities

- **Product entry**: product id, name, category, description (possibly empty), and the text built from them (FR-003).
- **Catalog index**: one searchable entry per product, kept in step with the product dimension.
- **Product vector (fallback)**: one list of numbers per product, stored in `dim_product_embedding` beside the product dimension.
- **Search result**: product, category, score and the embedded text shown in "why?".
- **Search session**: the typed query and the ten results, held only while the app is open.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The smoke test passes, or `gates.md` states the failure and the fallback becomes the committed path, or it records NOT RUN.

SC-002 to SC-005 are measured in a workspace; each one not measured is listed as Unverified (FR-017), not as met.
- **SC-002**: After one warm-up query, 95% of 20 sample queries show results in under 1 second.
- **SC-003**: For 10 sample queries whose intended product group is known (for example breakfast items), at least 8 show a matching product in the top 3.
- **SC-004**: For a non-admin test user, 0 results come from rows hidden from that user, compared with the administrator's results.
- **SC-005**: A new engineer starts the app and gets a first result in under 15 minutes, following only the README.
- **SC-006**: Without a workspace, the text-selection tests pass locally and the unverified steps are listed, not claimed.

## Assumptions

- The product table has 40 rows and no `description` column. The brief's expression uses `COALESCE(description, '')`, so a description is either added as a new optional column or treated as empty; the text rule works for both. Adding generated descriptions changes committed sample data, so the default is to leave the data unchanged and embed name and category only.
- The example query "alto margen en Centro" cannot be answered by similarity: margin is computed from price and cost, and the region belongs to stores, not products. The feature ranks by text only and says so (FR-011); margin and region filters are out of scope.
- The demo has one dimension of "who sees what": the F7 rules. The product dimension itself is chain-wide, so row filters matter only if the index source or a future version of it carries per-region rows. FR-016 still requires the non-admin check, as the brief demands.
- On Free Edition, groups such as `retail-hq` may not be creatable (see `specs/008-region-row-filters/gates.md`), so the non-admin end-to-end run may be impossible there and is then recorded NOT RUN.
- The fallback covers "a hundred-row set" at most; the catalog has 40 rows, so in-memory ranking over all vectors is acceptable.
- The app has an offline demo mode (a deterministic word-overlap embedder over the sample products CSV). It is labelled as such on screen and is never the answer to a gate or a quality claim (D6).
- **Out of scope**: margin, price or region filtering, hybrid keyword search, answer generation from retrieved text, query history, multi-user sharing.
- **Dependencies**: F1 (CI), F7 (access rules) and F9 (app setup pattern). Product data from the existing pipeline.

## Risks

- **Quota or availability**: the managed search service may not be offered or may be capped on Free Edition. Mitigation: User Story 1 first, then the fallback.
- **Access rules at the index**: an index copies source rows, so hidden rows may be searchable or the sync may fail on a filtered source. Mitigation: FR-016 and the recorded gate.
- **Over-claiming**: the fallback can be mistaken for the real feature. Mitigation: FR-014 label and README list.
- **Cost of embeddings**: generating vectors consumes the AI quota; with 40 products the cost is small, but a failed quota stops the fallback too.

## Open Questions

- None blocking. Decisions to confirm at planning: whether to add a generated `description` column to the committed sample data (default: no), and whether the first workspace run happens before or after the fallback is built.
