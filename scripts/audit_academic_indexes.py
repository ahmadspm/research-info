import json, pathlib, urllib.request, urllib.parse, urllib.error, time, re, datetime, os
def get(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'ResearchPortfolioAudit/1.0'}),timeout=20) as r:
                return {'status':'found','data':json.load(r)}
        except urllib.error.HTTPError as e:
            if e.code == 404: return {'status':'not_found'}
            if e.code not in (429,500,502,503,504): return {'status':'http_error','code':e.code}
        except (OSError,ValueError): pass
        time.sleep(2**attempt)
    return {'status':'request_failed'}
def norm(s): return re.sub(r'[^\w]+','',str(s).casefold())
records=json.loads(pathlib.Path('publications.csl.json').read_text())
out=[]
for r in records:
    doi=r.get('DOI')
    row={'id':r['id'],'title':r['title'],'doi':doi,'rights_review':'required'}
    if not doi:
        row['status']='manual_identifier_review'
        out.append(row)
        continue
    encoded=urllib.parse.quote(doi,safe='')
    cross=get('https://api.crossref.org/works/'+encoded)
    row['crossref']={'status':cross['status'],'source':'https://doi.org/'+doi}
    if cross['status']=='found':
        m=cross['data']['message']
        fields={'title':(m.get('title') or [''])[0],'container-title':(m.get('container-title') or [''])[0],'volume':m.get('volume'),'issue':m.get('issue'),'page':m.get('page') or m.get('article-number')}
        row['crossref']['metadata']=fields
        row['crossref']['differences']={k:{'local':r.get(k),'registry':v} for k,v in fields.items() if v and norm(v)!=norm(r.get(k,''))}
        row['crossref']['authors']=m.get('author',[])
        row['crossref']['dates']={k:m.get(k) for k in ('published','published-online','published-print')}
        row['crossref']['licenses']=m.get('license',[])
        row['crossref']['citation_count']=m.get('is-referenced-by-count')
    time.sleep(1)
    key=os.getenv('OPENALEX_API_KEY','')
    oa=get('https://api.openalex.org/works/doi:'+encoded+('?api_key='+urllib.parse.quote(key) if key else ''))
    row['openalex']={'status':oa['status']}
    if oa['status']=='found':
        m=oa['data']
        row['openalex'].update({k:m.get(k) for k in ('id','doi','title','cited_by_count','open_access','best_oa_location')})
    time.sleep(1)
    ss=get('https://api.semanticscholar.org/graph/v1/paper/DOI:'+encoded+'?fields=title,externalIds,citationCount,openAccessPdf')
    row['semantic_scholar']={'status':ss['status']}
    if ss['status']=='found': row['semantic_scholar']['metadata']=ss['data']
    out.append(row)
    time.sleep(2)
pathlib.Path('audit-results').mkdir(exist_ok=True)
pathlib.Path('audit-results/academic-index-audit.json').write_text(json.dumps({'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'records':out,'note':'Registry evidence only; not publisher-page verification or redistribution permission. Errors are not absence.'},indent=2))
