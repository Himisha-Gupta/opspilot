import csv, json, os, secrets, sqlite3, re, hashlib
from contextlib import closing
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Literal
from engine import plan

app = FastAPI()
DB = os.getenv('DB_PATH','ops.db')
KEY = os.getenv('APPROVAL_KEY','')
def connect():
    db = sqlite3.connect(DB,timeout=10)
    db.row_factory = sqlite3.Row
    return db

def init():
    with closing(connect()) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS inventory(
          sku TEXT,site TEXT,supplier TEXT,stock INTEGER CHECK(stock>=0),
          daily INTEGER,price INTEGER,PRIMARY KEY(sku,site));
        CREATE TABLE IF NOT EXISTS audit(
          id INTEGER PRIMARY KEY,created TEXT DEFAULT CURRENT_TIMESTAMP,
          scenario TEXT,moves TEXT,net INTEGER);
        """)
        if not db.execute('select count(*) from inventory').fetchone()[0]:
            with open(os.getenv('SEED_CSV','inventory.csv')) as f:
                db.executemany('insert into inventory values(?,?,?,?,?,?)',list(csv.reader(f))[1:])
init()

class Scenario(BaseModel):
    supplier: Literal['Atlas','Orion']='Atlas'
    days: int = Field(ge=2,le=30,default=10)
    surge: int = Field(ge=0,le=100,default=0)

def snapshot(db,s):
    rows = db.execute('select * from inventory order by sku,site').fetchall()
    version = db.execute('select count(*) from audit').fetchone()[0]
    data = plan(rows,**s.model_dump())
    digest = hashlib.sha256(json.dumps([version,s.model_dump(),data],sort_keys=True).encode()).hexdigest()
    return dict(**data,token=digest,scenario=s.model_dump(),enabled=bool(KEY),
        history=[dict(r) for r in db.execute('select * from audit order by id desc limit 10')])

@app.get('/')
def home():
    return FileResponse('index.html')

@app.get('/health')
def health():
    with closing(connect()) as db:
        return {'rows':db.execute('select count(*) from inventory').fetchone()[0]}

@app.post('/simulate')
def simulate(s:Scenario):
    with closing(connect()) as db:
        return snapshot(db,s)

@app.post('/approve')
def approve(s:Scenario,token:str,x_approval_key:str=Header(default='')):
    if not KEY or not secrets.compare_digest(KEY.encode(),x_approval_key.encode()):
        raise HTTPException(403,'Approval key missing or invalid')
    with closing(connect()) as db, db:
        db.execute('begin immediate')
        p = snapshot(db,s)
        if token!=p['token'] or not p['moves']:
            raise HTTPException(409,'Plan changed or empty. Run simulation again.')
        for m in p['moves']:
            for site,delta in [(m['src'],-m['qty']),(m['dst'],m['qty'])]:
                db.execute('update inventory set stock=stock+? where sku=? and site=?',
                           (delta,m['sku'],site))
        db.execute('insert into audit(scenario,moves,net) values(?,?,?)',
                   (s.model_dump_json(),json.dumps(p['moves']),p['net']))
        return snapshot(db,s)

class Question(BaseModel):
    question:str=Field(min_length=1,max_length=300)
    scenario:Scenario
    saved:list[Scenario]=Field(default_factory=list,max_length=6)

@app.post('/ask')
def ask(q:Question):
    s = q.scenario
    t = q.question.lower()
    both='orion' in t and 'atlas' in t
    if not both and ('orion' in t or 'atlas' in t):
        s.supplier = 'Orion' if 'orion' in t else 'Atlas'
    for pattern,key in [(r'(\d+)\s*day','days'),(r'(\d+)\s*%','surge')]:
        match = re.search(pattern,t)
        if match:
            data = s.model_dump()
            data[key] = int(match[1])
            try:
                s = Scenario(**data)
            except ValueError:
                raise HTTPException(422,'Use 2–30 days and 0–100% extra demand.')
    from gemini import explain,summarize
    alternatives=q.saved
    if both or ('compare' in t and not alternatives):
        alternatives=[s.model_copy(update={'supplier':name}) for name in ('Atlas','Orion')]
    with closing(connect()) as db:
        db.execute('BEGIN')
        p=snapshot(db,s)
        others=[snapshot(db,a) for a in alternatives]
    answer=brief(p,others,t)
    mode,answer=explain(q.question,p,others,demand().get('monthly',[]),answer)
    return dict(**p,answer=answer,mode=mode,comparison=[summarize(x) for x in others])

@app.get('/demand')
def demand():
    try:
        with open('demand.json') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def brief(p,others,t):
    from gemini import summarize
    if others and any(w in t for w in ('compare','both','priorit','saved','versus',' vs ','difference')):
        ranked=sorted(others,key=lambda x:x['after'],reverse=True)
        def label(x):
            s=x['scenario']
            return f"{s['supplier']} {s['days']}d +{s['surge']}%"
        lines=[f"{label(x)} · ${x['after']:,} residual, ${x['net']:,} net benefit" for x in ranked]
        if len(lines)>1:
            difference=ranked[0]['after']-ranked[-1]['after']
            lines.append(f"{label(ranked[0])} leaves ${difference:,} more exposed than {label(ranked[-1])}. Review backup supply for the higher exposure first." if difference else "Residual exposure is tied.")
        return '\n'.join(lines)
    info=summarize(p)
    sites=info['remaining_by_site']
    site=max(sites,key=sites.get)
    message=f"Proposed transfers recover ${info['recovered']:,} in sales at ${p['freight']:,} freight. Estimated net benefit is ${p['net']:,}."
    if not p['after']:
        return message+" No uncovered demand remains in this scenario."
    worst=max((r for r in p['items'] if r['site']==site),key=lambda r:r['remaining']*r['price'])
    return message+f" Of ${p['after']:,} still exposed, {site} has the highest remaining exposure (${sites[site]:,}). Check backup supply for {worst['remaining']} units of {worst['sku']} there."

@app.get('/history')
def history_page():
    return FileResponse('history.html')

@app.get('/historical-data')
def historical_data():
    from pathlib import Path
    if not Path('historical.json').is_file():
        raise HTTPException(404,'Run the local Olist import to enable historical analysis.')
    return FileResponse('historical.json',media_type='application/json')
