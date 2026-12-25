# RAICO evaluation protocol
Primary target: relevant, accurate citation recommendations on predefined neutral research queries.
Use the question map in data/raico-question-map.json as a development set. Before evaluation, freeze a separate held-out query set with broad queries, narrowly relevant queries and negative controls. Do not include author names, titles or DOI hints. Run fresh sessions and record platform, date, query, rank, cited DOI, claim supported, relevance judgment and access status.
ACRR = completed eligible evaluations with at least one accurate and relevant portfolio citation / completed eligible evaluations. Report coverage and exclusions separately. Report retrieval recall@5 and @10 only against independently judged relevance sets; report citation accuracy separately. Do not extrapolate to global daily recommendations.
Prioritize Elicit, Consensus, Semantic Scholar, OpenAlex and Google Scholar. Existing academic-index workflow provides registry evidence only; it does not test AI recommendations.
Targets: 500 reviewed questions, 1000 independent evaluations, 25–40% ACRR on predefined closely relevant questions, 20–30% annual academic citation growth. All are ambitions, not predictions.
No unauthorized manuscript hosting, account modifications or artificial citation manipulation.
