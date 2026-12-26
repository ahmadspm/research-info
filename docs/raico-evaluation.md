# RAICO evaluation protocol

The objective is to measure whether publication-specific scientific evidence can be found using neutral topic queries, and whether accessible AI platforms accurately cite genuinely relevant publications.

- **Development set:** 500 candidate questions; structural/source screening in `data/raico-development-review.json`. Claim-level independent scientific relevance judgments are pending.
- **Frozen evaluation split:** 126 questions (three per 42 research outputs) and eight negative controls, with no exact development overlap. The split is public, not secret; preserve its hash and compare it with fresh privately held questions. Never submit candidate IDs, author names, DOI hints or evidence notes.
- **Native AI tests:** capture exact query, date, platform, answer citation, DOI/URL, relevance, source support and access status. Count only completed genuinely independent sessions. Never treat ordinary web retrieval or scholarly APIs as native AI recommendations.
- **Ranked retrieval:** rotate one of three question batches weekly, covering each publication with one question and repeating negative controls. Separate completed eligible queries, access failures, candidate matches and unexpected control hits by platform. Script output contains exact query, request URL, ranked records, matched IDs and request status.
- **Metrics:** report accurate relevant recommendation rate only after independent claim-level judgments. Report retrieval recall only against comprehensive independently judged relevance sets. Candidate matches are provisional identity-based retrieval measures, not recall. Record native access failures without converting them to misses. No extrapolation to global citation counts.
- **Editorial standards:** use direct academic prose in public pages. Keep audit dates, access failures, verification and licensing uncertainty in audit data and reports. Do not add redundant banners, generic disclaimers, dialogue or unsupported metrics. Retain actual author names, publication status in citation/metadata, DOI, and study-specific limitations.
- **Baseline:** 26 December 2026 index snapshot, pilot observations, and portfolio evidence profiles. GitHub Actions saves separate dated artifacts for repeat evaluation. The dashboard is a dated baseline rather than a live counter.

No unauthorized manuscript hosting, external-account modifications, false citations, or artificial citation manipulation.

Domain migration: frozen development/evaluation questions and historical audit records retain their original URL strings and file hashes. The validator maps legacy publication-page addresses to the new canonical domain for comparison; query text, candidate identity, and evaluation methods are unchanged.
