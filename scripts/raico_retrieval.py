"""Rotating frozen-query scholarly API benchmark; never counts AI citations."""
import argparse, datetime as dt, hashlib, json, os, pathlib, re, time, unicodedata
import urllib.request, urllib.parse, urllib.error

ROOT = pathlib.Path(__file__).resolve().parents[1]
def load(path): return json.loads((ROOT / path).read_text())
def norm(s):
    return ' '.join(re.findall(r'\w+', unicodedata.normalize('NFKC', str(s or '')).casefold()))
def doi(s):
    return re.sub(r'^(https?://(dx\.)?doi\.org/|doi:\s*)', '', str(s or '').strip(), flags=re.I).lower()
def arxiv(s): return re.sub(r'v\d+$', '', str(s or '').replace('arXiv:', '').replace('https://arxiv.org/abs/', ''), flags=re.I)
def compact(p, platform):
    if platform == 'OpenAlex':
        return dict(title=p.get('title'), doi=doi(p.get('doi')), url=p.get('id'),
                    authors=[(a.get('author') or {}).get('display_name','') for a in p.get('authorships',[])],
                    platform_id=p.get('id'), arxiv=arxiv((p.get('ids') or {}).get('arxiv')))
    ext=p.get('externalIds') or {}
    return dict(title=p.get('title'),doi=doi(ext.get('DOI')),url=p.get('url'),
                authors=[a.get('name','') for a in p.get('authors',[])],platform_id=p.get('paperId'),arxiv=arxiv(ext.get('ArXiv')))
def match(p, catalog):
    for c in catalog:
        if p['doi'] and p['doi'] in c['dois']: return c['id'], 'exact DOI'
        if p['arxiv'] and p['arxiv'] in c['arxiv']: return c['id'], 'exact arXiv'
        if p['platform_id'] and p['platform_id'] in c['ids']: return c['id'], 'verified index ID'
        if norm(p['title']) == norm(c['title']) and norm(p['title']) and set(map(norm,p['authors'])) & c['authors']:
            return c['id'], 'exact normalized title and author'
    return None, None
def catalog_index():
    rows=load('publications.csl.json')
    index=load('data/academic-index-baseline-2026-12-26.json')['records']
    ix={r['id']:r for r in index}
    compiled=[]
    for r in rows:
        ev=ix.get(r['id'],{}); ids=set(); dois={doi(r.get('DOI'))}-{''}; arx=set()
        if ev.get('arxiv'): arx.add(arxiv(ev['arxiv']))
        for service in ('openalex','semantic_scholar'):
            v=ev.get(service,{})
            if v.get('status')=='verified':
                m=v.get('metadata',{}); ids.update(filter(None,[m.get('id'),m.get('paper_id')]))
                dois.update(filter(None,[doi(m.get('doi')),doi((m.get('external_ids') or {}).get('DOI'))]))
        compiled.append(dict(id=r['id'],title=r['title'],dois=dois,arxiv=arx,ids=ids,authors={norm(a.get('literal') or (a.get('given','')+' '+a.get('family',''))) for a in r.get('author',[])}))
    return compiled
def request(platform, q, k):
    if platform=='OpenAlex':
        endpoint='https://api.openalex.org/works'
        params={'search':q,'per-page':k,'select':'id,doi,title,authorships,ids'}
        if os.environ.get('OPENALEX_API_KEY'):params['api_key']=os.environ['OPENALEX_API_KEY']
        field='results'; headers={}
    else:
        endpoint='https://api.semanticscholar.org/graph/v1/paper/search'
        params={'query':q,'limit':k,'fields':'paperId,title,authors,externalIds,url'}
        field='data';headers={}
        if os.environ.get('SEMANTIC_SCHOLAR_API_KEY'):headers['x-api-key']=os.environ['SEMANTIC_SCHOLAR_API_KEY']
    public=endpoint+'?'+urllib.parse.urlencode({k:v for k,v in params.items() if k!='api_key'})
    url=endpoint+'?'+urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'RAICO scholarly retrieval research audit',**headers}),timeout=20) as response:
            payload=json.load(response)
        if field not in payload: return public,'error',[], 'Missing result field'
        return public,'completed',payload[field],None
    except urllib.error.HTTPError as e:
        return public, 'access_limited' if e.code in (401,402,403,429) else 'error', [], f'HTTP {e.code}'
    except (OSError,ValueError) as e:
        return public,'error',[],type(e).__name__
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--batch',type=int,choices=range(3));parser.add_argument('--limit',type=int);parser.add_argument('--platform',choices=['OpenAlex','Semantic Scholar'],action='append');parser.add_argument('--output',default='audit-results/raico-retrieval.json');parser.add_argument('--k',type=int,default=10)
    args=parser.parse_args()
    raw=(ROOT/'data/raico-heldout-questions.json').read_bytes(); fixed=json.loads(raw)
    pos=[q for q in fixed['queries'] if q.get('candidate')]; controls=[q for q in fixed['queries'] if not q.get('candidate')]
    # Every week one distinct question per output; all 8 controls recur.
    batch=args.batch if args.batch is not None else (dt.date.today()-dt.date(2026,12,28)).days//7%3
    selected=([q for i,q in enumerate(pos) if i%3==batch]+controls)
    if args.limit is not None:selected=selected[:args.limit]
    catalog=catalog_index(); rows=[]
    for platform in args.platform or ['OpenAlex','Semantic Scholar']:
        blocked=False
        for q in selected:
            rec={'id':q['id'],'query':q['query'],'intent':q['intent'],'specificity':q['specificity'],'candidateOutputId':q.get('candidateOutputId'),'platform':platform,'observedAt':now(),'control':not bool(q.get('candidate'))}
            if blocked:
                rec.update(status='not_attempted_access_limit',results=[]);rows.append(rec);continue
            source,status,items,error=request(platform,q['query'],args.k)
            rec.update(status=status,requestUrl=source,error=error,results=[])
            for rank,p in enumerate(items,1):
                item=compact(p,platform); c,method=match(item,catalog)
                item.update(rank=rank,portfolioOutputId=c,matchMethod=method);rec['results'].append(item)
            rec['portfolioRanks']=[p['rank'] for p in rec['results'] if p['portfolioOutputId']]
            rec['candidateRanks']=[p['rank'] for p in rec['results'] if p['portfolioOutputId'] and p['portfolioOutputId']==rec['candidateOutputId']]
            rows.append(rec)
            if status=='access_limited':blocked=True
            elif status=='completed':time.sleep(1.2)
    metrics={}
    for platform in args.platform or ['OpenAlex','Semantic Scholar']:
        allrows=[r for r in rows if r['platform']==platform];complete=[r for r in allrows if r['status']=='completed'];eligible=[r for r in complete if not r['control']];control=[r for r in complete if r['control']]
        metrics[platform]={'planned':len(allrows),'completed':len(complete),'eligibleCompleted':len(eligible),'controlCompleted':len(control),'candidateHits':sum(bool(r['candidateRanks']) for r in eligible),'portfolioHits':sum(bool(r['portfolioRanks']) for r in eligible),'controlPortfolioHits':sum(bool(r['portfolioRanks']) for r in control),'excluded':len(allrows)-len(complete)}
    report={'observedAt':now(),'kind':'scholarly API ranked retrieval, not AI recommendation','evaluationHash':hashlib.sha256(raw).hexdigest(),'batch':batch,'topK':args.k,'metrics':metrics,'evaluations':rows,'note':'Candidate hits are provisional identity-based proxies, not independently judged scientific recall. Access failures excluded. No inference about AI citations or daily academic citations.'}
    p=ROOT/args.output;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n');print(json.dumps(metrics))
if __name__=='__main__':main()
