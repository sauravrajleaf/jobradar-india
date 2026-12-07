"""Phase 2: import and validate ATS boards, then refresh India-relevant jobs.

Directory attribution: LastRound AI, ATS Company Directory (August 2026),
CC BY 4.0, https://lastroundai.com/blog/salary-transparency-study-2026
https://github.com/fyrosofttech/lastroundai-hiring-data/tree/main/ats-directory

The same fetched feed validates a candidate and supplies its initial jobs.
State and last good job data are persisted in the repository by one workflow.
"""
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import time
import urllib.request
from collections import defaultdict, Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from extensions import fetch, extra_catalog, PROVIDERS as EXTRA_PROVIDERS
from job_profile import annotate_duplicates,fx_rates

ROOT = Path(__file__).resolve().parent
DIRECTORY = "https://raw.githubusercontent.com/fyrosofttech/lastroundai-hiring-data/main/ats-directory/lastroundai-ats-company-directory-2026-08.csv"
STATE = ROOT / "source_health.json"
CACHE = ROOT / "directory.csv"
ACTIVE = ROOT / "active_sources.json"
DATA = ROOT / "site" / "jobs.js"
PROVIDERS = {"greenhouse", "lever", "ashby"} | EXTRA_PROVIDERS
MAX_ACTIVE = 1000
DISCOVERY_BATCH = 180
REFRESH_BATCH = 220
MAX_WORKERS = 6
DAY = 86400
# Due times are lower bounds; oldest-due boards rotate if a run reaches the budget.
INTERVALS = {"remote": 1800, "india": 3600, "other": 21600, "failed": DAY}
SLUG = re.compile(r"^[A-Za-z0-9_.-]{1,180}$")

def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

def write(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(data, encoding="utf-8")
    tmp.replace(path)

def dump(path, data):
    write(path, json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n")

def now_iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()

def key(provider, token):
    return f"{provider}:{token}"

def parse_directory(raw):
    rows = csv.DictReader(io.StringIO(raw))
    if not {"ats_vendor", "company_name", "board_slug"}.issubset(rows.fieldnames or []):
        raise ValueError("Unexpected ATS directory schema")
    out = {}
    for row in rows:
        p = (row.get("ats_vendor") or "").strip().lower()
        t = (row.get("board_slug") or "").strip()
        c = (row.get("company_name") or "").strip()
        if p in PROVIDERS and SLUG.fullmatch(t) and c:
            out[key(p,t)] = {"provider":p,"token":t,"company":c[:200],"pinned":False}
    return out

def load_directory(state, now):
    last = state.get("directory_fetched_at",0)
    if not CACHE.exists() or now-last >= DAY:
        try:
            req = urllib.request.Request(DIRECTORY, headers={"User-Agent":"JobRadarIndia/2.0 directory import"})
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read(5_000_001).decode("utf-8-sig")
            if len(raw) > 5_000_000: raise ValueError("Directory exceeds size limit")
            parsed = parse_directory(raw)
            if len(parsed) < 500: raise ValueError("Directory unexpectedly small")
            write(CACHE, raw)
            state["directory_fetched_at"] = now
            state["directory_error"] = ""
        except Exception as e:
            state["directory_error"] = str(e)[:240]
            print("Directory import failed; using cached directory and curated seeds:",e)
    return parse_directory(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}

def catalog(seeds, directory):
    result = dict(directory)
    for p, companies in seeds.items():
        if p not in PROVIDERS: continue
        for c,t in companies.items():
            if SLUG.fullmatch(t):
                result[key(p,t)] = {"provider":p,"token":t,"company":c,"pinned":True}
    return result

def priority(jobs):
    eligible = [j for j in jobs if j.get("eligibility") != "Unverified"]
    if any(j.get("mode")=="Remote" for j in eligible): return "remote"
    if eligible: return "india"
    return "other"

def board_rank(k, item, health):
    h=health.get(k,{})
    # Curated seeds are never dropped; India hiring takes precedence over generic boards.
    return (0 if item["pinned"] else 1, {"remote":0,"india":1,"other":2}.get(h.get("priority"),3),
            0 if h.get("status")=="OK" else 1, k)

def active_keys(items, health, limit=MAX_ACTIVE):
    # Include curated seeds even if failing (daily retry); all other active boards
    # must have been successfully validated at least once.
    keys=[k for k,v in items.items() if v["pinned"] or health.get(k,{}).get("last_success")]
    return sorted(keys,key=lambda k:board_rank(k,items[k],health))[:limit]

def due_interval(h):
    if h.get("provider") in ("jobicy","custom"): return DAY if h.get("status")=="Failed" else 21600
    if h.get("provider") in ("workday","smartrecruiters","workable","recruitee"): return DAY if h.get("status")=="Failed" else max(3600,INTERVALS.get(h.get("priority"),21600))
    return INTERVALS["failed"] if h.get("status")=="Failed" else INTERVALS.get(h.get("priority"),21600)

def due_keys(active,health,now,budget=REFRESH_BATCH):
    due=[k for k in active if now-health.get(k,{}).get("last_checked",0)>=due_interval(health.get(k,{}))]
    # Earliest deadline first; a busy remote tier cannot permanently starve others.
    return sorted(due,key=lambda k:(health.get(k,{}).get("last_checked",0)+due_interval(health.get(k,{})),k))[:budget]

def discover_keys(items,active,health,now,budget=DISCOVERY_BATCH):
    active=set(active)
    def canonical(name):
        return re.sub(r"[^a-z0-9]","",name.lower())
    seed_names={canonical(v["company"]) for v in items.values() if v["pinned"]}
    candidates=[k for k,v in items.items() if k not in active and not v["pinned"]]
    # New boards first, then retry failed/inactive candidates after a week.
    # Probe alternate slugs of curated companies early, then interleave all vendors
    # with deterministic hashing rather than alphabetically over one provider.
    candidates=[k for k in candidates if not health.get(k) or now-health[k].get("last_checked",0)>=7*DAY]
    def rank(k):
        h=health.get(k,{})
        return (bool(h), 0 if canonical(items[k]["company"]) in seed_names else 1,
                h.get("last_checked",0),hashlib.sha256(k.encode()).hexdigest())
    return sorted(candidates,key=rank)[:budget]

def board_of(job):
    return ":".join(job["id"].split(":")[:2])

def old_payload():
    if not DATA.exists(): return {"jobs":[],"sources":[]}
    raw=DATA.read_text(encoding="utf-8").strip()
    return json.loads(raw.removeprefix("window.JOB_DATA = ").removesuffix(";"))

def scan(k,item,old_jobs,health,now):
    try:
        jobs,count=fetch(item["provider"],item["company"],item["token"])
        old_by_id={j["id"]:j for j in old_jobs}
        for j in jobs:
            prev=old_by_id.get(j["id"],{})
            j["firstSeen"]=prev.get("firstSeen",j["firstSeen"])
            j["firstSeenAt"]=prev.get("firstSeenAt") or (prev["firstSeen"]+"T00:00:00+00:00" if prev.get("firstSeen") else now_iso(now))
        h={"provider":item["provider"],"status":"OK","last_checked":now,"last_success":now,"priority":priority(jobs),"scanned":count,"matches":len(jobs)}
        if item["provider"]=="custom":
            seen={j["id"] for j in jobs}
            jobs.extend(dict(j,stale=True) for j in old_jobs if j["id"] not in seen)
        return k,jobs,h
    except Exception as e:
        jobs=[dict(j,stale=True) for j in old_jobs]
        h=dict(health,provider=item["provider"],status="Failed",last_checked=now,scanned=0,matches=len(jobs),error=f"{type(e).__name__}: {e}"[:220])
        return k,jobs,h

def main():
    now=time.time()
    state=read_json(STATE,{"boards":{}})
    health=state.setdefault("boards",{})
    directory=load_directory(state,now)
    extra=extra_catalog(state,now)
    items=catalog(read_json(ROOT/"sources.json",{}),{**extra,**directory})
    if not items: raise RuntimeError("No candidate boards")
    old=old_payload()
    old_by_id={j["id"]:j for j in old["jobs"]}
    old_by_url={j["url"].split("?")[0]:j for j in old["jobs"]}
    cached=defaultdict(list)
    for j in old["jobs"]: cached[board_of(j)].append(j)

    active=active_keys(items,health)
    # Revisit boards with legacy rows ahead of ordinary refreshes after schema
    # upgrades. Failed boards keep their cooldown; cap all work as before.
    backfill=[k for k in active if any(j.get("compensationScanVersion")!=2 or j.get("skillScanVersion")!=2 or j.get("profileScanVersion")!=1 for j in cached.get(k,[]))
              and (health.get(k,{}).get("status")!="Failed" or now-health[k].get("last_checked",0)>=DAY)]
    backfill.sort(key=lambda k:(health.get(k,{}).get("last_checked",0),k))
    refresh=backfill[:REFRESH_BATCH]
    remaining=[k for k in active if k not in set(refresh)]
    refresh+=due_keys(remaining,health,now,budget=REFRESH_BATCH-len(refresh))
    discovery=discover_keys(items,active,health,now)
    selected=list(dict.fromkeys(refresh+discovery))
    print(f"Directory {len(directory)} boards; {len(items)} total candidates; {len(refresh)} due refreshes, {len(discovery)} discovery probes")
    success=0; failed=0
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures=[pool.submit(scan,k,items[k],cached.get(k,[]),health.get(k,{}),now) for k in selected]
        for f in as_completed(futures):
            k,jobs,h=f.result(); health[k]=h; cached[k]=jobs
            if h["status"]=="OK": success+=1
            else: failed+=1; print(k,h["error"])
    # Discovery always continues even when the active set is full.
    # Relevant new boards displace generic verified boards.
    active=active_keys(items,health)
    active_set=set(active)
    if selected and success==0 and not any(health.get(k,{}).get("last_success") for k in active):
        # Keep the previous live dataset intact on an initial complete failure.
        dump(STATE,state)
        raise RuntimeError("No feeds succeeded; existing job dataset retained")

    statuses=[]; candidates=[]
    for k in active:
        v=items[k]; h=health.get(k,{})
        statuses.append(dict(company=v["company"],provider=v["provider"],token=v["token"],
            status=h.get("status","Pending"),scanned=h.get("scanned",0),matches=len(cached.get(k,[])),
            priority=h.get("priority","other"),lastChecked=now_iso(h["last_checked"]) if h.get("last_checked") else None,
            lastSuccess=now_iso(h["last_success"]) if h.get("last_success") else None,
            error=h.get("error","")))
        candidates.extend(cached.get(k,[]))
    # Keep stable identifiers where possible. Prefer fresh, known-eligible jobs
    # over stale/unverified duplicates, and preserve the earliest discovery date.
    unique={}
    for j in sorted(candidates,key=lambda j:(bool(j.get("stale")),j.get("eligibility")=="Unverified",j["id"])):
        u=j["url"].split("?")[0]
        if u in unique: continue
        prev=old_by_id.get(j["id"]) or old_by_url.get(u)
        if prev:
            j["firstSeen"]=min(j["firstSeen"],prev["firstSeen"])
            j["firstSeenAt"]=prev.get("firstSeenAt") or prev["firstSeen"]+"T00:00:00+00:00"
        unique[u]=j
    health={k:v for k,v in health.items() if k in items}
    state["boards"]=health
    tiers=Counter(health.get(k,{}).get("priority","other") for k in active if health.get(k,{}).get("status")=="OK")
    stats=dict(backfillBoards=len(backfill),salaryScanned=sum("compensation" in j for j in unique.values()),salaryPending=sum("compensation" not in j for j in unique.values()),directoryCandidates=len(directory),secondaryCandidates=len(extra),totalCandidates=len(items),
        checked=len(health),verified=sum(bool(h.get("last_success")) for h in health.values()),
        active=len(active),activeHealthy=sum(health.get(k,{}).get("status")=="OK" for k in active),
        activeLimit=MAX_ACTIVE,attemptedThisRun=len(selected),successThisRun=success,failedThisRun=failed,
        discoveredThisRun=len(discovery),tiers=dict(tiers),providerHealth={p:sum(s["provider"]==p and s["status"]=="OK" for s in statuses) for p in sorted(PROVIDERS)},directoryError=state.get("directory_error",""),
        lastRun=now_iso(now))
    payload=dict(kind="crawl",updatedAt=now_iso(now),jobs=annotate_duplicates(list(unique.values())),fx=fx_rates(old.get("fx")),
                 sources=sorted(statuses,key=lambda s:(s["company"].lower(),s["provider"])),discovery=stats)
    dump(STATE,state)
    dump(ACTIVE,[dict(items[k],priority=health.get(k,{}).get("priority","other")) for k in active])
    write(DATA,"window.JOB_DATA = "+json.dumps(payload,ensure_ascii=True,separators=(",",":"))+";\n")
    print(json.dumps(stats))
    print(f"{len(unique)} shortlisted jobs; {success} successful feeds this run")

if __name__=="__main__":
    main()
