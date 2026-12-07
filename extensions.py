"""Additional permitted public sources for phases 3–6.
No authentication bypass. Public HTML crawling is bounded, same-host and robots-aware.
"""
import datetime as dt
import hashlib
import json
import re
import time
import urllib.request
import urllib.error
import urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urlparse, urljoin, quote, urlencode
from pathlib import Path
from compensation import extract
from job_profile import evidence as profile_evidence, employment
from crawl import ROLE, EXCLUDE, INDIA, clean, date, geography, experience, SKILLS, TODAY, safe_url, fetch as ats_fetch

ROOT=Path(__file__).resolve().parent
USER_AGENT="JobRadarIndia/3.0"
PROVIDERS={"workday","smartrecruiters","workable","recruitee","jobicy","custom"}
SIMPLE=re.compile(r"^[A-Za-z0-9_.-]{1,180}$")
CUSTOM={"google":("Google","https://www.google.com/about/careers/applications/jobs/results/?location=India&q=software"),
        "microsoft":("Microsoft","https://careers.microsoft.com/v2/global/en/locations/india.html")}
SECONDARY="https://raw.githubusercontent.com/ConorsCode/open-jobs-data/main/companies.json"
SECONDARY_CACHE=ROOT/"secondary_directory.json"

def request(url, payload=None, html=False):
    if urlparse(url).scheme!="https": raise ValueError("HTTPS only")
    headers={"User-Agent":USER_AGENT,"Accept":"text/html,application/xhtml+xml" if html else "application/json"}
    if payload is not None: headers["Content-Type"]="application/json"
    for attempt in range(2):
        try:
            req=urllib.request.Request(url,data=json.dumps(payload).encode() if payload is not None else None,headers=headers)
            with urllib.request.urlopen(req,timeout=15) as res:
                if urlparse(res.geturl()).scheme!="https": raise ValueError("Insecure redirect")
                if html and urlparse(res.geturl()).netloc!=urlparse(url).netloc: raise ValueError("Cross-host HTML redirect")
                raw=res.read(8_000_001)
                if len(raw)>8_000_000: raise ValueError("Response too large")
                return raw.decode("utf-8",errors="replace") if html else json.loads(raw)
        except urllib.error.HTTPError as e:
            if attempt or e.code not in (429,500,502,503,504): raise
            retry=e.headers.get("Retry-After","5")
            if retry.isdigit() and int(retry)>20: raise
            time.sleep(max(3,int(retry)) if retry.isdigit() else 5)
        except (TimeoutError,urllib.error.URLError):
            if attempt: raise
            time.sleep(3)

def allowed(url):
    p=urlparse(url)
    robot_url=f"{p.scheme}://{p.netloc}/robots.txt"
    rp=urllib.robotparser.RobotFileParser()
    try:
        raw=request(robot_url,html=True)
        rp.parse(raw.splitlines())
        return rp.can_fetch(USER_AGENT,url)
    except urllib.error.HTTPError as e:
        return e.code in (404,410)
    except Exception:
        return False

def join_text(*args):
    return "; ".join(str(v) for v in args if v)

def match_title(title):
    return bool(ROLE.search(title or "") and not EXCLUDE.search(title or ""))

def prefilter(title,loc,remote=False):
    return match_title(title) and bool(INDIA.search(loc or "") or remote or re.search(r"remote|worldwide|global|anywhere",loc or "",re.I))

def normalize(provider,token,company,title,loc,mode,desc,url,posted=None,career=None,identifier=None,source=None,date_kind="Posted",pay_data=None):
    if not match_title(title) or not safe_url(url): return None
    desc=clean(desc or "")
    work,elig,evidence=geography(loc,mode,desc)
    if not work: return None
    exp,low,high,exp_evidence=experience(title,desc,target=(2,5))
    if exp=="Outside": return None
    profile=profile_evidence(title,desc,SKILLS)
    key=identifier or hashlib.sha256(url.encode()).hexdigest()[:24]
    return dict(id=f"{provider}:{token}:{key}",company=company,title=title,location=loc or "Not stated",
      mode=work,eligibility=elig,geoEvidence=evidence,experience=exp,low=low,high=high,
      expEvidence=exp_evidence,skillScanVersion=2,employmentType=employment(title,desc,pay_data),url=url,career=career or "",posted=date(posted),
      dateKind=date_kind if date(posted) else None,updated=None,firstSeen=TODAY(),provider=provider,
      stale=False,sourceName=source or "Employer career page",directEmployer=provider!="jobicy",compensation=extract(provider,pay_data or {},desc),compensationScanVersion=2,**profile)

def workday(company,token):
    tenant,shard,site=token.split(".",2)
    if not (SIMPLE.fullmatch(tenant) and re.fullmatch(r"wd\d+",shard) and SIMPLE.fullmatch(site)): raise ValueError("Bad Workday board")
    host=f"https://{tenant}.{shard}.myworkdayjobs.com"; base=f"{host}/wday/cxs/{tenant}/{site}"
    # This is an undocumented endpoint used by public career sites; do not use it where disallowed.
    if not allowed(base+"/jobs"): raise PermissionError("Workday endpoint disallowed or robots unavailable")
    jobs=[]; seen=set(); total_count=0
    # Search India and remote separately; dedupe requisitions and use exact locations/details.
    for query in ("India","Remote"):
        offset=0
        while True:
            data=request(base+"/jobs",{"appliedFacets":{},"limit":20,"offset":offset,"searchText":query})
            rows=data["jobPostings"]; total=int(data.get("total",len(rows)))
            if total>1000: raise RuntimeError("Workday search exceeds safe pagination cap")
            for row in rows:
                path=row.get("externalPath",""); loc=row.get("locationsText",""); title=row.get("title","")
                if not path.startswith("/job/") or path in seen: continue
                seen.add(path); total_count+=1
                # Multi-location postings require detail even if first location is not India.
                if not match_title(title): continue
                if not (prefilter(title,loc) or re.search(r"\d+\s+locations|multiple",loc,re.I) or query=="India"): continue
                if not allowed(base+path): raise PermissionError("Workday detail disallowed")
                info=request(base+path)["jobPostingInfo"]
                location=join_text(info.get("location"),*(info.get("additionalLocations") or []),(info.get("country") or {}).get("descriptor"))
                url=info.get("externalUrl") or host+"/"+site+path
                j=normalize("workday",token,company,info.get("title") or title,location or loc,
                    info.get("remoteType") or "",info.get("jobDescription",""),url,info.get("startDate"),
                    host+"/"+site,info.get("jobReqId") or path,pay_data=info)
                if j: jobs.append(j)
                time.sleep(.25)
            offset+=len(rows)
            if not rows or offset>=total: break
            time.sleep(.25)
    return jobs,total_count

def smartrecruiters(company,token):
    base=f"https://api.smartrecruiters.com/v1/companies/{quote(token)}/postings"
    if not allowed(base): raise PermissionError("SmartRecruiters endpoint disallowed or robots unavailable")
    jobs=[]; offset=0; count=0
    while True:
        data=request(base+"?"+urlencode({"limit":100,"offset":offset}))
        rows=data["content"]; total=int(data.get("totalFound",len(rows)))
        if total>3000: raise RuntimeError("SmartRecruiters board exceeds safe pagination cap")
        for row in rows:
            count+=1; title=row.get("name",""); loc=row.get("location") or {}
            location=join_text(loc.get("city"),loc.get("region"),loc.get("country"),"India" if loc.get("country")=="in" else "")
            if not prefilter(title,location,loc.get("remote")): continue
            ident=row["id"]
            detail_url=base+"/"+quote(str(ident))
            if not allowed(detail_url): raise PermissionError("SmartRecruiters detail disallowed")
            detail=request(detail_url); sec=(detail.get("jobAd") or {}).get("sections") or {}
            desc="\n".join(str(v.get("text","")) for v in sec.values() if isinstance(v,dict))
            dl=detail.get("location") or loc
            location=join_text(dl.get("city"),dl.get("region"),dl.get("country"),"India" if str(dl.get("country","")).lower()=="in" else "")
            url=detail.get("postingUrl") or f"https://jobs.smartrecruiters.com/{quote(token)}/{ident}"
            j=normalize("smartrecruiters",token,company,title,location,"remote" if dl.get("remote") else "",desc,url,
                        detail.get("releasedDate") or row.get("releasedDate"),f"https://jobs.smartrecruiters.com/{quote(token)}",ident,pay_data=detail)
            if j: jobs.append(j)
            time.sleep(.3)
        offset+=len(rows)
        if not rows or offset>=total: break
        time.sleep(.3)
    return jobs,count

def workable(company,token):
    data=request(f"https://www.workable.com/api/accounts/{quote(token)}?details=true")
    rows=data["jobs"]; jobs=[]
    for row in rows:
        loc=row.get("location") or {}
        if isinstance(loc,dict):
            location=join_text(loc.get("city"),loc.get("region"),loc.get("country"),loc.get("country_name"),
                               "India" if str(loc.get("country_code","")).lower()=="in" else "")
        else: location=str(loc)
        location=join_text(location,row.get("city"),row.get("state"),row.get("country"),
                           "India" if str(row.get("country_code","")).lower()=="in" else "")
        for x in row.get("locations") or []:
            if isinstance(x,dict): location=join_text(location,x.get("city"),x.get("country_name"),x.get("country"),"India" if str(x.get("country_code","")).lower()=="in" else "")
        mode=str(row.get("workplace_type") or (loc.get("workplace_type") if isinstance(loc,dict) else "") or ("remote" if row.get("telecommuting") else "")).replace("_","-")
        desc=join_text(row.get("description"),row.get("requirements"))
        url=row.get("url") or row.get("application_url") or ""
        j=normalize("workable",token,company,row.get("title",""),location,mode,desc,url,
                    row.get("published_at"),f"https://apply.workable.com/{token}",row.get("shortcode") or row.get("id"),pay_data=row)
        if j: jobs.append(j)
    return jobs,len(rows)

def recruitee(company,token):
    data=request(f"https://{token}.recruitee.com/api/offers/")
    rows=data["offers"]; jobs=[]
    for row in rows:
        loc=join_text(row.get("city"),row.get("state_name"),row.get("country"),"India" if str(row.get("country_code","")).lower()=="in" else "")
        j=normalize("recruitee",token,company,row.get("title",""),loc,
                    str(row.get("workplace_type") or ("remote" if row.get("remote") else "")).replace("_","-"),
                    join_text(row.get("description"),row.get("requirements")),row.get("careers_url") or "",
                    row.get("published_at"),f"https://{token}.recruitee.com/",row.get("id"),pay_data=row)
        if j: jobs.append(j)
    return jobs,len(rows)

def jobicy(company,token):
    # Public API allows redisplay with credit and original Jobicy URL.
    # "Anywhere" in this feed can mean geography missing, so it is not India confirmation.
    data=request("https://jobicy.com/api/jobs?count=100&industry=dev")
    rows=data["jobs"]; jobs=[]
    for row in rows:
        location=row.get("jobGeo") or ""
        if re.fullmatch(r"anywhere|worldwide|global",location,re.I):
            location="Remote" if location.lower()=="anywhere" else location
        url=row.get("url") or ""
        if urlparse(url).netloc not in ("jobicy.com","www.jobicy.com"): continue
        j=normalize("jobicy",token,row.get("companyName") or "Unknown employer",row.get("jobTitle",""),location,
                    "remote",row.get("jobDescription") or row.get("jobExcerpt") or "",url,row.get("pubDate"),
                    "",row.get("id"),"Jobicy",date_kind="Published on Jobicy",pay_data=row)
        if j: jobs.append(j)
    return jobs,len(rows)

class Page(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.links=[]; self.json=[]; self.inside=False; self.buf=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="a" and a.get("href"): self.links.append(a["href"])
        if tag=="script" and a.get("type","").lower()=="application/ld+json":
            self.inside=True; self.buf=[]
    def handle_data(self,data):
        if self.inside: self.buf.append(data)
    def handle_endtag(self,tag):
        if tag=="script" and self.inside:
            self.inside=False
            try: self.json.append(json.loads("".join(self.buf)))
            except ValueError: pass

def postings(value):
    if isinstance(value,list):
        for v in value: yield from postings(v)
    elif isinstance(value,dict):
        typ=value.get("@type",[])
        if typ=="JobPosting" or (isinstance(typ,list) and "JobPosting" in typ): yield value
        for k in ("@graph","mainEntity","itemListElement","item"):
            if k in value: yield from postings(value[k])

def structured_job(company,token,page,root,url):
    title=page.get("title") or page.get("name") or ""
    expiry=page.get("validThrough")
    if expiry and date(expiry) and date(expiry)<TODAY(): return None
    loc=page.get("jobLocation") or []
    if isinstance(loc,dict): loc=[loc]
    locs=[]
    for x in loc:
        a=x.get("address",{}) if isinstance(x,dict) else {}
        if isinstance(a,dict):
            country=a.get("addressCountry")
            if isinstance(country,dict): country=country.get("name")
            locs.append(join_text(a.get("addressLocality"),a.get("addressRegion"),"India" if country=="IN" else country))
        elif isinstance(a,str): locs.append(a)
    req=page.get("applicantLocationRequirements") or []
    if isinstance(req,dict): req=[req]
    for x in req:
        if isinstance(x,dict): locs.append(x.get("name") or "")
    remote="remote" if str(page.get("jobLocationType","")).upper()=="TELECOMMUTE" else ""
    joburl=urljoin(url,page.get("url") or url)
    if urlparse(joburl).netloc!=urlparse(root).netloc: return None
    return normalize("custom",token,company,title,join_text(*locs),remote,page.get("description",""),joburl,page.get("datePosted"),root,pay_data=page)

def ats_link(url):
    p=urlparse(url); host=p.netloc.lower(); bits=[x for x in p.path.split("/") if x]
    if p.scheme!="https" or not bits: return None
    provider={"boards.greenhouse.io":"greenhouse","job-boards.greenhouse.io":"greenhouse",
      "jobs.lever.co":"lever","jobs.ashbyhq.com":"ashby","apply.workable.com":"workable",
      "jobs.smartrecruiters.com":"smartrecruiters"}.get(host)
    if provider and SIMPLE.fullmatch(bits[0]) and bits[0] not in ("embed","j","search"):
        return provider,bits[0]
    m=re.fullmatch(r"([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com",host)
    if m:
        site=bits[1] if len(bits)>1 and re.fullmatch(r"[a-z]{2}-[A-Z]{2}",bits[0]) else bits[0]
        if SIMPLE.fullmatch(site): return "workday",".".join([m.group(1),m.group(2),site])
    return None

def custom(company,token):
    _,root=CUSTOM[token]; host=urlparse(root).netloc
    if not allowed(root): raise PermissionError("Career page disallowed or robots unavailable")
    page=Page(); page.feed(request(root,html=True))
    found=[]; count=0; candidates=[]
    for raw in page.json:
        for obj in postings(raw):
            count+=1; j=structured_job(company,token,obj,root,root)
            if j: found.append(j)
    # Only follow recognizable job-detail URLs on the same official host.
    for href in page.links:
        u=urljoin(root,href); p=urlparse(u)
        if p.scheme=="https" and p.netloc==host and re.search(r"/(?:jobs?/results/\d+[-/]|job/\S+|jobs/\d+|careers/job/)",p.path,re.I):
            candidates.append(u.split("#")[0])
    # A partial listing page is not authoritative about closed vacancies: retain
    # previous results separately as stale rather than asserting all jobs scanned.
    for u in list(dict.fromkeys(candidates))[:20]:
        if not allowed(u): continue
        try:
            detail=Page(); detail.feed(request(u,html=True))
            for raw in detail.json:
                for obj in postings(raw):
                    count+=1; j=structured_job(company,token,obj,root,u)
                    if j: found.append(j)
        except Exception as e: print("Custom detail skipped",u,str(e)[:100])
        time.sleep(.5)
    if not count: raise RuntimeError("No JobPosting structured data found; site may require a dedicated adapter")
    return found,count

def extra_catalog(state,now):
    # Refresh second public source registry daily, falling back to attributed snapshot.
    last=state.get("secondary_fetched_at",0)
    if now-last>=86400:
        try:
            rows=request(SECONDARY)
            if not isinstance(rows,list) or len(rows)<50: raise ValueError("Unexpected secondary registry")
            SECONDARY_CACHE.write_text(json.dumps(rows,ensure_ascii=True),encoding="utf-8")
            state["secondary_fetched_at"]=now
            state["secondary_error"]=""
        except Exception as e: state["secondary_error"]=str(e)[:200]
    rows=json.loads(SECONDARY_CACHE.read_text()) if SECONDARY_CACHE.exists() else []
    items={}
    for row in rows:
        p=row.get("platform"); c=row.get("name"); t=row.get("slug")
        if p=="workday":
            wd=row.get("workday") or {}; t=".".join(str(wd.get(x,"")) for x in ("tenant","shard","site"))
        if p in PROVIDERS|{"greenhouse","lever","ashby"} and p not in ("custom","jobicy") and c and t and SIMPLE.fullmatch(t):
            # Non-ATS custom sites are only allowed via explicit seed configuration.
            items[f"{p}:{t}"]={"provider":p,"token":t,"company":c,"pinned":p in PROVIDERS}
    items["jobicy:dev"]={"provider":"jobicy","token":"dev","company":"Jobicy remote feed","pinned":True}
    for t,(c,_) in CUSTOM.items(): items[f"custom:{t}"]={"provider":"custom","token":t,"company":c,"pinned":True}
    # Discover ATS links on official company career entry pages daily, not arbitrary domains.
    if now-state.get("link_discovery_at",0)>=86400:
        links=state.setdefault("discovered_links",{})
        for _,(c,u) in CUSTOM.items():
            try:
                if not allowed(u): continue
                page=Page(); page.feed(request(u,html=True))
                for href in page.links:
                    detected=ats_link(urljoin(u,href))
                    if detected:
                        p,t=detected; links[f"{p}:{t}"]={"provider":p,"token":t,"company":c,"pinned":False}
            except Exception as e: print("Career link discovery:",c,str(e)[:100])
        state["link_discovery_at"]=now
    items.update(state.get("discovered_links",{}))
    return items

def fetch(provider,company,token):
    if provider in PROVIDERS:
        return {"workday":workday,"smartrecruiters":smartrecruiters,"workable":workable,
                "recruitee":recruitee,"jobicy":jobicy,"custom":custom}[provider](company,token)
    return ats_fetch(provider,company,token)
