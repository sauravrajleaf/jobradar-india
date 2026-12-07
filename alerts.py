"""Opt-in digest. Secrets are read from Actions env, never logged or committed."""
import os,json,datetime as dt,urllib.request,smtplib,ssl
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parent
STATE=ROOT/"alert_state.json"
DATA=ROOT/"site"/"jobs.js"
DEFAULT={"Java","Spring Boot","Node.js","React","TypeScript","JavaScript","Kafka","Redis","SQL","Vert.x","Microservices"}
def qualify(j,skills,min_matches,years):
    if j.get("stale") or j.get("mode")!="Remote" or j.get("eligibility") not in ("India location","India stated","Worldwide stated"):return False
    low=j.get("low"); high=j.get("high")
    if low is None or not low<=years or high is not None and high<years:return False
    return len(set(j.get("skills",[]))&skills)>=min_matches
def message(rows):
    lines=["JobRadar: new remote matches"]
    for j in rows:
        lines.extend(["",j["company"]+" — "+j["title"],"Skills: "+", ".join(j.get("skills",[])[:8]),j["url"]])
    return "\n".join(lines)[:3900]
def telegram(text):
    token=os.environ.get("TELEGRAM_BOT_TOKEN",""); chat=os.environ.get("TELEGRAM_CHAT_ID","")
    if not token or not chat:return False
    req=urllib.request.Request("https://api.telegram.org/bot"+token+"/sendMessage",data=json.dumps({"chat_id":chat,"text":text,"disable_web_page_preview":True}).encode(),headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=15) as r:return bool(json.load(r).get("ok"))
def email(text):
    host=os.environ.get("SMTP_HOST",""); user=os.environ.get("SMTP_USER",""); pwd=os.environ.get("SMTP_PASSWORD",""); to=os.environ.get("ALERT_EMAIL","")
    if not all((host,user,pwd,to)):return False
    msg=EmailMessage();msg["Subject"]="JobRadar: new remote matches";msg["From"]=user;msg["To"]=to;msg.set_content(text)
    with smtplib.SMTP_SSL(host,465,timeout=15,context=ssl.create_default_context()) as smtp:
        smtp.login(user,pwd);smtp.send_message(msg)
    return True
def main():
    enabled={"telegram":bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID")),"email":all(os.environ.get(k) for k in ("SMTP_HOST","SMTP_USER","SMTP_PASSWORD","ALERT_EMAIL"))}
    if not any(enabled.values()):print("Job alerts not configured");return
    try:
        skills=set(filter(None,(x.strip() for x in os.environ.get("ALERT_SKILLS","").split(",")))) or DEFAULT
        minimum=max(1,min(20,int(os.environ.get("ALERT_MIN_MATCHES") or "3")));years=max(2,min(5,int(os.environ.get("ALERT_YOE") or "3")))
    except ValueError:print("Invalid alert preferences");return
    d=json.loads(DATA.read_text().strip().removeprefix("window.JOB_DATA = ").removesuffix(";"))
    state=json.loads(STATE.read_text()) if STATE.exists() else {}
    now=dt.datetime.now(dt.timezone.utc);cut=(now-dt.timedelta(hours=48)).date().isoformat()
    candidates=[j for j in d["jobs"] if qualify(j,skills,minimum,years) and str(j.get("firstSeen",""))>=cut and urlparse(j.get("url","")).scheme=="https"]
    candidates.sort(key=lambda j:(str(j.get("firstSeenAt","")),len(set(j.get("skills",[]))&skills)),reverse=True)
    for name,send in (("telegram",telegram),("email",email)):
        if not enabled[name]:continue
        seen=set(state.get(name,[])); new=[j for j in candidates if j["id"] not in seen][:8]
        if not new:continue
        try:
            if send(message(new)):
                seen.update(j["id"] for j in new);state[name]=sorted(seen)[-10000:];print(name+" digest delivered")
        except Exception:print(name+" delivery failed; check configured secrets")
    STATE.write_text(json.dumps(state,separators=(",",":"))+"\n")
if __name__=="__main__":main()
