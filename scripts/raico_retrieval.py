import json, pathlib, urllib.request, urllib.parse, urllib.error, datetime, time
root=pathlib.Path('.')
queries=json.loads((root/'data/raico-500-questions.json').read_text())['queries']
catalog=json.loads((root/'publications.csl.json').read_text())
def norm(s): return ' '.join(str(s).lower().split())
titles={norm(x['title']) for x in catalog}
dois={x['DOI'].lower() for x in catalog if x.get('DOI')}
results=[]
for q in queries[::12]:
    url='https://api.semanticscholar.org/graph/v1/paper/search?'+urllib.parse.urlencode({'query':q['query'],'limit':10,'fields':'title,externalIds,url'})
    row={'query':q['query'],'id':q['id'],'platform':'Semantic Scholar API','status':'error'}
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'RAICO research audit'}),timeout=25) as response:
            papers=json.load(response).get('data',[])
        row.update(status='completed',results=papers,portfolio_ranks=[i+1 for i,p in enumerate(papers) if norm(p.get('title')) in titles or str((p.get('externalIds') or {}).get('DOI','')).lower() in dois])
    except (OSError,ValueError) as e: row['error']=str(e)
    results.append(row)
    time.sleep(3)
done=[r for r in results if r['status']=='completed']
report={'date':datetime.datetime.now(datetime.timezone.utc).isoformat(),'evaluations':results,'completed':len(done),'attempted':len(results),'portfolio_hit_rate_at_10':sum(bool(r['portfolio_ranks']) for r in done)/len(done) if done else None,'note':'Development-set lexical scholarly retrieval, not independent AI citation testing or relevance-judged recall.'}
pathlib.Path('audit-results').mkdir(exist_ok=True)
pathlib.Path('audit-results/raico-retrieval.json').write_text(json.dumps(report,indent=2))
