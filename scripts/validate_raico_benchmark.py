#!/usr/bin/env python3
"""Structural checks, not scientific validation, of the public frozen evaluation split."""
import argparse
import collections
import json
import pathlib
import re
import unicodedata

def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.findall(r"\w+", text, flags=re.UNICODE))

def read(root, name):
    return json.loads((root / name).read_text(encoding="utf-8"))

def canonical_candidate(url):
    """Compare legacy frozen evaluation links with current catalog URLs without changing source records."""
    old = "https://ahmadspm.github.io/research-info/"
    return "https://ahmadmohsin.org/" + url[len(old):] if isinstance(url, str) and url.startswith(old) else url

def require(condition, message):
    if not condition:
        raise ValueError(message)

def validate(root):
    catalog = read(root, "publication-catalog.json")["items"]
    csl = read(root, "publications.csl.json")
    dev = read(root, "data/raico-500-questions.json")["queries"]
    held = read(root, "data/raico-heldout-questions.json")
    audit = read(root, "data/raico-development-review.json")
    items = held["queries"]
    urls = {x["url"] for x in catalog}
    require(len(urls) == len(csl) == held["counts"]["outputs"] == 42, "Publication inventory drift")
    require(len({x["id"] for x in csl}) == 42, "Duplicate CSL IDs")
    require(len(dev) == len({x["id"] for x in dev}) == 500, "Development count/ID failure")
    require(len({normalize(x["query"]) for x in dev}) == 500, "Development exact duplicates")
    require(all(canonical_candidate(x["candidate"]) in urls for x in dev), "Development candidate not in catalog")
    require(len(items) == len({x["id"] for x in items}) == len({normalize(x["query"]) for x in items}) == 134, "Evaluation count/ID/query failure")
    positive = [x for x in items if x.get("candidate") is not None]
    negative = [x for x in items if x["intent"] == "negative_control"]
    require(len(positive) == 126 and len(negative) == 8, "Unexpected positive/control split")
    require(held["counts"] == {"positive": 126, "negativeControls": 8, "total": 134, "outputs": 42}, "Counts inconsistent")
    require(collections.Counter(canonical_candidate(x["candidate"]) for x in positive) == collections.Counter({x: 3 for x in urls}), "Every catalog output must have three candidate questions")
    for url in urls:
        require({x["intent"] for x in positive if canonical_candidate(x["candidate"]) == url} == {"problem", "method_application", "evaluation_evidence"}, "Missing question intent: " + url)
    require(all(x.get("candidate") is None and x.get("sourceEvidenceUrl") is None for x in negative), "Controls must not contain positive mappings")
    require(all(x["split"] == "evaluation" for x in items), "Incorrect evaluation split")
    require(all(x["candidateJudgment"] == "pending_independent_review" for x in positive), "Candidate mappings must remain provisional")
    require(all(x.get("sourceEvidenceUrl", "").startswith("https://") for x in positive), "Each candidate needs an evidence or explicitly pending source pointer")
    require(all(x["sourceReviewStatus"] in {"verification_pending", "secondary_abstract_reviewed", "content_excerpt_reviewed_metadata_pending", "author_publisher_or_institutional_excerpt_reviewed"} for x in positive), "Unknown source-review status")
    require(not ({normalize(x["query"]) for x in dev} & {normalize(x["query"]) for x in items}), "Exact evaluation/development text collision")
    names = {normalize(a.get("literal") or " ".join([a.get("given", ""), a.get("family", "")])) for record in csl for a in record.get("author", [])}
    titles = {normalize(x["title"]) for x in csl}
    for item in items:
        q = normalize(item["query"])
        require(not re.search(r"(https?://|doi\s*:|\b10\.\d{4,9}/|\barxiv\s*:|orcid)", item["query"], flags=re.IGNORECASE), "Identifier or URL in prompt: " + item["id"])
        require(not any(n and " " in n and (" " + n + " ") in (" " + q + " ") for n in names), "Author name in prompt: " + item["id"])
        require(not any(t and (" " + t + " ") in (" " + q + " ") for t in titles), "Full catalog title in prompt: " + item["id"])
    require(set(x["id"] for x in audit["reviews"]) == set(x["id"] for x in dev), "Missing development-review IDs")
    require(len(audit["reviews"]) == len(dev), "Duplicate development-review IDs")
    require({canonical_candidate(x["candidate"]) for x in audit["profiles"]} == urls, "Incomplete source-review profiles")
    require(all(x["scientificRelevanceStatus"] == "pending_independent_claim_level_review" for x in audit["reviews"]), "Scientific validation must not be inferred from structural checks")
    require(audit["summary"]["fullyScientificallyValidatedQueries"] == 0, "Unsupported validation count")
    # Similar wording is useful as a warning, but short terminology overlap is legitimate.
    dev_words = [set(normalize(x["query"]).split()) for x in dev]
    overlaps = []
    for item in items:
        words = set(normalize(item["query"]).split())
        score = max((len(words & other) / len(words | other) for other in dev_words), default=0)
        if score >= 0.6:
            overlaps.append({"id": item["id"], "maxDevelopmentTokenJaccard": round(score, 3)})
    result = {"structural_status": "passed", "development_questions": 500,
              "evaluation_questions": 134, "positive_candidates": 126,
              "negative_controls": 8, "publication_outputs": 42, "exact_split_overlap": 0,
              "near_overlap_warnings": overlaps,
              "fully_scientifically_validated": 0,
              "note": "Frozen public evaluation split; not secret or crawler-proof. Candidate relevance and actual retrieval/citation performance remain untested."}
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=str(pathlib.Path(__file__).resolve().parents[1]))
    args = parser.parse_args()
    validate(pathlib.Path(args.repo_root))
