
from flask import Flask, request, session, redirect, url_for, render_template_string, send_file, flash
import sqlite3, os, csv, io, time, json
from functools import wraps
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "uceed.sqlite3"
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-before-hosting")
ADMIN_CODE = os.environ.get("ADMIN_CODE", "ADMIN")
PART_A_SECONDS = 2 * 60 * 60
PART_B_SECONDS = 60 * 60
TOTAL_SECONDS = PART_A_SECONDS + PART_B_SECONDS

def conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS candidates(code TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS answers(code TEXT NOT NULL, q INTEGER NOT NULL, value TEXT, updated REAL, PRIMARY KEY(code,q));
        CREATE TABLE IF NOT EXISTS submissions(code TEXT PRIMARY KEY, submitted REAL, partb1 REAL DEFAULT 0, partb2 REAL DEFAULT 0, notes TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS answer_key(q INTEGER PRIMARY KEY, value TEXT NOT NULL);
        """)
        c.execute("INSERT OR IGNORE INTO settings VALUES('open','0')")
        c.execute("INSERT OR IGNORE INTO settings VALUES('start_at','0')")
        c.execute("INSERT OR IGNORE INTO settings VALUES('partb_open','0')")
init()

def setting(k):
    with conn() as c:
        r=c.execute("SELECT v FROM settings WHERE k=?",(k,)).fetchone()
        return r["v"] if r else ""
def setsetting(k,v):
    with conn() as c: c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(k,str(v)))

def admin_required(fn):
    @wraps(fn)
    def inner(*a,**kw):
        if session.get("role")!="admin": return redirect(url_for("login"))
        return fn(*a,**kw)
    return inner
def candidate_required(fn):
    @wraps(fn)
    def inner(*a,**kw):
        if session.get("role")!="candidate": return redirect(url_for("login"))
        return fn(*a,**kw)
    return inner

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f2f5f9;color:#17243a;font:15px system-ui,Segoe UI,sans-serif}
header{background:#142744;color:white;padding:14px 22px;display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap}
main{max-width:1200px;margin:22px auto;padding:0 15px}.card{background:white;border:1px solid #dce3ed;border-radius:12px;padding:18px;margin-bottom:16px}
h1{font-size:24px;margin:0 0 12px}h2{font-size:19px;margin:0 0 12px}.muted{color:#68778c}.small{font-size:13px}
input,select,textarea,button{font:inherit;border-radius:8px;padding:10px;border:1px solid #cbd5e1}button{background:#2457a7;color:white;border:0;font-weight:650;cursor:pointer}button.secondary{background:#e9eef5;color:#233650}button.red{background:#b83232}
.row{display:flex;gap:9px;align-items:center;flex-wrap:wrap}.grid{display:grid;grid-template-columns:1.7fr 1fr;gap:16px}.timer{font-size:23px;font-weight:800;font-variant-numeric:tabular-nums}
.palette{display:grid;grid-template-columns:repeat(6,1fr);gap:6px}.palette a{padding:8px 0;text-align:center;background:#e9edf3;border-radius:7px;text-decoration:none;color:#26364e;font-weight:650}
.palette .answered{background:#d7f2e1;color:#145b36}.palette .review{background:#fff0c9;color:#78510a}.palette .current{outline:3px solid #79a4e8}
table{width:100%;border-collapse:collapse;min-width:620px}td,th{padding:9px;border-bottom:1px solid #e3e8ef;text-align:left}th{background:#f6f8fb}.scroll{overflow:auto}
iframe{width:100%;height:68vh;border:1px solid #d9e0e8;border-radius:8px;background:white}
@media(max-width:800px){.grid{grid-template-columns:1fr}main{margin:12px auto}.card{padding:13px}iframe{height:55vh}}
"""
def page(body, title="UCEED CBT"):
    return render_template_string("""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{{title}}</title><style>""" + STYLE + """</style></head><body><header><b>UCEED CBT · Mock Examination</b><span>{{who}}</span></header><main>""" + body + """</main></body></html>""",title=title,who=session.get("code","Practice portal"))

@app.route("/",methods=["GET","POST"])
def login():
    if request.method=="POST":
        code=request.form["code"].strip().upper()
        name=request.form.get("name","").strip()
        if code==ADMIN_CODE:
            session.clear();session["role"]="admin";session["code"]="ADMIN";return redirect(url_for("admin"))
        if not code or not name:
            flash("Enter candidate code and name.")
        else:
            with conn() as c:
                existing=c.execute("SELECT * FROM candidates WHERE code=?",(code,)).fetchone()
                if existing and existing["name"]!=name:
                    flash("That code is registered to a different name.")
                else:
                    c.execute("INSERT OR IGNORE INTO candidates(code,name) VALUES(?,?)",(code,name))
                    session.clear();session["role"]="candidate";session["code"]=code
                    return redirect(url_for("exam"))
    return page("""
    <section class="card"><h1>Candidate sign in</h1><p class="muted">Use your assigned candidate code and name. Admin uses the ADMIN code.</p>
    {% with msgs=get_flashed_messages() %}{% for m in msgs %}<p style="color:#b83232">{{m}}</p>{% endfor %}{% endwith %}
    <form method="post" class="row"><input name="code" placeholder="Candidate code" required><input name="name" placeholder="Candidate name (admin may leave blank)"><button>Continue</button></form></section>
    ""","Sign in")

def get_answers(code):
    with conn() as c: return {str(r["q"]):json.loads(r["value"]) for r in c.execute("SELECT q,value FROM answers WHERE code=?",(code,)) if r["value"]}

@app.route("/exam")
@candidate_required
def exam():
    if setting("open")!="1": return page("<div class='card'><h1>Exam not open</h1><p>The administrator has not started the examination.</p><a href='/'>Return</a></div>")
    code=session["code"]
    start=float(setting("start_at") or 0)
    elapsed=time.time()-start
    if elapsed>=TOTAL_SECONDS:
        return redirect(url_for("finish"))
    partb=elapsed>=PART_A_SECONDS
    q=int(request.args.get("q",1))
    q=max(1,min(59,q))
    if not partb and q>57:q=57
    if partb and q<58:q=58
    answers=get_answers(code)
    # Page mapping from the uploaded 2026 PDF: NAT 4-10, MSQ 11-17, MCQ 18-30, Part B 31-32.
    page_map = {1:4,2:5,3:5,4:6,5:6,6:7,7:7,8:8,9:8,10:9,11:9,12:10,13:10,14:10,
                15:11,16:12,17:12,18:13,19:13,20:14,21:14,22:14,23:14,24:15,25:15,
                26:16,27:16,28:17,29:17,30:18,31:18,32:19,33:20,34:20,35:20,
                36:21,37:21,38:22,39:22,40:23,41:23,42:24,43:24,44:25,45:25,
                46:26,47:26,48:26,49:27,50:27,51:28,52:28,53:29,54:29,55:30,56:30,57:30,
                58:31,59:32}
    pdfpage = page_map[q]
    val=answers.get(str(q),"")
    if isinstance(val,list): val=",".join(val)
    if q<=14: control=f'<input name="value" type="number" step="any" value="{val}" placeholder="Enter numerical answer">'
    elif q<=29:
        control=''.join(f'<label style="display:block;padding:7px"><input type="checkbox" name="value" value="{o}" {"checked" if o in str(val).split(",") else ""}> Option {o}</label>' for o in "ABCD")
    elif q<=57:
        control=''.join(f'<label style="display:block;padding:7px"><input type="radio" name="value" value="{o}" {"checked" if val==o else ""}> Option {o}</label>' for o in "ABCD")
    else:
        control='<p class="muted">Complete the drawing/design response in your physical answer book, as in the official paper. The administrator will enter the rubric score.</p>'
    with conn() as c:
        submitted=c.execute("SELECT 1 FROM submissions WHERE code=?",(code,)).fetchone()
    if submitted:return redirect(url_for("finish"))
    if partb: starttimer=max(0,TOTAL_SECONDS-elapsed)
    else: starttimer=max(0,PART_A_SECONDS-elapsed)
    return page(f"""
    <div class="card" style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap"><div><h1>{'Part B · Drawing and Design' if partb else 'Part A · Objective questions'}</h1><span class="muted">Candidate {code} · Question {q} of 59</span></div><div><div class="small muted">Section time remaining</div><div class="timer" id="timer"></div></div></div>
    <div class="grid"><section class="card"><h2>Question {q}</h2><p class="muted small">Original UCEED 2026 paper page {pdfpage}. Use the source page below for the exact question and diagram.</p>
    <iframe src="/static/uceed_2026_paper.pdf#page={pdfpage}&toolbar=0&navpanes=0"></iframe>
    <form method="post" action="/save/{q}" class="card"><h3>Your response</h3>{control}<div class="row"><button>Save response</button><a href="/exam?q={max(1,q-1)}"><button type="button" class="secondary">Previous</button></a><a href="/exam?q={min(59,q+1)}"><button type="button" class="secondary">Next</button></a></div></form>
    <form method="post" action="/mark/{q}"><button class="secondary">Toggle mark for review</button></form></section>
    <aside class="card"><h2>Question palette</h2><div class="palette">{''.join(f'<a class="{ "answered" if str(i) in answers and answers[str(i)] not in ("",[]) else ""}" href="/exam?q={i}">{i}</a>' for i in range(1,60))}</div><hr><form method="post" action="/submit"><button class="red">Submit examination</button></form><p class="small muted">Responses save to the shared server when you press Save response.</p></aside></div>
    <script>let t={int(starttimer)};function tick(){{let h=Math.floor(t/3600),m=Math.floor(t%3600/60),s=t%60;document.getElementById('timer').textContent=[h,m,s].map(x=>String(x).padStart(2,'0')).join(':');if(t>0)t--;else location.reload()}}tick();setInterval(tick,1000)</script>
    ""","Examination")

@app.post("/save/<int:q>")
@candidate_required
def save_answer(q):
    v=request.form.getlist("value") if q<=29 and q>=15 else request.form.get("value","")
    with conn() as c:c.execute("INSERT OR REPLACE INTO answers VALUES(?,?,?,?)",(session["code"],q,json.dumps(v),time.time()))
    return redirect(url_for("exam",q=min(59,q+1)))

@app.post("/mark/<int:q>")
@candidate_required
def mark(q):
    # Review state stored in a separate answer sentinel, preserving candidate's answer.
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO answers VALUES(?,?,?,?)",(session["code"],1000+q,json.dumps("REVIEW"),time.time()))
    return redirect(url_for("exam",q=q))

@app.post("/submit")
@candidate_required
def submit():
    with conn() as c:c.execute("INSERT OR REPLACE INTO submissions(code,submitted) VALUES(?,?)",(session["code"],time.time()))
    return redirect(url_for("finish"))

@app.route("/finish")
@candidate_required
def finish():
    return page("<div class='card'><h1>Response submitted</h1><p>Your saved response sheet is recorded. The administrator will publish results after evaluation.</p><a href='/'>Exit</a></div>","Submitted")

def evaluate(code):
    ans=get_answers(code);score=0;attempt=0;graded=0;by={"NAT":0,"MSQ":0,"MCQ":0}
    with conn() as c: keys={str(r["q"]):r["value"] for r in c.execute("SELECT * FROM answer_key")}
    for q in range(1,58):
        k=keys.get(str(q))
        if k is None:continue
        graded+=1;v=ans.get(str(q),"")
        if v=="" or v==[]:mark=0
        else:
            attempt+=1
            if q<=14:mark=4 if abs(float(v)-float(k))<1e-9 else 0
            elif q<=29:
                correct=sorted(x.strip().upper() for x in k.split(",") if x.strip())
                chosen=sorted(v if isinstance(v,list) else [])
                subset=all(x in correct for x in chosen)
                if chosen==correct:mark=4
                elif subset and len(correct)==4 and len(chosen)==3:mark=3
                elif subset and len(correct)>=3 and len(chosen)==2:mark=2
                elif subset and len(correct)>=2 and len(chosen)==1:mark=1
                else:mark=-1
            else:mark=3 if v==k.strip().upper() else -0.71
        score+=mark;by["NAT" if q<=14 else "MSQ" if q<=29 else "MCQ"]+=mark
    with conn() as c:
        s=c.execute("SELECT partb1,partb2 FROM submissions WHERE code=?",(code,)).fetchone()
    b1=float(s["partb1"] or 0) if s else 0;b2=float(s["partb2"] or 0) if s else 0
    return score,attempt,graded,by,b1,b2

@app.route("/admin")
@admin_required
def admin():
    with conn() as c:
        people=c.execute("SELECT * FROM candidates ORDER BY code").fetchall()
        keys={r["q"]:r["value"] for r in c.execute("SELECT * FROM answer_key")}
        subs={r["code"]:r for r in c.execute("SELECT * FROM submissions")}
    rows=[]
    for p in people:
        s,a,g,b,b1,b2=evaluate(p["code"])
        rows.append((p,s,a,g,b,b1,b2, p["code"] in subs))
    rows.sort(key=lambda x:x[1]+x[5]+x[6],reverse=True)
    htmlrows="".join(f"<tr><td>{i+1}</td><td>{r[0]['code']} · {r[0]['name']}</td><td>{r[1]:.2f}/200*</td><td>{r[5]+r[6]:.1f}/100</td><td>{r[1]+r[5]+r[6]:.2f}/300</td><td>{r[2]}</td><td>{'Submitted' if r[7] else 'In progress'}</td></tr>" for i,r in enumerate(rows))
    keyrows="".join(f"<tr><td>{q}</td><td>{'NAT' if q<=14 else 'MSQ' if q<=29 else 'MCQ'}</td><td><input name='k{q}' value='{keys.get(q,'')}' placeholder='{'number' if q<=14 else 'A,B,C,D'}'></td></tr>" for q in range(1,58))
    candidates="".join(f"<tr><td>{p['code']}</td><td>{p['name']}</td><td><form method='post' action='/admin/score/{p['code']}' class='row'><input name='b1' type='number' min='0' max='50' step='.5' placeholder='Q58 /50'><input name='b2' type='number' min='0' max='50' step='.5' placeholder='Q59 /50'><input name='notes' placeholder='Rubric notes'><button>Save Part B</button></form></td></tr>" for p in people)
    return page(f"""
    <div class="card"><h1>Administrator dashboard</h1><p>Exam status: <b>{'OPEN' if setting('open')=='1' else 'CLOSED'}</b> · Candidate count: {len(people)}</p>
    <div class="row"><form method="post" action="/admin/start"><button>Start / reset exam clock</button></form><form method="post" action="/admin/close"><button class="red">Close exam</button></form><a href="/admin/export"><button class="secondary">Export results CSV</button></a></div></div>
    <div class="card"><h2>Add candidate</h2><form method="post" action="/admin/add" class="row"><input name="code" placeholder="Code e.g. U001" required><input name="name" placeholder="Candidate name" required><button>Add candidate</button></form></div>
    <div class="card"><h2>Verified answer key</h2><p class="muted small">Only enter keys checked against the official paper/solution. MSQ format: A,C. Blank key items are excluded and shown as ungraded.</p><form method="post" action="/admin/key"><div class="scroll"><table><tr><th>Question</th><th>Type</th><th>Correct answer</th></tr>{keyrows}</table></div><button>Save answer key</button></form></div>
    <div class="card"><h2>Part B manual rubric scoring</h2><p class="small muted">Enter Q58 and Q59 scores after reviewing the physical answer book against the official criteria.</p><div class="scroll"><table><tr><th>Candidate</th><th>Name</th><th>Scores</th></tr>{candidates}</table></div></div>
    <div class="card"><h2>Leaderboard · rank order</h2><div class="scroll"><table><tr><th>Rank</th><th>Candidate</th><th>Part A</th><th>Part B</th><th>Total</th><th>Attempted</th><th>Status</th></tr>{htmlrows}</table></div><p class="small muted">*Part A score includes configured key items only. Ranking uses available scores; ties should be interpreted as equal rank.</p></div>
    ""","Admin")

@app.post("/admin/add")
@admin_required
def add_candidate():
    with conn() as c:c.execute("INSERT OR IGNORE INTO candidates VALUES(?,?)",(request.form["code"].strip().upper(),request.form["name"].strip()))
    return redirect(url_for("admin"))
@app.post("/admin/start")
@admin_required
def start_exam():
    setsetting("start_at",time.time());setsetting("open","1")
    with conn() as c:c.execute("DELETE FROM answers");c.execute("DELETE FROM submissions")
    return redirect(url_for("admin"))
@app.post("/admin/close")
@admin_required
def close_exam():setsetting("open","0");return redirect(url_for("admin"))
@app.post("/admin/key")
@admin_required
def key_save():
    with conn() as c:
        for q in range(1,58):
            v=request.form.get(f"k{q}","").strip().upper()
            if v:c.execute("INSERT OR REPLACE INTO answer_key VALUES(?,?)",(q,v))
            else:c.execute("DELETE FROM answer_key WHERE q=?",(q,))
    return redirect(url_for("admin"))
@app.post("/admin/score/<code>")
@admin_required
def score_partb(code):
    b1=max(0,min(50,float(request.form.get("b1") or 0)));b2=max(0,min(50,float(request.form.get("b2") or 0)))
    with conn() as c:c.execute("INSERT INTO submissions(code,submitted,partb1,partb2,notes) VALUES(?,?,?,?,?) ON CONFLICT(code) DO UPDATE SET partb1=excluded.partb1,partb2=excluded.partb2,notes=excluded.notes",(code,time.time(),b1,b2,request.form.get("notes","")))
    return redirect(url_for("admin"))
@app.route("/admin/export")
@admin_required
def export():
    out=io.StringIO();w=csv.writer(out);w.writerow(["Rank","Code","Name","Part A","Part B","Total","Attempted","Key coverage","Submitted"])
    with conn() as c: people=c.execute("SELECT * FROM candidates").fetchall()
    data=[]
    for p in people:
        s,a,g,b,b1,b2=evaluate(p["code"]);data.append((s+b1+b2,p,s,a,g,b1+b2))
    data.sort(key=lambda x:x[0],reverse=True)
    last=None;rank=0
    for idx,x in enumerate(data):
        if last is None or x[0]!=last:rank=idx+1
        last=x[0];w.writerow([rank,x[1]["code"],x[1]["name"],round(x[2],2),x[5],round(x[0],2),x[3],x[4],bool(conn_submitted(x[1]["code"]))])
    return send_file(io.BytesIO(out.getvalue().encode()),mimetype="text/csv",as_attachment=True,download_name="uceed_results.csv")
def conn_submitted(code):
    with conn() as c:return c.execute("SELECT 1 FROM submissions WHERE code=?",(code,)).fetchone()

if __name__=="__main__":
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)),debug=False)
