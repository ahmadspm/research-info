#!/usr/bin/env python3
"""Read-only bibliographic registry audit. A positive result is indexing, not an AI citation.

Use local declared DOI/arXiv identifiers first and exact title + compatible authors
when absent. ORCID and Semantic Scholar author lists are discovery aids, not
proof that a work missing from those lists is absent from the whole index.
"""
import argparse
import concurrent.futures
import datetime as dt
import json
import os
from pathlib import Path
import re
import time
import unicodedata
import urllib.error
import urllib.parse as u
import urllib.request
from zoneinfo import ZoneInfo

ORCID = "0000-0001-9023-0851"
S2_AUTHOR = "2302681026"
OA = "https://api.openalex.org"
S2 = "https://api.semanticscholar.org/graph/v1"
CR = "https://api.crossref.org"
DC = "https://api.datacite.org"
FIELDS = "title,authors,externalIds,url,citationCount,openAccessPdf,abstract,year,publicationTypes"

def text_norm(text):
    text = unicodedata.normalize("NFKD", str(text or "").casefold())
    return "".join(x for x in text if x.isalnum())

def doi_norm(doi):
    doi = str(doi or "").strip()
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", doi, flags=re.I).casefold()

def arxiv_id(record):
    m = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?", record.get("URL", ""), re.I)
    return m.group(1) if m else None

def local_names(r):
    return [(a.get("literal") or " ".join(x for x in [a.get("given"), a.get("family")] if x))
            for a in r.get("author", [])]

def same_title(r, title):
    return bool(title and text_norm(r["title"]) == text_norm(title))

def author_agreement(r, names):
    left = {text_norm(x) for x in local_names(r) if x}
    right = {text_norm(x) for x in (names or []) if x}
    return bool(left & right)

def url(base, params=None):
    return base + ("?" + u.urlencode(params) if params else "")

def req(endpoint, body=None):
    """Return status and data; don't expose API keys or equate errors with absence."""
    headers = {"User-Agent": "ResearchPortfolioAudit/2.0", "Accept": "application/json"}
    actual = endpoint
    if endpoint.startswith(OA):
        key = os.getenv("OPENALEX_API_KEY")
        if key:
            actual += ("&" if "?" in actual else "?") + u.urlencode({"api_key": key})
    elif endpoint.startswith(S2) and os.getenv("SEMANTIC_SCHOLAR_API_KEY"):
        headers["x-api-key"] = os.environ["SEMANTIC_SCHOLAR_API_KEY"]
    if body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(body).encode()
    for attempt in range(2):
        try:
            request = urllib.request.Request(actual, headers=headers, data=body)
            with urllib.request.urlopen(request, timeout=20) as response:
                return {"status": "response", "data": json.load(response), "source": endpoint}
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {"status": "not_returned", "http_status": 404, "source": endpoint}
            if e.code in (429, 500, 502, 503, 504) and attempt == 0:
                try:
                    wait = min(20, max(2, int(e.headers.get("Retry-After", "3"))))
                except (ValueError, TypeError):
                    wait = 3
                time.sleep(wait)
                continue
            return {"status": "request_failed", "http_status": e.code, "source": endpoint}
        except (OSError, ValueError):
            if attempt == 0:
                time.sleep(1)
                continue
    return {"status": "request_failed", "source": endpoint}

def works(response, field):
    return (response.get("data") or {}).get(field, []) if response.get("status") == "response" else []

def compact_abs(x):
    inverted = x.get("abstract_inverted_index") or {}
    return " ".join(word for _, word in sorted((n, term) for term, ns in inverted.items() for n in ns)) or None

def oa_info(x):
    return {
        "id": x.get("id"), "doi": x.get("doi"), "title": x.get("title") or x.get("display_name"),
        "authors": [a.get("author", {}).get("display_name") for a in x.get("authorships", [])],
        "orcid_linked_author": any(ORCID in (a.get("author", {}).get("orcid") or "") for a in x.get("authorships", [])),
        "citation_count": x.get("cited_by_count"), "publication_year": x.get("publication_year"),
        "publication_date": x.get("publication_date"), "type": x.get("type"),
        "open_access": x.get("open_access"),
        "best_oa_location": {k: x["best_oa_location"].get(k) for k in ("landing_page_url","pdf_url","license","version","is_oa")}
                            if x.get("best_oa_location") else None,
        "abstract_available": bool(x.get("abstract_inverted_index"))
    }

def ss_info(x):
    return {
        "paper_id": x.get("paperId"), "url": x.get("url"), "title": x.get("title"),
        "external_ids": x.get("externalIds") or {},
        "authors": [a.get("name") for a in x.get("authors", [])],
        "citation_count": x.get("citationCount"), "year": x.get("year"),
        "publication_types": x.get("publicationTypes"), "open_access_pdf": x.get("openAccessPdf"),
        "abstract_available": bool(x.get("abstract"))
    }

def local_doi(r):
    return doi_norm(r.get("DOI")) or ("10.48550/arxiv." + arxiv_id(r) if arxiv_id(r) else "")

def pick_oa(r, records):
    declared = local_doi(r)
    if declared:
        found = [x for x in records if doi_norm(x.get("doi")) == declared]
        return found[0] if found else None
    found = [x for x in records if same_title(r,x.get("title") or x.get("display_name")) and author_agreement(r,oa_info(x)["authors"])]
    return found[0] if len(found) == 1 else None

def pick_ss(r, records, discovered_doi=""):
    declared = local_doi(r) or discovered_doi
    ax = arxiv_id(r)
    if declared or ax:
        found = [x for x in records if x and ((declared and doi_norm((x.get("externalIds") or {}).get("DOI")) == declared)
                 or (ax and (x.get("externalIds") or {}).get("ArXiv") == ax))]
        if found:
            return found[0]
        # A record may omit the DOI/arXiv in its metadata. Accept unique exact
        # title + compatible author only if there is no conflicting external ID.
        candidates=[]
        for x in records:
            if not x or not same_title(r,x.get("title")) or not author_agreement(r,ss_info(x)["authors"]):
                continue
            external=x.get("externalIds") or {}
            if declared and external.get("DOI") and doi_norm(external["DOI"]) != declared:
                continue
            if ax and external.get("ArXiv") and external["ArXiv"] != ax:
                continue
            candidates.append(x)
        return candidates[0] if len({x["paperId"] for x in candidates})==1 else None
    found = [x for x in records if x and same_title(r,x.get("title")) and author_agreement(r,ss_info(x)["authors"])]
    return found[0] if len({x["paperId"] for x in found}) == 1 else None

def result(response, r, raw, info, method):
    state = response.get("status")
    out = {"status": state if state != "response" else "not_returned", "source_api": response.get("source"),
           "match_method": method}
    if "http_status" in response:
        out["http_status"] = response["http_status"]
    if raw:
        metadata = info(raw)
        title = same_title(r,metadata.get("title"))
        authors = author_agreement(r,metadata.get("authors"))
        out.update({"status": "verified" if title and authors else "review_required",
                    "title_match": title, "author_overlap": authors, "metadata": metadata})
    return out

def cr_info(x):
    return {
        "doi": x.get("DOI"), "url": x.get("URL"), "title": (x.get("title") or [""])[0],
        "authors": [" ".join(z for z in [a.get("given"), a.get("family")] if z) or a.get("name") for a in x.get("author", [])],
        "container-title": (x.get("container-title") or [""])[0], "volume": x.get("volume"), "issue": x.get("issue"),
        "page": x.get("page") or x.get("article-number"), "published": x.get("published"),
        "published-online": x.get("published-online"), "published-print": x.get("published-print"),
        "citation_count": x.get("is-referenced-by-count"),
        "licenses": x.get("license", []),
        "abstract_available": bool(x.get("abstract"))
    }

def dc_info(x):
    a=x.get("attributes") or {}
    return {"doi": a.get("doi") or x.get("id"), "url": a.get("url"),
            "title": (a.get("titles") or [{}])[0].get("title"),
            "authors": [" ".join(z for z in [c.get("givenName"),c.get("familyName")] if z) or c.get("name") for c in a.get("creators",[])],
            "publication_year": a.get("publicationYear"), "resource_type": a.get("types"),
            "rights": a.get("rightsList"), "abstract_available": any(q.get("descriptionType") == "Abstract" for q in a.get("descriptions",[]))}

def orcid_match(r, response, discovered=""):
    declared=local_doi(r) or discovered
    for g in works(response,"group"):
        for s in g.get("work-summary",[]):
            title=((s.get("title") or {}).get("title") or {}).get("value")
            ids=[i.get("external-id-value") for i in (s.get("external-ids") or {}).get("external-id",[]) if i.get("external-id-type") in ("doi","arxiv")]
            id_match=bool(declared and declared in {doi_norm(i) for i in ids})
            if id_match or (same_title(r,title) and not declared):
                return {"status":"verified" if same_title(r,title) else "review_required","source_api":response["source"],
                        "match_method":"exact_identifier" if id_match else "exact_title_on_orcid_record",
                        "title":title,"external_ids":ids,"record_url":"https://orcid.org/"+ORCID,
                        "put_code":s.get("put-code")}
    return {"status":response.get("status") if response.get("status") != "response" else "not_returned",
            "source_api":response.get("source"),"match_method":"orcid_work_list"}

def source_from_cache(name, endpoint, cache_dir):
    # Only used for explicitly supplied input from the same audit. The workflow
    # doesn't pass this argument and makes fresh direct requests each week.
    if cache_dir:
        file=cache_dir/(name+".json")
        if file.is_file():
            return {"status":"response","source":endpoint,"data":json.loads(file.read_text()),"same_audit_cache":True}
    return req(endpoint)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--inventory",type=Path,default=Path("publications.csl.json"))
    ap.add_argument("--output",type=Path,default=Path("audit-results/academic-index-audit.json"))
    ap.add_argument("--evidence-output",type=Path,help="Optional LOCAL abstract source file; not for publication or redistribution.")
    ap.add_argument("--same-audit-cache",type=Path,help="Use only direct API responses already captured in this audit.")
    args=ap.parse_args()
    started=dt.datetime.now(dt.timezone.utc)
    records=json.loads(args.inventory.read_text())
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        oa_endpoint=url(OA+"/works",{"filter":"authorships.author.orcid:"+ORCID,"per-page":100})
        ss_endpoint=url(S2+"/author/"+S2_AUTHOR+"/papers",{"limit":100,"fields":FIELDS})
        orcid_endpoint="https://pub.orcid.org/v3.0/"+ORCID+"/works"
        profiles={name:pool.submit(source_from_cache,name,ep,args.same_audit_cache) for name,ep in
                  [("oa_profile",oa_endpoint),("ss_profile",ss_endpoint),("orcid",orcid_endpoint)]}
        profiles={k:v.result() for k,v in profiles.items()}
    oa_author=works(profiles["oa_profile"],"results")
    ss_author=works(profiles["ss_profile"],"data")
    print("Author list evidence:",len(oa_author),len(ss_author),flush=True)
    # OpenAlex exact direct DOI lookup for titles not in the ORCID-filtered result;
    # title fallback is used only for records without a declared identifier.
    oa_results={}
    def oa_task(r):
        raw=pick_oa(r,oa_author)
        if raw:
            return profiles["oa_profile"],raw,"exact_identifier_in_orcid_list" if local_doi(r) else "exact_title_author_in_orcid_list"
        declared=local_doi(r)
        ep=OA+"/works/https://doi.org/"+u.quote(declared,safe="/") if declared else url(OA+"/works",{"search":r["title"],"per-page":8})
        response=req(ep)
        raw=response.get("data") if declared and response.get("status")=="response" else pick_oa(r,works(response,"results"))
        if raw and declared and doi_norm(raw.get("doi")) != declared:
            raw=None
        return response,raw,"direct_identifier" if declared else "title_search_exact_title_author"
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for r,value in zip(records,pool.map(oa_task,records)):
            oa_results[r["id"]]=value
    print("OpenAlex candidate matches:",sum(bool(v[1]) for v in oa_results.values()),flush=True)
    # DOI discovered on the exact OpenAlex record, only if title and author identity agree.
    discovered={}
    for r in records:
        raw=oa_results[r["id"]][1]
        if raw and same_title(r,raw.get("title")) and author_agreement(r,oa_info(raw)["authors"]):
            discovered[r["id"]]=doi_norm(raw.get("doi"))
    batch_endpoint=url(S2+"/paper/batch",{"fields":FIELDS})
    ids={}
    for r in records:
        declared=local_doi(r)
        if arxiv_id(r):
            ids[r["id"]]="ARXIV:"+arxiv_id(r)
        elif declared or discovered.get(r["id"]):
            ids[r["id"]]="DOI:"+(declared or discovered[r["id"]])
    ss_candidates=[]
    cache=args.same_audit_cache and args.same_audit_cache/"ss_batch.json"
    checked=set()
    if cache and cache.is_file():
        previous=json.loads(cache.read_text())
        ss_candidates.extend(x for x in previous["results"] if x)
        checked.update(x.casefold() for x in previous["ids"])
    remaining=[v for v in ids.values() if v.casefold() not in checked]
    batch_response={"status":"response","source":batch_endpoint}
    if remaining:
        batch_response=req(batch_endpoint,{"ids":remaining})
        if batch_response["status"]=="response":
            ss_candidates.extend(x for x in batch_response["data"] if x)
            checked.update(x.casefold() for x in remaining)
    ss_candidates.extend(ss_author)
    def ss_task(r):
        raw=pick_ss(r,ss_candidates,discovered.get(r["id"],""))
        if raw:
            external=raw.get("externalIds") or {}
            id_match=bool((local_doi(r) or discovered.get(r["id"],"")) and doi_norm(external.get("DOI"))==(local_doi(r) or discovered.get(r["id"],"")) or arxiv_id(r) and external.get("ArXiv")==arxiv_id(r))
            return {"status":"response","source":batch_endpoint if raw not in ss_author else ss_endpoint},raw,"identifier_batch_or_author_list" if id_match else "unique_exact_title_author_list"
        ident=ids.get(r["id"])
        if ident and ident.casefold() not in checked:
            response=req(url(S2+"/paper/"+u.quote(ident,safe=":/"),{"fields":FIELDS}))
            raw=response.get("data") if response.get("status")=="response" else None
            if raw:
                return response,raw,"direct_identifier"
        response=req(url(S2+"/paper/search",{"query":r["title"],"limit":8,"fields":FIELDS}))
        raw=pick_ss(r,works(response,"data"),discovered.get(r["id"],""))
        return response,raw,"title_search_exact_identifier_or_title_author"
    # Public Semantic Scholar search endpoint is rate limited: serial fallback.
    ss_results={r["id"]:ss_task(r) for r in records}
    print("Semantic Scholar candidate matches:",sum(bool(v[1]) for v in ss_results.values()),flush=True)
    def registries(r):
        declared=local_doi(r)
        doi=declared or discovered.get(r["id"],"")
        if not doi and ss_results[r["id"]][1]:
            raw=ss_results[r["id"]][1]
            if same_title(r,raw.get("title")) and author_agreement(r,ss_info(raw)["authors"]):
                doi=doi_norm((raw.get("externalIds") or {}).get("DOI"))
        if doi:
            cr=req(CR+"/works/"+u.quote(doi,safe="/"))
            raw=(cr.get("data") or {}).get("message") if cr["status"]=="response" else None
            if raw and doi_norm(raw.get("DOI"))!=doi:
                raw=None
            method="exact_declared_identifier" if declared else "exact_discovered_candidate_doi"
        else:
            cr=req(url(CR+"/works",{"query.bibliographic":r["title"],"rows":5}))
            candidates=(cr.get("data") or {}).get("message",{}).get("items",[]) if cr["status"]=="response" else []
            candidates=[z for z in candidates if same_title(r,cr_info(z)["title"]) and author_agreement(r,cr_info(z)["authors"])]
            raw=candidates[0] if len(candidates)==1 else None
            method="exact_title_author_search"
            if raw:
                doi=doi_norm(raw.get("DOI"))
        cc=result(cr,r,raw,cr_info,method)
        if raw:
            m=cc["metadata"]
            cc["metadata_differences"]={k:{"local":r.get(k),"registry":m[k],"classification":
                 "missing_local_field" if not r.get(k) else "value_differs"} for k in ("title","container-title","volume","issue","page")
                 if m.get(k) and text_norm(m[k])!=text_norm(r.get(k))}
            if doi and not r.get("DOI"):
                cc["candidate_doi_not_in_inventory"]=m["doi"]
            local_authors=[text_norm(n) for n in local_names(r)]
            reg_authors=[text_norm(n) for n in m["authors"]]
            if local_authors and reg_authors and local_authors != reg_authors:
                cc["metadata_differences"]["author"]={"local":local_names(r),"registry":m["authors"],"classification":"review_name_order_or_spelling"}
            dates=(r.get("issued") or {}).get("date-parts",[])
            reg_dates=(m.get("published") or {}).get("date-parts",[])
            if dates and reg_dates and dates[0] != reg_dates[0][:len(dates[0])] and reg_dates[0] != dates[0][:len(reg_dates[0])]:
                cc["metadata_differences"]["issued"]={"local":dates,"registry":reg_dates,"classification":"review_version_or_date_precision"}
        if doi and cc["status"]!="verified":
            dc=req(DC+"/dois/"+u.quote(doi,safe="/"))
            d=(dc.get("data") or {}).get("data") if dc["status"]=="response" else None
            if d and doi_norm(dc_info(d)["doi"])!=doi:
                d=None
            dc_record=result(dc,r,d,dc_info,"exact_identifier")
        elif doi:
            d=None
            dc_record={"status":"not_queried","reason":"Crossref DOI verified; DataCite fallback unnecessary"}
        else:
            dc=req(url(DC+"/dois",{"query":r["title"],"page[size]":5}))
            candidates=(dc.get("data") or {}).get("data",[]) if dc["status"]=="response" else []
            candidates=[z for z in candidates if same_title(r,dc_info(z)["title"]) and author_agreement(r,dc_info(z)["authors"])]
            d=candidates[0] if len(candidates)==1 else None
            dc_record=result(dc,r,d,dc_info,"exact_title_author_search")
            if d:
                doi=doi_norm(dc_info(d)["doi"])
        if dc_record.get("status")=="verified" and doi and not r.get("DOI"):
            dc_record["candidate_doi_not_in_inventory"]=dc_record["metadata"]["doi"]
        return cc,dc_record,raw,d,doi
    # Keep requests limited and do not retry indefinitely.
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        reg_results={r["id"]:v for r,v in zip(records,pool.map(registries,records))}
    out=[]; evidence=[]
    for r in records:
        rid=r["id"]
        a_res,a,am=oa_results[rid]
        b_res,b,bm=ss_results[rid]
        c,d,rawc,rawd,doi=reg_results[rid]
        oo=result(a_res,r,a,oa_info,am)
        if a and not r.get("DOI") and a.get("doi"):
            oo["candidate_doi_not_in_inventory"]=a["doi"]
        ss=result(b_res,r,b,ss_info,bm)
        oc=orcid_match(r,profiles["orcid"],doi or discovered.get(rid,""))
        out.append({"id":rid,"title":r["title"],"doi":r.get("DOI"),"arxiv":arxiv_id(r),"local_url":r.get("URL"),
                    "openalex":oo,"semantic_scholar":ss,"crossref":c,"datacite":d,"orcid":oc,
                    "rights_review":"required"})
        e={"id":rid,"title":r["title"],"doi":r.get("DOI"),"local_url":r.get("URL"),"note":"API-returned abstracts for source review; not authorized for republication."}
        if a and oo["status"]=="verified":
            e["openalex"]={**oo["metadata"],"source_api":OA+"/works/"+a["id"].rsplit("/",1)[-1],"abstract":compact_abs(a)}
        if b and ss["status"]=="verified":
            e["semantic_scholar"]={**ss["metadata"],"source_api":url(S2+"/paper/"+b["paperId"],{"fields":FIELDS}),"abstract":b.get("abstract")}
        if rawc and c["status"]=="verified":
            e["crossref"]={**c["metadata"],"source_api":c["source_api"],"abstract":rawc.get("abstract")}
        if rawd and d["status"]=="verified":
            e["datacite"]={**d["metadata"],"source_api":d["source_api"],"abstract":next((z.get("description") for z in rawd["attributes"].get("descriptions",[]) if z.get("descriptionType")=="Abstract"),None)}
        evidence.append(e)
    stats={p:{state:sum(row[p]["status"]==state for row in out)
              for state in sorted({row[p]["status"] for row in out})}
           for p in ("openalex","semantic_scholar","crossref","datacite","orcid")}
    now=dt.datetime.now(dt.timezone.utc)
    payload={"observed_at":now.isoformat(),"audit_date_local":now.astimezone(ZoneInfo("Australia/Perth")).date().isoformat(),
             "audit_started_at":started.isoformat(),"inventory_count":len(out),"summary":stats,
             "author_lists":{"openalex":{"returned":len(oa_author),"source_api":oa_endpoint,"status":profiles["oa_profile"]["status"]},
                             "semantic_scholar":{"returned":len(ss_author),"source_api":ss_endpoint,"status":profiles["ss_profile"]["status"]},
                             "orcid":{"returned_groups":len(works(profiles["orcid"],"group")),"source_api":orcid_endpoint,"status":profiles["orcid"]["status"]}},
             "methodology":"Direct APIs only. Verified = exact known DOI/arXiv ID or unique exact title match plus compatible authors and matching title. Registry citation counts are not AI citations or indexing on other platforms. Missing or error results never prove absence. Candidate DOI not automatically adopted. Rights still require source-specific review.",
             "records":out}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(payload,indent=2,ensure_ascii=False)+"\n")
    if args.evidence_output:
        args.evidence_output.parent.mkdir(parents=True,exist_ok=True)
        args.evidence_output.write_text(json.dumps({"observed_at_utc":now.isoformat(),"records":evidence},indent=2,ensure_ascii=False)+"\n")
    print(json.dumps(stats,indent=2),flush=True)

if __name__=="__main__":
    main()
