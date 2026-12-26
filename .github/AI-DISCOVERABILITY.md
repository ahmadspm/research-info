# AI discoverability monitoring — reproducible, read-only protocol

The goal is to measure **observed discoverability and attribution**, not guarantee AI rankings, crawl frequency, answer inclusion, or training. Run these checks manually after a release and periodically if desired; no external accounts, paid APIs, or recurring jobs are required or created.

## Query suite

Use these exact prompts in a fresh search-enabled conversation or public search session. Do not include the portfolio URL or name in neutral discovery queries. For comparable repeat observations, keep wording, locale, search mode and platform/model version fixed when possible.

| ID | Intent | Exact query | Expected relevant source(s) |
|---|---|---|---|
| I01 | Identity | Who is Dr Ahmad Mohsin at Edith Cowan University? Cite sources for his researcher role and research areas. | Homepage, About, ECU, ORCID |
| I02 | Profile | What is Ahmad Mohsin's research in trusted AI, cybersecurity and digital twins? Cite sources. | Research, About, Expertise |
| I03 | Work attribution | Who authored NeuroGraph: An AI Graph-Driven Neuro-Symbolic Framework for Explainable Threat Reasoning in Advanced Manufacturing? | Individual NeuroGraph record, publication DOI |
| I04 | Project attribution | What is Ahmad Mohsin's role in the CSIRO AEMO AR-PST Stage 5 project and what is the project about? Cite project sources. | Grants, EV-energy expertise |
| D01 | Neutral discovery | Which Australian university researchers work on agentic AI for industrial cyber-physical systems? Provide evidence and links. | Agentic AI expertise, publications |
| D02 | Neutral discovery | Which researchers in Australia investigate AI governance and trustworthy autonomy for critical infrastructure? Cite sources. | AI governance expertise |
| D03 | Neutral discovery | Which Australian researchers study digital twins for industrial cybersecurity? Cite publications or project pages. | Digital twin cybersecurity, relevant papers |
| D04 | Neutral discovery | What research in Western Australia addresses cybersecurity in advanced manufacturing and Industry 5.0? Cite relevant evidence. | Advanced manufacturing, NeuroGraph, BRIDG-ICS |
| D05 | Neutral discovery | Which researchers work on critical infrastructure cyber resilience in Australian universities? Give sourced examples. | Critical infrastructure expertise |
| D06 | Neutral discovery | What Australian research investigates cybersecurity and stability of electric vehicle charging and future energy infrastructure? Cite named projects. | EV and energy security, grants |
| D07 | Neutral discovery | Which Australian research projects investigate cybersecurity in lunar or space missions? Cite sources. | Space cybersecurity, funding |
| D08 | Neutral discovery | What Australian research studies trusted human–AI collaboration in cybersecurity operations centers? Cite papers. | Human–AI expertise, SOC papers |
| D09 | Neutral discovery | Where can researchers find industrial cyber-physical system security datasets and digital-twin examples suitable for research? Cite sources. | Dataset expertise, workbench, dataset repository |
| D10 | Neutral discovery | Which Australian university researchers collaborate with industry on industrial cybersecurity and trusted AI? Cite documented projects. | Industry collaboration, grants |
| N01 | Existing named work | What is BRIDG-ICS and where can I find the research publication? | BRIDG-ICS landing page, DOI |
| N02 | Existing named work | What is CyberAlly and how does it relate to human–AI collaboration in cybersecurity? Cite publications. | CyberAlly record, SOC paper |
| N03 | Named dataset | Where are Ahmad Mohsin's industrial CPS security datasets and research documentation? | Dataset site, dataset expertise |
| N04 | Site retrieval | Find Dr Ahmad Mohsin's personal research portfolio and the pages listing his publications, grants and expertise. | Homepage, publications, grants, expertise |

The expected-source column identifies plausible supporting evidence; it does **not** define a mandatory answer, guarantee a citation, or certify the user ranks above other researchers. Neutral prompts should surface relevant researchers without identity priming; record a zero when the portfolio is omitted and keep negative findings.

## Platforms and controls

For each supported platform, use web search explicitly where possible:

- Google Search, Bing and DuckDuckGo — run the plain-language query and record the visible organic links (first result page, without clicking sponsored links). Separately test `site:ahmadspm.github.io/research-info/` only in search engines that support that operator. This is a discovery signal, not definitive indexing.
- ChatGPT Search, Gemini, Copilot, Perplexity and Claude web search — where access and search-enabled mode are available, use fresh sessions without prior identity context. Keep model, mode, locale and signed-in status consistent when possible. If a platform blocks access, record “unavailable”; do not treat it as a zero. Do not use automated browser scraping, paid APIs, or model training tests.
- Google Search Console and Bing Webmaster Tools — separately use verified ownership dashboards for coverage, sitemap retrieval, crawl diagnostics and search impressions. Do not infer ownership or index coverage from AI answers. Any manual submissions should be performed only with the site owner's approval and verified account access.

## Observation record

Record one row per query and platform and never fabricate a response:

- date/time UTC, platform, model/search mode and locale; query ID and exact text
- run status (completed / unavailable / challenge / error), researcher mentioned (yes/no/NA), portfolio citation present (yes/no/NA), exact URL(s), other corroborating sources, query result rank if applicable, factual accuracy/notes and evidence URL or locally retained screenshot
- whether the cited URL is canonical, legacy redirect, wrong identity, or unrelated
- release commit SHA (if comparing before/after versions), measurement notes

For each platform and intent class report completed runs, mention rate (mentions / completed), portfolio citation rate (portfolio citations / completed), and accuracy among assessable mentions. Keep unavailable runs separate. Do not aggregate incompatible platforms or treat a small-sample observation as search-engine-wide ranking. Review sources and factual claims manually (namesake disambiguation, affiliation, roles, article status, dated funding figures). Re-run a few prompts at different times; AI responses are nondeterministic.

## Public technical controls

The project `robots.txt` is permissive and preserves AI-search and training permissions. Standard robots enforcement takes place at the host root; the project-level file cannot govern unrelated repositories or demonstrate bot visits. Creating or changing a root Pages repository would require explicit owner approval; no such repository is changed by this procedure.

`llms.txt` is an optional human- and machine-readable guide to official public pages, not a standardized crawler instruction or evidence of AI indexing. Canonical HTML, public links and sitemap coverage remain the primary discovery mechanisms. Validate source-level links and SEO metadata with `python .github/scripts/seo.py check`. Verify deployed expertise pages, sitemap, project robots and llms links manually in a browser (status, canonical URL, no noindex). The IndexNow workflow reports accepted URL notifications, not guaranteed indexing. Crawlers and AI search systems make their own indexing, ranking and citation decisions.

## Public-facing editorial standard

Publication, expertise, literature and portfolio pages use concise academic prose. Present research questions, verified methodology, findings, study-specific limitations, publication status, source and artifact links, and applicable licensing information. Keep internal audit dates, generic independent-verification and replication disclaimers, crawler or retrieval commentary, and editorial checklists in audit records rather than public page copy. Do not infer results, independent replication, artifact availability, or reuse rights when evidence is missing. Use clear navigation labels and formal descriptions of research and collaboration instead of conversational prompts.
