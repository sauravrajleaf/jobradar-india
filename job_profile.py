"""Public posting evidence, not a prediction of hiring success."""
import re
import hashlib
import json
import math
import datetime as dt
import urllib.request

EXTRA_SKILLS={
 "C++":r"(?<!\w)c\+\+(?!\w)","C#":r"(?<!\w)c#(?!\w)",".NET":r"\.net\b",
 "Kotlin":r"\bkotlin\b","Scala":r"\bscala\b","Rust":r"\brust\b","Ruby":r"\bruby\b",
 "PHP":r"\bphp\b","Angular":r"\bangular\b","Vue":r"\bvue(?:\.js|js)?\b",
 "Next.js":r"\bnext\.?js\b","Express":r"\bexpress(?:\.js|js)\b","Docker":r"\bdocker\b",
 "Kubernetes":r"\bkubernetes\b|\bk8s\b","Azure":r"\bazure\b","GCP":r"\bgcp\b|google cloud",
 "MongoDB":r"\bmongodb\b","ScyllaDB":r"\bscylla(?:db)?\b","Cassandra":r"\bcassandra\b",
 "PostgreSQL":r"\bpostgres(?:ql)?\b","MySQL":r"\bmysql\b","Elasticsearch":r"\belasticsearch\b",
 "GraphQL":r"\bgraphql\b","REST":r"\brest(?:ful)?\s+(?:api|service|endpoint)s?\b",
 "Terraform":r"\bterraform\b","CI/CD":r"\bci\s*/\s*cd\b","Linux":r"\blinux\b",
 "Jenkins":r"\bjenkins\b","Git":r"\bgit\b","Testing":r"\bunit testing\b|\btest automation\b",
 "Distributed systems":r"\bdistributed systems?\b","System design":r"\bsystem design\b",
 "Spring":r"\bspring framework\b|\bspring mvc\b","React Native":r"\breact native\b",
 "Swift":r"\bswift\b","Android":r"\bandroid\b","iOS":r"\bios\b","Spark":r"\bapache spark\b",
 "Databricks":r"\bdatabricks\b","Snowflake":r"\bsnowflake\b","RabbitMQ":r"\brabbitmq\b",
 "gRPC":r"\bgrpc\b","HTML":r"\bhtml5?\b","CSS":r"\bcss3?\b","Sass":r"\bsass\b|\bscss\b"
}
REQUIRED=re.compile(r"^\s*(?:[-•*]\s*)?(?:minimum|basic|required|must.have|essential)\s+(?:qualifications|requirements|skills|experience)|^\s*(?:qualifications|requirements|what you bring|what we(?:'re| are) looking for|what you(?:'ll| will) need)\s*[:.]?\s*$",re.I)
END=re.compile(r"^\s*(?:preferred|nice.to.have|bonus|desirable|responsibilit|benefits|what we offer|about us|compensation|salary|our culture|why join)",re.I)
INLINE=re.compile(r"\b(?:must have|required|mandatory|minimum qualifications|proficien(?:t|cy)|hands.on experience|experience (?:with|in)|strong knowledge)\b",re.I)
OPTIONAL=re.compile(r"\b(?:preferred|nice.to.have|bonus|desirable|a plus|optional|not required)\b",re.I)

def evidence(title, desc, patterns):
    text=str(desc or "")
    combined=title+"\n"+text
    skills=[s for s,p in patterns.items() if re.search(p,combined,re.I)]
    required=[]; excerpts=[]; inside=False
    for line in text.splitlines():
        line=line.strip()
        if not line: continue
        if END.search(line): inside=False
        if REQUIRED.search(line): inside=True
        if OPTIONAL.search(line): continue
        if inside or INLINE.search(line):
            found=[s for s,p in patterns.items() if re.search(p,line,re.I)]
            if found:
                required.extend(found)
                excerpts.append(line[:240])
    return dict(skills=skills,requiredSkills=list(dict.fromkeys(required)),requirementEvidence=excerpts[:10],skillDataAvailable=bool(text.strip()),profileScanVersion=1)

def employment(title,desc,raw=None):
    raw=raw or {}
    fields=[raw.get(k) for k in ("employmentType","employment_type","commitment","jobType","timeType","contractType")]
    categories=raw.get("categories")
    if isinstance(categories,dict): fields.append(categories.get("commitment"))
    text="; ".join(str(x) for x in fields if x)
    sample=text+" "+title+" "+str(desc or "")[:4000]
    if re.search(r"\b(?:independent contractor|contractor|freelance|b2b contract|contract.to.hire)\b",sample,re.I): return "Contractor"
    if re.search(r"\b(?:fixed.term|temporary|contract position|contract role)\b",sample,re.I) or re.fullmatch(r"contract",text.strip(),re.I): return "Fixed-term / contract"
    if re.search(r"\bpart[ -]?time\b",text+" "+title,re.I): return "Part-time"
    if re.search(r"\b(?:permanent|regular employee|indefinite employment)\b",sample,re.I): return "Permanent"
    if re.search(r"\bfull[ -]?time\b",text+" "+title,re.I): return "Full-time (contract unspecified)"
    return "Not stated"

def duplicate_key(j):
    # Possible duplicates only; never merge unrelated requisitions automatically.
    def norm(x): return re.sub(r"[^a-z0-9]+"," ",str(x or "").lower()).strip()
    return hashlib.sha256("|".join(norm(j.get(k)) for k in ("company","title","location","mode")).encode()).hexdigest()[:24]

def annotate_duplicates(jobs):
    groups={}
    for j in jobs:
        k=duplicate_key(j); groups.setdefault(k,[]).append(j)
    for k,rows in groups.items():
        if len({j["provider"] for j in rows})>1:
            for j in rows: j["duplicateGroup"]=k; j["duplicateCount"]=len(rows)
        else:
            for j in rows: j.pop("duplicateGroup",None);j.pop("duplicateCount",None)
    return jobs

def fx_rates(previous=None):
    previous=previous or {}
    # Latest published business-day rate, not a real-time quote.
    today=dt.date.today().isoformat()
    if previous.get("checked")==today:return previous
    try:
        req=urllib.request.Request("https://api.frankfurter.dev/v1/latest?base=INR",headers={"User-Agent":"JobRadarIndia/4.0"})
        with urllib.request.urlopen(req,timeout=15) as res: data=json.load(res)
        if data.get("base")!="INR":raise ValueError("Unexpected currency base")
        rates={k:1/float(v) for k,v in data["rates"].items() if math.isfinite(float(v)) and float(v)>0}
        rates["INR"]=1
        date=dt.date.fromisoformat(data["date"]).isoformat()
        return {"date":date,"checked":today,"inrPerUnit":rates,"source":"Frankfurter reference rates"}
    except Exception:
        # A dated older rate is preferable to fabricating a rate.
        return dict(previous,checked=today) if previous.get("date") else {"checked":today,"inrPerUnit":{"INR":1},"source":"FX unavailable"}
