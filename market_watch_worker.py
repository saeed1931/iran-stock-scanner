#!/usr/bin/env python3
"""Persistent TSETMC intraday collector. Observations only; no trade signals."""
from __future__ import annotations
import json, logging, os, sqlite3, time
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from typing import Optional
import requests

BASE = os.getenv("TSETMC_OLD_DATA_BASE", "https://old.tsetmc.com/tsev2/data").rstrip("/")
INIT_URL, PLUS_URL = f"{BASE}/MarketWatchInit.aspx", f"{BASE}/MarketWatchPlus.aspx"
POLL_SECONDS = max(15, int(os.getenv("POLL_SECONDS", "30")))
FULL_REFRESH_SECONDS = max(300, int(os.getenv("FULL_REFRESH_SECONDS", "21600")))
DB_PATH = Path(os.getenv("SCANNER_DB_PATH", "/var/data/market_watch.sqlite3"))
TEHRAN = ZoneInfo("Asia/Tehran")
HEADERS = {"User-Agent":"Mozilla/5.0 (compatible; IranStockScanner/1.0)","Accept":"text/plain,*/*","Referer":"https://www.tsetmc.com/"}
logging.basicConfig(level=os.getenv("LOG_LEVEL","INFO").upper(),format="%(asctime)s %(levelname)s %(message)s")
log=logging.getLogger("market-watch")

class FeedError(RuntimeError): pass

PRICE_FIELDS_23=("ins_code","isin","l18","l30","heven","pf","pc","pl","tno","tvol","tval","pmin","pmax","py","eps","bvol","visitcount","flow","cs","tmax","tmin","z","yval")
PRICE_FIELDS_26=PRICE_FIELDS_23+("predtran","buyop","cgrvalcot")
UPDATE_FIELDS=("ins_code","heven","pf","pc","pl","tno","tvol","tval","pmin","pmax")
BEST_LIMIT_FIELDS=("ins_code","number","zo","zd","pd","po","qd","qo")

@dataclass
class Quote:
    ins_code:str
    isin:str=""; l18:str=""; l30:str=""
    heven:int=0; pf:int=0; pc:int=0; pl:int=0
    tno:int=0; tvol:int=0; tval:int=0; pmin:int=0; pmax:int=0
    py:int=0; eps:float=0.0; bvol:int=0; visitcount:int=0
    flow:int=0; cs:str=""; tmax:float=0.0; tmin:float=0.0
    z:int=0; yval:str=""; predtran:float=0.0; buyop:int=0
    cgrvalcot:str=""; updated_at:str=""
    @property
    def symbol(self): return self.l18

def now_tehran(): return datetime.now(TEHRAN).isoformat(timespec="seconds")
def number(v,floating=False):
    try: return float(v or 0) if floating else int(float(v or 0))
    except (ValueError,TypeError): return 0.0 if floating else 0

def split_envelope(payload):
    parts=payload.strip().split("@")
    if len(parts)!=5: raise FeedError(f"Expected 5 @ sections, received {len(parts)}")
    return parts

def parse_price_row(raw)->Optional[Quote]:
    f=raw.strip().split(",")
    if len(f) not in (23,26) or not f[0].isdigit(): return None
    fields=PRICE_FIELDS_23 if len(f)==23 else PRICE_FIELDS_26
    values={}
    for key,value in zip(fields,f):
        if key in {"eps","tmax","tmin","predtran"}: values[key]=number(value,True)
        elif key in {"heven","pf","pc","pl","tno","tvol","tval","pmin","pmax","py","bvol","visitcount","flow","z","buyop"}: values[key]=number(value)
        else: values[key]=value
    values["updated_at"]=now_tehran()
    return Quote(**values)

def parse_update_row(raw):
    f=raw.strip().split(",")
    if len(f)!=10 or not f[0].isdigit(): return None
    return f[0],{k:number(v) for k,v in zip(UPDATE_FIELDS[1:],f[1:])}|{"updated_at":now_tehran()}

def parse_best_limits(raw):
    rows=[]
    for line in raw.split(";"):
        f=line.strip().split(",")
        if len(f)!=8 or not f[0].isdigit(): continue
        rows.append({k:number(v) for k,v in zip(BEST_LIMIT_FIELDS,f)})
    return rows

def get_text(session,url):
    last=None
    for attempt in range(4):
        try:
            r=session.get(url,headers=HEADERS,timeout=(8,25)); r.raise_for_status()
            if not r.text or "@" not in r.text: raise FeedError("Empty or malformed feed")
            return r.text
        except (requests.RequestException,FeedError) as exc:
            last=exc
            if attempt<3: time.sleep(min(2**attempt,8))
    raise FeedError(f"Feed unavailable after retries: {last}")

def connect_db():
    DB_PATH.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB_PATH,timeout=30); c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS quotes(ins_code TEXT PRIMARY KEY,payload TEXT NOT NULL,updated_at TEXT NOT NULL)")
    c.execute("""CREATE TABLE IF NOT EXISTS observations(id INTEGER PRIMARY KEY AUTOINCREMENT,observed_at TEXT NOT NULL,ins_code TEXT NOT NULL,symbol TEXT,last_price INTEGER,close_price INTEGER,day_high INTEGER,upper_limit REAL,value INTEGER,volume INTEGER,trades INTEGER,feed_heven INTEGER)""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_obs_code_time ON observations(ins_code,observed_at)")
    c.execute("CREATE TABLE IF NOT EXISTS best_limits(ins_code TEXT NOT NULL,level INTEGER NOT NULL,payload TEXT NOT NULL,updated_at TEXT NOT NULL,PRIMARY KEY(ins_code,level))")
    c.execute("CREATE TABLE IF NOT EXISTS best_limit_updates(id INTEGER PRIMARY KEY AUTOINCREMENT,observed_at TEXT NOT NULL,ins_code TEXT NOT NULL,level INTEGER NOT NULL,payload TEXT NOT NULL)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_limit_updates_code_time ON best_limit_updates(ins_code,observed_at)")
    c.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,event_key TEXT UNIQUE NOT NULL,event_type TEXT NOT NULL,event_at TEXT NOT NULL,ins_code TEXT NOT NULL,symbol TEXT,details TEXT NOT NULL)")
    c.commit(); return c

def persist_quote(c,q):
    c.execute("INSERT INTO quotes VALUES(?,?,?) ON CONFLICT(ins_code) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at",(q.ins_code,json.dumps(asdict(q),ensure_ascii=False),q.updated_at))
    c.execute("INSERT INTO observations(observed_at,ins_code,symbol,last_price,close_price,day_high,upper_limit,value,volume,trades,feed_heven) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(q.updated_at,q.ins_code,q.symbol,q.pl,q.pc,q.pmax,q.tmax,q.tval,q.tvol,q.tno,q.heven))

def persist_limits(c,rows):
    stamp=now_tehran()
    for row in rows:
        row=row.copy(); code=row.pop("ins_code"); level=row["number"]
        payload=json.dumps(row,ensure_ascii=False)
        c.execute("INSERT INTO best_limit_updates(observed_at,ins_code,level,payload) VALUES(?,?,?,?)",(stamp,code,level,payload))
        c.execute("INSERT INTO best_limits VALUES(?,?,?,?) ON CONFLICT(ins_code,level) DO UPDATE SET payload=excluded.payload,updated_at=excluded.updated_at",(code,level,payload,stamp))

def event_once(c,event_type,q,details):
    day=datetime.now(TEHRAN).strftime("%Y%m%d"); key=f"{day}:{q.ins_code}:{event_type}"
    cur=c.execute("INSERT OR IGNORE INTO events(event_key,event_type,event_at,ins_code,symbol,details) VALUES(?,?,?,?,?,?)",(key,event_type,now_tehran(),q.ins_code,q.symbol,json.dumps(details,ensure_ascii=False)))
    return cur.rowcount==1

def evaluate_events(c,quotes):
    # Observable touch/retreat events only; never treat them as entries.
    for q in quotes.values():
        if not q.tmax or not q.pmax or not q.pl: continue
        if q.pmax>=q.tmax:
            event_once(c,"upper_limit_touched",q,{"day_high":q.pmax,"upper_limit":q.tmax,"last_price":q.pl,"value":q.tval})
            retreat=(q.tmax-q.pl)/q.tmax
            if 0.002<=retreat<=0.08:
                event_once(c,"retreat_after_upper_limit",q,{"retreat_pct":round(retreat*100,3),"day_high":q.pmax,"upper_limit":q.tmax,"last_price":q.pl,"value":q.tval})

def apply_price_rows(quotes,rows):
    changed=[]
    for raw in rows:
        if not raw: continue
        width=len(raw.split(","))
        if width==10:
            parsed=parse_update_row(raw)
            if not parsed: continue
            code,values=parsed
            if code not in quotes: continue
            for k,v in values.items(): setattr(quotes[code],k,v)
            changed.append(code)
        elif width in (23,26):
            q=parse_price_row(raw)
            if q: quotes[q.ins_code]=q; changed.append(q.ins_code)
        else: raise FeedError(f"Unknown instrument row width: {width}")
    return changed

def bootstrap(session,c):
    _msg,state,price_rows,best_limits,refid=split_envelope(get_text(session,f"{INIT_URL}?h=0&r=0"))
    quotes={}
    for raw in price_rows.split(";"):
        q=parse_price_row(raw)
        if q: quotes[q.ins_code]=q
    if not quotes: raise FeedError("Initial feed had no valid 23/26-field quote rows; refusing to run")
    # Replace current-state snapshots so instruments absent from a full refresh do not remain stale.
    c.execute("DELETE FROM quotes")
    c.execute("DELETE FROM best_limits")
    for q in quotes.values(): persist_quote(c,q)
    limits=parse_best_limits(best_limits); persist_limits(c,limits); c.commit()
    log.info("Bootstrap: %d instruments, %d order-book rows; market_state=%s",len(quotes),len(limits),state[:120])
    return quotes,number(refid),time.monotonic()

def bootstrap_with_retry(session,c,retry_seconds=30):
    """Retry initial snapshot after temporary feed or database failures."""
    while True:
        try:
            return bootstrap(session,c)
        except Exception as exc:
            c.rollback()
            log.exception("initial_bootstrap_failed; retrying in %ss: %s",retry_seconds,exc)
            time.sleep(retry_seconds)


def run():
    c=connect_db(); session=requests.Session()
    quotes,refid,last_full=bootstrap_with_retry(session,c)
    log.info("Collector active: poll=%ss database=%s",POLL_SECONDS,DB_PATH)
    while True:
        start=time.monotonic()
        try:
            if start-last_full>=FULL_REFRESH_SECONDS: quotes,refid,last_full=bootstrap(session,c)
            heven=max((q.heven for q in quotes.values()),default=0)
            url=f"{PLUS_URL}?h={5*(heven//5)}&r={25*(refid//25)}"
            _msg,state,price_rows,best_limits,new_refid=split_envelope(get_text(session,url))
            changed=apply_price_rows(quotes,(x for x in price_rows.split(";") if x))
            limits=parse_best_limits(best_limits); persist_limits(c,limits)
            for code in set(changed): persist_quote(c,quotes[code])
            evaluate_events(c,quotes); c.commit()
            if number(new_refid): refid=number(new_refid)
            log.info("poll_ok changed=%d instruments=%d limits=%d ref=%s state=%s",len(set(changed)),len(quotes),len(limits),refid,state[:80])
        except Exception as exc:
            c.rollback(); log.exception("poll_failed: %s",exc)
        time.sleep(max(1,POLL_SECONDS-(time.monotonic()-start)))

if __name__=="__main__":
    try: run()
    except KeyboardInterrupt: log.info("Stopped")
