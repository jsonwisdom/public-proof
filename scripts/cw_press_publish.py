"""Computer Wisdom: append-only, public-source editorial transport.
Preserves the original HOLD receipts; publication is not evidence adjudication.
Only the recovered MN-IT-003 news intake is enabled for this initial proof.
"""
import argparse
import hashlib
import html
import json
import re
import subprocess
import time
import urllib.request
from pathlib import Path
from datetime import date

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "proof/press-runs"
BASE_URL = "https://press.jsonwisdom.com"
URL = ("https://www.revenue.state.mn.us/press-release/2026-12-28/"
       "minnesota-department-revenue-discovers-unauthorized-access-public-website")
RUN_ID = re.compile(r"\d{8}T\d{12}Z\Z")
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
EXCERPT = ("On December 15, the department identified potential unauthorized access "
           "to the administrative area of the public website.")

def require(condition, why):
    if not condition:
        raise ValueError(why)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def canonical(v):
    return (json.dumps(v, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()

def load(p):
    b = p.read_bytes()
    require(len(b) <= 2_000_000, "input too large")
    return b, json.loads(b)

def bounded(s, n):
    return isinstance(s,str) and 0 < len(s) <= n and not any(ord(c)<32 for c in s)

def validate(v):
    require(set(v)=={"schema","run_id","source","black_bar","garbage","authority",
                    "publication_scope","earliest_intrusion","proven_exfiltration"}, "record shape")
    require(v["schema"]=="cw-press-public-receipt-v1" and RUN_ID.fullmatch(v["run_id"]), "schema/run")
    require(v["authority"] is False and v["earliest_intrusion"] is None
            and v["proven_exfiltration"] is None, "unknowns/authority")
    require(v["publication_scope"]=="UNSIGNED_EDITORIAL_TRANSPORT_ONLY", "publication scope")
    s=v["source"]; b=v["black_bar"]; g=v["garbage"]
    require(set(s)=={"url","sha256","excerpt","days_to_announcement"} and
            s["url"]==URL and s["excerpt"]==EXCERPT and s["days_to_announcement"]==13, "source scope")
    require(set(b)=={"sha256","model","question_sha256","status"} and
            b["status"]=="DRAFT_CREATED", "black bar receipt")
    require(set(g)=={"sha256","model","title","punchline","status"} and
            g["status"]=="DRAFT_CREATED", "garbage receipt")
    for x in (s["sha256"],b["sha256"],b["question_sha256"],g["sha256"]):
        require(isinstance(x,str) and DIGEST.fullmatch(x), "bad hash")
    require(b["model"]==g["model"]=="llama3.2:3b", "actual model mismatch")
    require(bounded(g["title"],120) and bounded(g["punchline"],700), "satire shape")
    # First live proof is restricted to the independently observed harmless fictional output.
    require(g["title"]=="The Lost Request" and
            g["punchline"]=="The clerk's efficiency was matched only by his ability to lose anything that wasn't a pen.",
            "new satire outside verified public scope")
    return v

def record_from_run(run, source_pin, black_pin, garbage_pin):
    run=Path(run).resolve()
    require(RUN_ID.fullmatch(run.name), "invalid run directory")
    raw=(run/"source.html").read_bytes()
    require(len(raw)<=2_000_000 and sha(raw)==source_pin and EXCERPT.encode() in raw,
            "source capture mismatch")
    _,m=load(run/"manifest.json")
    require(m["theme"]=="bureaucracy" and len(m["records"])==1, "unexpected input manifest")
    rec=m["records"][0]
    require(rec["id"]=="MN-IT-003" and rec["url"]==URL and rec["excerpt"]==EXCERPT
            and rec["status"]=="UNKNOWN", "input scope")
    black=None
    for p in sorted(run.glob("recovery-*/black_bar.json"),reverse=True):
        bb,bo=load(p)
        if sha(bb)!=black_pin: continue
        _,rr=load(p.parent/"receipt.json")
        require(rr["lanes"]["BLACK_BAR"]["sha256"]==black_pin and
                rr["lanes"]["BLACK_BAR"]["status"]=="DRAFT_CREATED", "black bar mismatch")
        black=bo; break
    require(black is not None,"pinned Black Bar artifact missing")
    garbage=None
    for p in sorted(run.glob("garbage-recovered-*.json"),reverse=True):
        gb,go=load(p)
        if sha(gb)==garbage_pin: garbage=go; break
    require(garbage is not None,"pinned Garbage artifact missing")
    for lane,obj in (("BLACK_BAR",black),("GARBAGE",garbage)):
        require(obj["lane"]==lane and obj["schema"]=="PRESS_LANE_DRAFT_ADAPTER_V0_1"
                and obj["is_evidence"] is False and obj["verdict_rendered"] is False
                and obj["authority"] is False and obj["production"]=="HOLD", "original lane boundary")
    bp=black["payload"]
    require(len(bp["source_records"])==1, "selected source count")
    sel=bp["source_records"][0]
    require(sel["id"]=="MN-IT-003" and sel["source_url"]==URL and sel["excerpt"]==EXCERPT
            and sel["transport_sha256"]==source_pin and sel["status"]=="UNKNOWN",
            "selected source mismatch")
    start,end=sel["span"]
    require(raw[start:end]==EXCERPT.encode(),"source span mismatch")
    question=bp["editorial_question_unreviewed"]
    require(bounded(question,500),"question shape")
    gp=garbage["payload"]
    require(gp["fictional_theme"]=="bureaucracy","satire theme")
    sat=gp["draft_unreviewed"]
    return validate({"schema":"cw-press-public-receipt-v1","run_id":run.name,
        "source":{"url":URL,"sha256":source_pin,"excerpt":EXCERPT,
                  "days_to_announcement":(date(2026,12,28)-date(2026,12,15)).days},
        "black_bar":{"sha256":black_pin,"model":black["model"],
                     "question_sha256":sha(question.encode()),"status":"DRAFT_CREATED"},
        "garbage":{"sha256":garbage_pin,"model":garbage["model"],
                   "title":sat["title"],"punchline":sat["punchline"],"status":"DRAFT_CREATED"},
        "authority":False,"earliest_intrusion":None,"proven_exfiltration":None,
        "publication_scope":"UNSIGNED_EDITORIAL_TRANSPORT_ONLY"})

def page(title,body):
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
      'content="width=device-width, initial-scale=1"><title>'+html.escape(title)+'</title>'
      '<style>body{font:17px/1.65 system-ui;max-width:760px;margin:3rem auto;padding:0 1rem;'
      'background:#f7f5ef;color:#171717}h1{line-height:1.1}h2{margin-top:2rem}'
      'code{overflow-wrap:anywhere}a{color:#7a371d}blockquote{border-left:4px solid #888;'
      'margin:1rem 0;padding-left:1rem}</style><nav><a href="/">Black Bar Press</a> · '
      '<a href="/press-runs/">Press run archive</a></nav>'+body+'</html>').encode()

def article(v):
    validate(v)
    h=html.escape
    return page("Computer Wisdom press run "+v["run_id"],
        '<h1>Minnesota Revenue: 13 days from detection to announcement</h1>'
        '<p>Computer Wisdom · MN-IT-003 · Evidence-bounded editorial transport</p>'
        '<h2>Black Bar Press</h2><p>The agency publicly announced the incident December 28, 2026, '
        'after identifying possible unauthorized access December 15.</p>'
        '<p>Earliest intrusion: unknown. Data theft or exfiltration: not established by this record.</p>'
        '<blockquote>'+h(v["source"]["excerpt"])+'</blockquote><p><a href="'+h(URL,quote=True)+
        '">Original Minnesota Revenue announcement</a></p>'
        '<p>Machine research question: generated, hash preserved locally; unreviewed free text not published.</p>'
        '<h2>Garbage Press — fictional satire, not evidence</h2><h3>'+h(v["garbage"]["title"])+'</h3>'
        '<p>'+h(v["garbage"]["punchline"])+'</p><h2>Public transport receipt</h2>'
        '<p>Local source SHA-256: <code>'+v["source"]["sha256"]+'</code></p>'
        '<p>Black Bar output SHA-256: <code>'+v["black_bar"]["sha256"]+'</code></p>'
        '<p>Garbage output SHA-256: <code>'+v["garbage"]["sha256"]+'</code></p>'
        '<p>Both lanes used llama3.2:3b with the recovered editorial profiles. '
        'Unsigned transport only. No legal authority or independent validation of source authenticity is claimed.</p>'
        '<p><a href="receipt.json">Exact public receipt</a></p>')

def build_press_runs(root, out):
    folder=Path(root)/"proof/press-runs"
    target=Path(out)/"press-runs"
    target.mkdir(parents=True,exist_ok=True)
    links=[]
    for f in sorted(folder.glob("*.json"),reverse=True):
        raw,v=load(f);validate(v)
        require(f.stem==v["run_id"] and raw==canonical(v), "receipt filename/canonical bytes")
        dest=target/v["run_id"];dest.mkdir(exist_ok=True)
        (dest/"receipt.json").write_bytes(raw)
        (dest/"index.html").write_bytes(article(v))
        links.append('<li><a href="'+v["run_id"]+'/">'+v["run_id"]+'</a></li>')
    (target/"index.html").write_bytes(page("Computer Wisdom press runs",
        '<h1>Computer Wisdom press runs</h1><ul>'+''.join(links)+'</ul>'))
    print("PRESS_RUNS_BUILD_PASS",len(links))

def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()

def verify_live(v, seconds=240):
    route=BASE_URL+"/press-runs/"+v["run_id"]+"/"
    expected={"receipt.json":canonical(v),"":article(v)}
    deadline=time.monotonic()+seconds
    while True:
        try:
            for path,b in expected.items():
                req=urllib.request.Request(route+path,headers={
                    "Accept-Encoding":"identity","Cache-Control":"no-cache","User-Agent":"CW-Press-CI"})
                with urllib.request.urlopen(req,timeout=15) as r:
                    require(r.status==200 and r.read()==b,"live byte parity")
            print("PRESS_LIVE_PASS",route,"receipt",sha(expected["receipt.json"]),"HTML",sha(expected[""]))
            return
        except (OSError,ValueError):
            if time.monotonic()>=deadline: raise
            time.sleep(5)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("run",type=Path)
    p.add_argument("--source-sha",required=True)
    p.add_argument("--black-sha",required=True)
    p.add_argument("--garbage-sha",required=True)
    p.add_argument("--publish",action="store_true")
    a=p.parse_args()
    v=record_from_run(a.run,a.source_sha,a.black_sha,a.garbage_sha)
    if a.publish:
        require(git("branch","--show-current")=="main","not main")
        require(git("remote","get-url","origin").lower().rstrip("/") in
                ("https://github.com/jsonwisdom/public-proof.git","https://github.com/jsonwisdom/public-proof"),
                "unexpected repo")
        require(not git("status","--porcelain"),"working tree dirty")
        git("pull","--ff-only","origin","main")
    STORE.mkdir(parents=True,exist_ok=True)
    f=STORE/(v["run_id"]+".json");b=canonical(v)
    if f.exists(): require(f.read_bytes()==b,"immutable receipt collision")
    else:
        with f.open("xb") as stream: stream.write(b)
    print("PRESS_STAGE_PASS",f.name,sha(b))
    if a.publish:
        path=f.relative_to(ROOT).as_posix()
        git("add","--",path)
        if git("diff","--cached","--name-only"):
            git("commit","-m","Publish verified transport receipt "+v["run_id"])
            print("PRESS_COMMIT",git("rev-parse","HEAD"))
            print(git("push","origin","main"))
        verify_live(v)

if __name__=="__main__":
    main()
