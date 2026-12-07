"""Fetch public employer ATS feeds. No credentials or third-party aggregators."""
import concurrent.futures as cf
import datetime as dt
import html
from html.parser import HTMLParser
import json
import re
import time
import urllib.request
import urllib.error
from pathlib import Path
from compensation import extract
from job_profile import EXTRA_SKILLS, evidence as profile_evidence, employment

ROOT = Path(__file__).resolve().parent
UTC = dt.timezone.utc
TODAY = lambda: dt.datetime.now(UTC).date().isoformat()
class Text(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.parts=[]
    def handle_data(self, data): self.parts.append(data)
    def handle_starttag(self, tag, attrs):
        if tag in ('li','p','br','div','h1','h2','h3','h4'): self.parts.append('\n')
    def handle_endtag(self, tag):
        if tag in ('li','p','div'): self.parts.append('\n')
def clean(s):
    p=Text(); p.feed(html.unescape(s or '')); return re.sub(r'[ \t]+',' ',''.join(p.parts))
def date(s):
    try:
        if isinstance(s,(int,float)): return dt.datetime.fromtimestamp(s/1000,UTC).date().isoformat()
        return dt.date.fromisoformat(str(s)[:10]).isoformat()
    except (ValueError,TypeError,OverflowError): return None
INDIA = re.compile(r'\b(india|bengaluru|bangalore|hyderabad|pune|mumbai|chennai|gurugram|gurgaon|noida|new delhi|delhi|kolkata|ahmedabad|kochi|trivandrum|thiruvananthapuram|jaipur|indore|coimbatore|goa|vadodara|chandigarh|bhubaneswar|visakhapatnam|nagpur)\b',re.I)
WORLD = re.compile(r'\b(worldwide|anywhere in the world|global remote|remote worldwide|work from anywhere in the world|remote[, -]+global)\b',re.I)
ROLE = re.compile(r'\b(software|backend|back.end|front.end|frontend|full.stack|fullstack|application|platform|java|javascript|react|node\.?js|web|mobile|android|ios|api|distributed systems)\b.*\b(engineer|developer|development)\b|\b(sde|software engineer|software developer)\b',re.I)
EXCLUDE = re.compile(r'\b(staff|principal|director|manager|architect|intern|internship|lead|head|distinguished|qa|sdet|test engineer|quality assurance|sales|solutions engineer|customer success|support engineer|recruiter)\b',re.I)
EXP = re.compile(r'(?<![\d.])(\d{1,2})\s*\+?\s*(?:(?:[-–—]|\bto\b)\s*(\d{1,2})\s*\+?\s*)?\s*(?:years?|yrs?)(?:\s*\+)?\b',re.I)
SKILLS = {'Java':r'\bjava\b|\bj2ee\b|\bjvm\b','Spring Boot':r'\bspring[ -]?boot\b','Node.js':r'\bnode\.?js\b','React':r'\breact(?:js|\.js)?\b','TypeScript':r'\btypescript\b','Kafka':r'\bkafka\b','Redis':r'\bredis\b','SQL':r'\b(sql|mysql|postgresql|postgres|mssql|sql server|mariadb)\b','Vert.x':r'\bvert\.x\b','Microservices':r'\bmicroservices?\b','Python':r'\bpython\b','Go':r'\bgolang\b|\bgo programming\b','AWS':r'\baws\b','JavaScript':r'\bjavascript\b'}
SKILLS.update(EXTRA_SKILLS)

def experience(title, description, target=(3,4)):
    candidates=[]
    for m in EXP.finditer(title+'\n'+description):
        s=title+'\n'+description; start=max(s.rfind('\n',0,m.start())+1,m.start()-100,0); end=min([x for x in [s.find('\n',m.end()),m.end()+120,len(s)] if x>=0]); line=s[start:end]
        if re.search(r'\b(founded|anniversary|years ago|years old|in business|vacation|parental leave|annually)\b',line,re.I): continue
        if not (re.search(r'\b(experience|experienced|professional|commercial|working|developing|building|engineering|hands.on|minimum|relevant)\b',line,re.I) or m.start()<len(title)): continue
        broad=bool(re.search(r'\b(professional|commercial|industry|overall|total|relevant|software (?:engineering|development)|work experience|as (?:a |an )?(?:software|backend|frontend|full.stack|developer|engineer))\b',line,re.I))
        candidates.append((int(m.group(1)),int(m.group(2)) if m.group(2) else None,line.strip()[:220],broad))
    if not candidates: return 'Unknown',None,None,''
    broad=[x for x in candidates if x[3]] or candidates
    low,high,evidence,_=max(broad,key=lambda x:x[0])
    if low>target[1] or (high is not None and high<target[0]): return 'Outside',low,high,evidence
    return 'Match',low,high,evidence

def geography(location, workplace, desc):
    loc=location or ''; w=(workplace or '').lower(); combined=loc+' '+w
    if re.search(r'\bhybrid\b',combined,re.I): mode='Hybrid'
    elif re.search(r'\b(on[ -]?site|in[ -]?office|office[ -]?based)\b',combined,re.I): mode='On-site'
    elif re.search(r'\bremote\b',combined,re.I) or w=='remote': mode='Remote'
    elif re.search(r'\b(?:this (?:role|position|job) is (?:fully )?remote|remote (?:role|position|job) (?:based|in)|work remotely from India)\b',desc,re.I): mode='Remote'
    elif re.search(r'\b(?:this (?:role|position|job) is hybrid|hybrid work model|days? (?:a|per) week in (?:the )?office)\b',desc,re.I): mode='Hybrid'
    else: mode='Unspecified'
    explicit=re.search(r'\b(?:candidates|applicants|employees|you)\s+(?:must|should|need to|can)\s+(?:be |work |reside |live )?(?:based |located )?in India\b|\b(?:role|position|job)\s+(?:is )?(?:remote[, ]+)?based in India\b|\b(?:remote (?:from|in|across) India|India[- ]based (?:role|position|candidates))\b',desc,re.I)
    restriction=re.search(r'\b(?:US|U\.S\.|United States|Canada|UK|United Kingdom|Europe|EU)[ -]+only\b|\b(?:must|need to) (?:be based|be located|reside|live) in (?:the )?(?:US|U\.S\.|United States|Canada|UK|United Kingdom|Europe|EU)\b|\b(?:not (?:available|open) (?:in|to)|excluding) India\b',desc,re.I)
    if restriction and mode=='Remote': return None,None,''
    if INDIA.search(loc): return mode,'India location',loc
    if mode=='Remote' and explicit: return mode,'India stated',explicit.group(0)
    if mode=='Remote' and WORLD.search(loc): return mode,'Worldwide stated',loc
    if mode=='Remote' and (not loc or re.fullmatch(r'\s*(remote|anywhere|global|apac|asia.pacific|remote[- ,]+apac|remote[- ,]+asia)\s*',loc,re.I)): return mode,'Unverified',loc or 'Location missing'
    return None,None,''

def safe_url(s): return s if isinstance(s,str) and re.match(r'^https://[^\s]+$',s) else ''
def normalize(provider,company,token,j):
    if provider=='greenhouse':
        title=j.get('title',''); loc=(j.get('location') or {}).get('name') or '; '.join(dict.fromkeys(filter(None,[x.get('name') for x in (j.get('offices') or [])])))
        desc=clean(j.get('content','')); workplace=''; url=j.get('absolute_url'); posted=date(j.get('first_published')); updated=date(j.get('updated_at')); key=j.get('id'); career=f'https://job-boards.greenhouse.io/{token}'
    elif provider=='lever':
        c=j.get('categories') or {}; title=j.get('text',''); loc='; '.join(dict.fromkeys(filter(None,[c.get('location'),*(c.get('allLocations') or [])]))); workplace=j.get('workplaceType') or ''; desc='\n'.join([j.get('descriptionPlain') or clean(j.get('description')), *[clean(x.get('text'))+'\n'+clean(x.get('content')) for x in j.get('lists',[])],j.get('additionalPlain') or '',clean(j.get('salaryDescription',''))]); url=j.get('hostedUrl'); posted=date(j.get('createdAt')); updated=None; key=j.get('id'); career=f'https://jobs.lever.co/{token}'
    else:
        title=j.get('title',''); loc='; '.join(dict.fromkeys(filter(None,[j.get('location'),*[x.get('location') for x in j.get('secondaryLocations',[])]]))); workplace=j.get('workplaceType') or ('remote' if j.get('isRemote') else ''); desc=j.get('descriptionPlain') or clean(j.get('descriptionHtml')); url=j.get('jobUrl'); posted=date(j.get('publishedAt')); updated=None; key=j.get('id') or (url or '').rstrip('/').split('/')[-1]; career=f'https://jobs.ashbyhq.com/{token}'
        if j.get('isListed') is False: return None
    if not title or not key or not safe_url(url) or not ROLE.search(title) or EXCLUDE.search(title): return None
    mode,eligible,geo_evidence=geography(loc,workplace,desc)
    if not mode: return None
    exp,low,high,evidence=experience(title,desc,target=(2,5))
    if exp=='Outside': return None
    profile=profile_evidence(title,desc,SKILLS)
    return dict(id=f'{provider}:{token}:{key}',company=company,title=title,location=loc or 'Not stated',mode=mode,eligibility=eligible,geoEvidence=geo_evidence,experience=exp,low=low,high=high,expEvidence=evidence,skillScanVersion=2,employmentType=employment(title,desc,j),url=url,career=career,posted=posted,dateKind=('Last published' if provider=='ashby' else 'Posted') if posted else None,updated=updated,firstSeen=TODAY(),provider=provider,stale=False,compensation=extract(provider,j,desc),compensationScanVersion=2,**profile)

def get(url):
    req=urllib.request.Request(url,headers={'User-Agent':'IndiaJobRadar/1.0 (public job boards; low frequency)','Accept':'application/json'})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req,timeout=15) as r: return json.load(r)
        except urllib.error.HTTPError as exc:
            if attempt or exc.code not in (429,500,502,503,504): raise
            try: delay = min(12,max(2,int(exc.headers.get("Retry-After","3"))))
            except ValueError: delay=3
            time.sleep(delay)
        except (urllib.error.URLError,TimeoutError):
            if attempt: raise
            time.sleep(2)
def fetch(provider,company,token):
    if provider=='greenhouse': data=get(f'https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true')['jobs']
    elif provider=='ashby': data=get(f'https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=true')['jobs']
    else:
        data=[]
        for offset in range(0,20000,100):
            batch=get(f'https://api.lever.co/v0/postings/{token}?mode=json&limit=100&skip={offset}'); data.extend(batch)
            if len(batch)<100: break
            time.sleep(.3)
        else: raise RuntimeError('Pagination cap reached')
    result=[]
    for j in data:
        job=normalize(provider,company,token,j)
        if job: result.append(job)
    return result,len(data)

def main():
    sources=json.loads((ROOT/'sources.json').read_text()); path=ROOT/'site'/'jobs.js'
    old=json.loads(path.read_text().removeprefix('window.JOB_DATA = ').rstrip().removesuffix(';')) if path.exists() else {'jobs':[]}
    old_by_id={j['id']:j for j in old['jobs']}; jobs=[]; statuses=[]; success=0
    with cf.ThreadPoolExecutor(max_workers=6) as pool:
        futures={pool.submit(fetch,p,c,t):(p,c,t) for p,boards in sources.items() for c,t in boards.items()}
        for f in cf.as_completed(futures):
            p,c,t=futures[f]; prefix=f'{p}:{t}:'
            try:
                found,scanned=f.result(); success+=1
                for j in found:
                    if j['id'] in old_by_id: j['firstSeen']=old_by_id[j['id']]['firstSeen']
                jobs.extend(found); statuses.append(dict(company=c,provider=p,status='OK',scanned=scanned,matches=len(found)))
            except Exception as e:
                print(f'{c}: {type(e).__name__}: {e}')
                kept=[dict(j,stale=True) for j in old['jobs'] if j['id'].startswith(prefix)]; jobs.extend(kept); statuses.append(dict(company=c,provider=p,status='Failed',scanned=0,matches=len(kept)))
    if not success: raise RuntimeError('No feeds succeeded; refusing to replace last good dataset')
    old_urls={j['url'].split('?')[0]:j for j in old['jobs']}
    unique={}
    for j in jobs:
        url=j['url'].split('?')[0]
        if url in old_urls: j['firstSeen']=min(j['firstSeen'],old_urls[url]['firstSeen'])
        unique[url]=j
    payload=dict(updatedAt=dt.datetime.now(UTC).isoformat(),kind='crawl',jobs=list(unique.values()),sources=sorted(statuses,key=lambda x:x['company'].lower()))
    path.write_text('window.JOB_DATA = '+json.dumps(payload,ensure_ascii=True,separators=(',',':'))+';\n')
    print(f'{len(unique)} matches; {success}/{len(statuses)} boards fetched')
if __name__=='__main__': main()
