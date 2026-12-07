"""Published compensation only. Never infer currency, time period or CTC."""
import math
import re

CODES = {"INR","USD","EUR","GBP","CAD","AUD","SGD","AED","JPY","CHF","NZD","HKD","BRL","MXN","PLN","SEK","NOK","DKK","ZAR","PHP","IDR","MYR","THB","CNY","KRW","ILS"}
SYMBOLS={"₹":"INR","€":"EUR","£":"GBP","US$":"USD","CA$":"CAD","C$":"CAD","AU$":"AUD","A$":"AUD","S$":"SGD","$":"$ (unspecified)"}
CUR=r"(?:INR|USD|EUR|GBP|CAD|AUD|SGD|AED|JPY|CHF|NZD|HKD|BRL|MXN|PLN|SEK|NOK|DKK|ZAR|PHP|IDR|MYR|THB|CNY|KRW|ILS|US\$|CA\$|AU\$|C\$|A\$|S\$|₹|€|£|\$|Rs\.?)"
NUM=r"(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?"
SCALE=r"(?:LPA|lakhs?|lacs?|crores?|cr|L|k|m|million|thousand)"
CONTEXT=re.compile(r"\b(?:salary|compensation|base pay|base salary|annual pay|pay range|pay band|hourly rate|remuneration|CTC|package|pay transparency)\b",re.I)
EXCLUDED=re.compile(r"\b(?:sign.on|signing|referral|relocation|allowance|reimbursement|budget|benefit|bonus|equity|stock|RSU|options|funding|revenue|stipend|equipment|desk setup|one.time|wellness|home office)\b",re.I)
RANGE=re.compile(rf"(?P<c1>{CUR})?\s*(?P<n1>{NUM})\s*(?P<s1>{SCALE})?\s*(?:[-–—−]|\bto\b)\s*(?P<c2>{CUR})?\s*(?P<n2>{NUM})\s*(?P<s2>{SCALE})?\s*(?P<c3>{CUR})?(?![\w,.])",re.I)
SINGLE=re.compile(rf"(?P<c1>{CUR})\s*(?P<n1>{NUM})\s*(?P<s1>{SCALE})?(?![\w,.])|(?P<n2>{NUM})\s*(?P<s2>LPA|lakhs?|lacs?)\b",re.I)

def currency(v):
    s=str(v or "").strip()
    if s.lower().rstrip(".")=="rs": return "INR"
    return SYMBOLS.get(s.upper(),s.upper() if s.upper() in CODES else "")

def period(v):
    s=str(v or "").lower().replace("_"," ").replace("-"," ")
    if re.search(r"\b(?:year(?:ly)?|annual(?:ly)?|annum|lpa|p\.?\s*a\.?)\b|/yr\b",s): return "year"
    if re.search(r"\b(?:month(?:ly)?|p\.?\s*m\.?)\b|/mo\b",s): return "month"
    if re.search(r"\b(?:hour(?:ly)?|hr)\b|/h\b",s): return "hour"
    if re.search(r"\b(?:week(?:ly)?)\b|/wk\b",s): return "week"
    if re.search(r"\b(?:day|daily)\b",s): return "day"
    return "unspecified"

def amount(v,scale=""):
    try:
        n=float(str(v).replace(",",""))
        s=str(scale or "").lower()
        n*=100000 if s in ("l","lpa","lakh","lakhs","lac","lacs") else 10000000 if s in ("cr","crore","crores") else 1000 if s in ("k","thousand") else 1000000 if s in ("m","million") else 1
        return int(n) if math.isfinite(n) and 0<n<=1e10 else None
    except (TypeError,ValueError,OverflowError): return None

def band(lo,hi,cur,unit,kind="Salary",source="Structured",evidence="",scope=""):
    a,b=amount(lo),amount(hi)
    if not (a or b) or not cur or (a and b and a>b): return None
    return dict(min=a,max=b,currency=cur,period=unit,kind=kind,source=source,evidence=str(evidence)[:350],scope=str(scope)[:180])

def structured(obj,provider):
    if not isinstance(obj,dict): return []
    out=[]
    def add(lo,hi,c,u,kind="Salary",e="",scope=""):
        x=band(lo,hi,currency(c),period(u),kind,"Structured",e,scope)
        if x: out.append(x)
    if provider=="lever":
        x=obj.get("salaryRange") or {}
        if isinstance(x,dict): add(x.get("min"),x.get("max"),x.get("currency"),x.get("interval"))
    if provider=="ashby":
        x=obj.get("compensation") or {}
        if isinstance(x,dict):
            tiers=x.get("compensationTiers") or []
            for tier in tiers:
                if not isinstance(tier,dict): continue
                scope=tier.get("title") or tier.get("name") or ""
                for k in tier.get("components") or []:
                    if isinstance(k,dict) and k.get("compensationType")=="Salary": add(k.get("minValue"),k.get("maxValue"),k.get("currencyCode"),k.get("interval"),"Salary","",scope)
            if not out:
                for k in x.get("summaryComponents") or []:
                    if isinstance(k,dict) and k.get("compensationType")=="Salary": add(k.get("minValue"),k.get("maxValue"),k.get("currencyCode"),k.get("interval"))
    if provider=="jobicy":
        add(obj.get("salaryMin"),obj.get("salaryMax"),obj.get("salaryCurrency"),obj.get("salaryPeriod"),"Salary (Jobicy)")
    if provider=="custom":
        x=obj.get("baseSalary") or {}
        if isinstance(x,dict):
            v=x.get("value") or {}
            if isinstance(v,dict): add(v.get("minValue",v.get("value")),v.get("maxValue",v.get("value")),x.get("currency") or v.get("currency"),v.get("unitText"),"Base salary")
    return out

def text_bands(description):
    lines=[s.strip() for s in str(description or "").splitlines() if s.strip()]
    out=[]
    for i,line in enumerate(lines):
        # Nearby heading is useful for split HTML salary sections, not arbitrary prose.
        previous=lines[i-1] if i else ""
        heading=previous if len(previous)<100 and CONTEXT.search(previous) and not EXCLUDED.search(previous) else ""
        for m in list(RANGE.finditer(line)) or list(SINGLE.finditer(line)):
            g=m.groupdict()
            near=line[max(0,m.start()-115):min(len(line),m.end()+90)]
            before=line[max(0,m.start()-100):m.start()]
            # Avoid matching bonuses, stock and benefit figures. Do not infer a
            # currency for bare numbers unless LPA/lakh explicitly denotes INR.
            if not (CONTEXT.search(near) or heading or re.search(r"\bLPA\b",m.group(),re.I)): continue
            last_context=list(CONTEXT.finditer(before)); last_excluded=list(EXCLUDED.finditer(before))
            if last_excluded and (not last_context or last_excluded[-1].start()>last_context[-1].start()): continue
            if re.match(r"\s*(?:\([^)]{1,20}\)\s*)?(?:%|percent|bonus|equity|stock|RSU|allowance|stipend|reimbursement|credit)",line[m.end():],re.I): continue
            if re.search(r"\b(?:equipment|desk setup|home office|wellness|one.time|stipend|reimbursement)\b",near,re.I) and not re.search(r"\b(?:base salary|annual salary|monthly salary|salary range|CTC)\b",near,re.I): continue
            cs=[currency(g.get(k)) for k in ("c1","c2","c3") if g.get(k)]
            scales=[g.get("s1") or "",g.get("s2") or ""]
            cur=next((v for v in cs if v and v!="$ (unspecified)"),cs[0] if cs else "")
            if len(set(x for x in cs if x!="$ (unspecified)"))>1: continue
            if not cur and any(re.fullmatch(r"lpa|lakhs?|lacs?",s,re.I) for s in scales): cur="INR"
            if not cur: continue
            lo=amount(g.get("n1"),scales[0] or scales[1] if g.get("n2") else scales[0])
            hi=amount(g.get("n2"),scales[1] or scales[0])
            if not g.get("n1") or not g.get("n2"):
                val=lo or hi
                # Single amounts are exact unless explicitly "from" or "up to".
                if re.search(r"\b(?:up to|maximum|at most)\s*$",before,re.I): lo,hi=None,val
                elif re.search(r"\b(?:from|starting at|minimum|at least)\s*$",before,re.I): lo,hi=val,None
                else: lo=hi=val
            if cur=="INR" and not cs and not any(scales): continue
            unit=period(m.group()+" "+near+" "+heading)
            kind="CTC" if re.search(r"\bCTC\b",near+" "+heading,re.I) else "Base salary" if re.search(r"\bbase (?:salary|pay|compensation)\b",near+" "+heading,re.I) else "Salary"
            # Keep the original excerpt for geographic applicability and caveats.
            x=band(lo,hi,cur,unit,kind,"Posting text",near.strip(),heading)
            if x: out.append(x)
    return out

def extract(provider,obj,description):
    values=structured(obj,provider)
    if not values: values=text_bands(description)
    unique={}
    for v in values:
        k=(v["min"],v["max"],v["currency"],v["period"],v["kind"],v["scope"])
        unique.setdefault(k,v)
    return list(unique.values())[:8]
