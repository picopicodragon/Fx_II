"""Durable SQLite event log, budget reservations, signals and command queue."""
from __future__ import annotations
import json
import sqlite3
import time
from contextlib import contextmanager
from .config import home

SCHEMA = '''
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS pair_samples (account INTEGER NOT NULL,server TEXT NOT NULL,symbol TEXT NOT NULL,at INTEGER NOT NULL,buy REAL NOT NULL,sell REAL NOT NULL,floating REAL NOT NULL,swap REAL NOT NULL,PRIMARY KEY(account,server,symbol,at));
CREATE TABLE IF NOT EXISTS pair_trades (account INTEGER NOT NULL,server TEXT NOT NULL,symbol TEXT NOT NULL,ticket INTEGER NOT NULL,side TEXT NOT NULL,lots REAL NOT NULL,open_price REAL NOT NULL,close_price REAL NOT NULL,pnl REAL NOT NULL,swap REAL NOT NULL,commission REAL NOT NULL,net REAL NOT NULL,open_time INTEGER NOT NULL,close_time INTEGER NOT NULL,PRIMARY KEY(account,server,symbol,ticket));
CREATE TABLE IF NOT EXISTS samples (account INTEGER NOT NULL, at INTEGER NOT NULL, balance REAL, equity REAL, free_margin REAL, buy REAL, sell REAL, floating REAL, swap REAL, PRIMARY KEY(account,at));
CREATE TABLE IF NOT EXISTS balance_adjustments (account INTEGER NOT NULL,ticket INTEGER NOT NULL,at INTEGER NOT NULL,amount REAL NOT NULL,comment TEXT NOT NULL,kind INTEGER NOT NULL,PRIMARY KEY(account,ticket));
CREATE TABLE IF NOT EXISTS line_outbox (id INTEGER PRIMARY KEY AUTOINCREMENT,created REAL NOT NULL,fingerprint TEXT NOT NULL,body TEXT NOT NULL,retry_key TEXT NOT NULL UNIQUE,status TEXT NOT NULL,next_at REAL NOT NULL,attempts INTEGER NOT NULL,detail TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS line_quota (outbox_id INTEGER NOT NULL,day TEXT NOT NULL,PRIMARY KEY(outbox_id,day));
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, level TEXT NOT NULL, kind TEXT NOT NULL, message TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisions (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, signal TEXT NOT NULL, confidence REAL NOT NULL, explanation TEXT NOT NULL, metadata TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS slots (slot TEXT PRIMARY KEY, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS ledger (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, reserve_jpy REAL NOT NULL, actual_jpy REAL, input_tokens INTEGER DEFAULT 0, output_tokens INTEGER DEFAULT 0, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commands (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, result TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS demo_transport (
 id INTEGER PRIMARY KEY AUTOINCREMENT, account INTEGER NOT NULL, server TEXT NOT NULL,
 symbol TEXT NOT NULL, action TEXT NOT NULL, decision_id INTEGER, created REAL NOT NULL,
 expires REAL NOT NULL, status TEXT NOT NULL, payload TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
 ticket INTEGER, UNIQUE(account,server,symbol,decision_id)
);
CREATE TABLE IF NOT EXISTS demo_requote_reviews (
 order_id INTEGER PRIMARY KEY, at REAL NOT NULL, evidence TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS demo_order_reviews (
 order_id INTEGER PRIMARY KEY, account INTEGER NOT NULL, server TEXT NOT NULL,
 ticket INTEGER NOT NULL, at REAL NOT NULL, evidence TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS manual_swap_history (
 id INTEGER PRIMARY KEY AUTOINCREMENT, account INTEGER NOT NULL, server TEXT NOT NULL,
 day TEXT NOT NULL, at REAL NOT NULL, data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS manual_swap_history_day ON manual_swap_history(account,server,day,id);
CREATE TABLE IF NOT EXISTS demo_settlement_evidence (
 id INTEGER PRIMARY KEY AUTOINCREMENT, account INTEGER NOT NULL, server TEXT NOT NULL,
 at REAL NOT NULL, phase TEXT NOT NULL, decision_id INTEGER, order_id INTEGER, data TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS demo_settlement_series ON demo_settlement_evidence(account,server,at);
CREATE TABLE IF NOT EXISTS strategy_books (
 account INTEGER NOT NULL, server TEXT NOT NULL, strategy TEXT NOT NULL,
 capital REAL NOT NULL, started REAL NOT NULL, day TEXT NOT NULL,
 daily REAL NOT NULL, high REAL NOT NULL, max_dd REAL NOT NULL DEFAULT 0,
 PRIMARY KEY(account,server,strategy)
);
CREATE TABLE IF NOT EXISTS strategy_trades (
 id INTEGER PRIMARY KEY AUTOINCREMENT, account INTEGER NOT NULL, server TEXT NOT NULL,
 strategy TEXT NOT NULL, symbol TEXT NOT NULL, side TEXT NOT NULL, bar INTEGER NOT NULL,
 opened REAL NOT NULL, deadline REAL NOT NULL, entry REAL NOT NULL, lots REAL NOT NULL,
 size REAL NOT NULL, sl REAL NOT NULL, tp REAL NOT NULL, daily_swap REAL NOT NULL,
 detail TEXT NOT NULL, closed REAL, exit REAL, pnl REAL, hypothetical_swap REAL, reason TEXT,
 UNIQUE(account,server,strategy,symbol,side,bar)
);
CREATE UNIQUE INDEX IF NOT EXISTS strategy_single_open ON strategy_trades(account,server,strategy) WHERE closed IS NULL;
CREATE TABLE IF NOT EXISTS strategy_exit_trials (
 trade_id INTEGER NOT NULL REFERENCES strategy_trades(id), variant TEXT NOT NULL, atr REAL NOT NULL,
 armed INTEGER NOT NULL DEFAULT 0, peak REAL NOT NULL DEFAULT 0, trail_price REAL,
 closed REAL, exit REAL, pnl REAL, hypothetical_swap REAL, reason TEXT,
 PRIMARY KEY(trade_id,variant)
);
CREATE INDEX IF NOT EXISTS strategy_exit_trials_open ON strategy_exit_trials(closed,trade_id);
CREATE TABLE IF NOT EXISTS strategy_forecasts (
 account INTEGER NOT NULL, server TEXT NOT NULL, symbol TEXT NOT NULL,
 bar INTEGER NOT NULL, horizon INTEGER NOT NULL, issued REAL NOT NULL,
 base_price REAL NOT NULL, predicted REAL NOT NULL, detail TEXT NOT NULL,
 actual REAL, observed REAL, status TEXT NOT NULL DEFAULT 'pending',
 PRIMARY KEY(account,server,symbol,bar,horizon)
);
CREATE TABLE IF NOT EXISTS strategy_cycles (
 account INTEGER NOT NULL, server TEXT NOT NULL, at REAL NOT NULL, data TEXT NOT NULL,
 PRIMARY KEY(account,server)
);
CREATE TABLE IF NOT EXISTS strategy_evaluations (
 account INTEGER NOT NULL, server TEXT NOT NULL, hour INTEGER NOT NULL, at REAL NOT NULL, data TEXT NOT NULL,
 PRIMARY KEY(account,server,hour)
);
CREATE TABLE IF NOT EXISTS strategy_aligned (
 account INTEGER NOT NULL, server TEXT NOT NULL, symbol TEXT NOT NULL,
 close_utc INTEGER NOT NULL, observed REAL NOT NULL, value REAL NOT NULL,
 PRIMARY KEY(account,server,symbol,close_utc)
);
CREATE TABLE IF NOT EXISTS strategy_external_forecasts (
 account INTEGER NOT NULL, server TEXT NOT NULL, symbol TEXT NOT NULL,
 bar INTEGER NOT NULL, horizon INTEGER NOT NULL, family TEXT NOT NULL, issued REAL NOT NULL,
 base_price REAL NOT NULL, predicted REAL NOT NULL, detail TEXT NOT NULL,
 actual REAL, observed REAL, status TEXT NOT NULL DEFAULT 'pending',
 PRIMARY KEY(account,server,symbol,bar,horizon,family)
);
CREATE TABLE IF NOT EXISTS strategy_external (
 series TEXT NOT NULL, close_utc INTEGER NOT NULL, observed REAL NOT NULL,
 source TEXT NOT NULL, value REAL NOT NULL, PRIMARY KEY(series,close_utc)
);
CREATE TABLE IF NOT EXISTS ai_quality_quotes (account INTEGER NOT NULL,server TEXT NOT NULL,symbol TEXT NOT NULL,minute INTEGER NOT NULL,at REAL NOT NULL,bid REAL NOT NULL,ask REAL NOT NULL,PRIMARY KEY(account,server,symbol,minute));
CREATE INDEX IF NOT EXISTS ai_quality_quote_time ON ai_quality_quotes(account,server,symbol,at);
CREATE TABLE IF NOT EXISTS ai_macro_releases (currency TEXT NOT NULL,indicator TEXT NOT NULL,released REAL NOT NULL,observed REAL NOT NULL,data TEXT NOT NULL,PRIMARY KEY(currency,indicator,released));
CREATE TABLE IF NOT EXISTS ai_quality_reviews (decision_id INTEGER PRIMARY KEY,account INTEGER NOT NULL,server TEXT NOT NULL,symbol TEXT NOT NULL,at REAL NOT NULL,status TEXT NOT NULL,cost_jpy REAL NOT NULL,base_direction TEXT NOT NULL,review_direction TEXT,reason TEXT,ledger_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ai_quality_review_models (decision_id INTEGER PRIMARY KEY REFERENCES ai_quality_reviews(decision_id),model TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS comparison_books (
 account INTEGER NOT NULL, server TEXT NOT NULL, book TEXT NOT NULL,
 capital REAL NOT NULL, started REAL NOT NULL, day TEXT NOT NULL,
 daily_start REAL NOT NULL, high_water REAL NOT NULL,
 PRIMARY KEY(account,server,book)
);
CREATE TABLE IF NOT EXISTS comparison_positions (
 id INTEGER PRIMARY KEY AUTOINCREMENT, account INTEGER NOT NULL, server TEXT NOT NULL,
 book TEXT NOT NULL, symbol TEXT NOT NULL, decision_id INTEGER NOT NULL,
 side TEXT NOT NULL, lots REAL NOT NULL, size REAL NOT NULL, entry REAL NOT NULL,
 sl REAL NOT NULL,tp REAL NOT NULL, margin REAL NOT NULL, opened REAL NOT NULL,
 closed REAL, exit REAL, pnl REAL, reason TEXT,
 UNIQUE(account,server,book,symbol,decision_id)
);
CREATE TABLE IF NOT EXISTS execution_intents (
 id INTEGER PRIMARY KEY AUTOINCREMENT, account INTEGER NOT NULL, server TEXT NOT NULL,
 symbol TEXT NOT NULL, decision_id INTEGER NOT NULL, created REAL NOT NULL,
 expires REAL NOT NULL, status TEXT NOT NULL, payload TEXT NOT NULL,
 updated REAL NOT NULL, detail TEXT NOT NULL DEFAULT '',
 UNIQUE(account,server,symbol,decision_id)
);
CREATE TABLE IF NOT EXISTS paper_positions (
 intent_id INTEGER PRIMARY KEY, account INTEGER NOT NULL, server TEXT NOT NULL,
 symbol TEXT NOT NULL, side TEXT NOT NULL, lots REAL NOT NULL, size REAL NOT NULL,
 opened REAL NOT NULL, entry REAL NOT NULL, sl REAL NOT NULL, tp REAL NOT NULL,
 closed REAL, exit REAL, pnl_jpy REAL, close_reason TEXT,
 FOREIGN KEY(intent_id) REFERENCES execution_intents(id)
);
CREATE TABLE IF NOT EXISTS execution_audit (
 id INTEGER PRIMARY KEY AUTOINCREMENT, intent_id INTEGER NOT NULL,
 at REAL NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trades (ticket INTEGER PRIMARY KEY, side TEXT NOT NULL, lots REAL NOT NULL, open_price REAL NOT NULL, close_price REAL NOT NULL, pnl REAL NOT NULL, swap REAL NOT NULL, commission REAL NOT NULL, net REAL NOT NULL, open_time INTEGER NOT NULL, close_time INTEGER NOT NULL);
'''


class Store:
    def __init__(self, path=None):
        self.path = str(path or home() / 'fxii.sqlite3')
        from pathlib import Path
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            from .disagreement_research import SCHEMA as DISAGREEMENT_SCHEMA
            conn.executescript(SCHEMA + DISAGREEMENT_SCHEMA)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def event(self, level: str, kind: str, message: str):
        with self.connect() as db:
            db.execute('INSERT INTO events(at,level,kind,message) VALUES(?,?,?,?)', (time.time(), level, kind, message[:1500]))
            from .line_notify import event_hook
            from . import notification_policy as policy
            (policy.event_hook if policy.active(db) else event_hook)(db,level,kind,message)

    def record_sample(self,s,positions):
        at=int(time.time()//60)*60
        with self.connect() as db:
            db.execute('INSERT OR IGNORE INTO samples VALUES(?,?,?,?,?,?,?,?,?)',(s['account'],at,s['balance'],s['equity'],s['free_margin'],sum(p['lots'] for p in positions if p['side']=='BUY'),sum(p['lots'] for p in positions if p['side']=='SELL'),sum(p['pnl'] for p in positions),sum(p['swap'] for p in positions)))

    def record_pair(self,s,positions,trades):
        key=(s['account'],s['server'],s['symbol'])
        at=int(time.time()//60)*60
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(*key,at,sum(p['lots'] for p in positions if p['side']=='BUY'),sum(p['lots'] for p in positions if p['side']=='SELL'),sum(p['pnl'] for p in positions),sum(p['swap'] for p in positions)))
            from .ai_quality import record_quote
            record_quote(db,s,time.time())
            for t in trades or []:
                db.execute('INSERT OR IGNORE INTO pair_trades VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(*key,*(t[k] for k in ('ticket','side','lots','open_price','close_price','pnl','swap','commission','net','open_time','close_time'))))
            from .notification_policy import position_hook
            position_hook(db,s,positions,trades)
            if trades is not None:
                db.execute('INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',('pair_history:'+json.dumps(key),str(time.time())))

    def pair_view(self,account,server,symbol,days=1):
        key=(account,server,symbol)
        since=int(time.time())-days*86400 if days else 0
        width={1:60,7:300,30:1800,90:3600,0:86400}[days]
        with self.connect() as db:
            samples=[dict(r) for r in db.execute('SELECT * FROM pair_samples WHERE account=? AND server=? AND symbol=? AND at IN (SELECT MAX(at) FROM pair_samples WHERE account=? AND server=? AND symbol=? AND at>=? GROUP BY at/?) ORDER BY at',(*key,*key,since,width))]
            alltrades=[dict(r) for r in db.execute('SELECT * FROM pair_trades WHERE account=? AND server=? AND symbol=? ORDER BY close_time,ticket',key)]
            h=db.execute('SELECT value FROM kv WHERE key=?',('pair_history:'+json.dumps(key),)).fetchone()
        totals=dict(net=0,pnl=0,swap=0,commission=0); realized=[]
        for t in alltrades:
            for k in totals:totals[k]+=t[k]
            realized.append(dict(at=t['close_time'],**totals))
        count=len(alltrades)
        perf=dict(total=count,**totals,win_rate_pct=100*sum(t['net']>0 for t in alltrades)/count if count else 0) if h or count else None
        return dict(samples=samples,trades=list(reversed(alltrades[-1000:])),realized=realized,performance=perf,history_at=float(h[0]) if h else None)

    def portfolio_floating_range(self,account,server,days=1,now=None):
        """Four observed Fx_II pairs in the same UTC minute, no partial sums."""
        now=int(time.time() if now is None else now)
        since=now-days*86400 if days else 0
        width={1:60,7:300,30:1800,90:3600,0:86400}[days]
        with self.connect() as db:
            rows=[dict(r) for r in db.execute("""
                WITH minutes AS (
                    SELECT at,COUNT(*) AS pair_count,
                        CASE WHEN COUNT(*)=4 AND COUNT(floating)=4 THEN SUM(floating) END AS floating,
                        CASE WHEN COUNT(*)=4 AND COUNT(swap)=4 THEN SUM(swap) END AS swap,
                        CASE WHEN COUNT(*)=4 AND COUNT(buy)=4 THEN SUM(buy) END AS buy,
                        CASE WHEN COUNT(*)=4 AND COUNT(sell)=4 THEN SUM(sell) END AS sell
                    FROM pair_samples
                    WHERE account=? AND server=? AND at>=? AND at<=?
                      AND symbol IN ('USDJPY','MXNJPY','AUDJPY','AUDUSD')
                    GROUP BY at
                ), selected AS (
                    SELECT MAX(at) AS at FROM minutes GROUP BY at/?
                )
                SELECT m.* FROM minutes m JOIN selected s ON s.at=m.at ORDER BY m.at
            """,(account,server,since,now,width))]
        import math
        for r in rows:
            if any(r[k] is None or not math.isfinite(r[k]) for k in ('floating','swap','buy','sell')):
                for k in ('floating','swap','buy','sell'):r[k]=None
        return dict(samples=rows,complete_count=sum(r['floating'] is not None for r in rows),
                    incomplete_count=sum(r['floating'] is None for r in rows),
                    bucket_seconds=width,expected_pairs=4,basis='same recorded minute; latest minute per bucket; separate floating, order swap, buy lots and sell lots')

    def portfolio_realized(self,account,server):
        """Cumulative acquired closed trades only, grouped by broker close time.
        Missing history is unknown, not proof of zero profit or a flat account.
        """
        import math
        symbols=('USDJPY','MXNJPY','AUDJPY','AUDUSD')
        with self.connect() as db:
            rows=[dict(r) for r in db.execute("SELECT ticket,symbol,close_time,net,pnl,swap,commission FROM pair_trades WHERE account=? AND server=? AND symbol IN ('USDJPY','MXNJPY','AUDJPY','AUDUSD') ORDER BY close_time,ticket,symbol",(account,server))]
            history={}
            for symbol in symbols:
                h=db.execute('SELECT value FROM kv WHERE key=?',('pair_history:'+json.dumps((account,server,symbol)),)).fetchone()
                history[symbol]=float(h[0]) if h else None
        # Account tickets must be unique. Do not present a misleading aggregate
        # if a corrupted or ambiguous imported record exists.
        totals=dict(net=0.,pnl=0.,swap=0.,commission=0.);series=[];seen=set()
        for r in rows:
            if r['ticket'] in seen or not all(math.isfinite(r[k]) for k in totals):
                return dict(samples=[],history_at=history,trade_count=len(rows),status='invalid_history')
            seen.add(r['ticket'])
            for k in totals:totals[k]+=r[k]
            point=dict(at=r['close_time'],**totals)
            if series and series[-1]['at']==point['at']:series[-1]=point
            else:series.append(point)
        return dict(samples=series,history_at=history,trade_count=len(rows),status='acquired_history' if rows else 'no_acquired_trades')

    def import_adjustments(self,account,rows):
        with self.connect() as db:
            for r in rows:
                db.execute('INSERT OR IGNORE INTO balance_adjustments VALUES(?,?,?,?,?,?)',(account,r['ticket'],r['at'],r['amount'],r['comment'],r['kind']))

    def adjustments(self,account):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT * FROM balance_adjustments WHERE account=? ORDER BY at DESC LIMIT 1000',(account,))]

    def sample_range(self,account,days=1):
        # Preserve raw samples; for long periods return latest observed sample per bucket.
        width=60 if days==1 else 300 if days==7 else 1800 if days==30 else 3600 if days==90 else 86400
        since=int(time.time())-days*86400 if days else 0
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT s.* FROM samples s JOIN (SELECT MAX(at) AS at FROM samples WHERE account=? AND at>=? GROUP BY at/?) q ON s.at=q.at WHERE s.account=? ORDER BY s.at',(account,since,width,account))]

    def trade_markers(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT ticket,side,open_time,close_time,open_price,close_price FROM trades ORDER BY close_time DESC LIMIT 1000')]

    def samples(self,account,limit=1440):
        with self.connect() as db:
            return list(reversed([dict(x) for x in db.execute('SELECT * FROM samples WHERE account=? ORDER BY at DESC LIMIT ?',(account,limit))]))

    def events(self, limit=60):
        with self.connect() as db:
            return [dict(x) for x in db.execute('SELECT * FROM events ORDER BY id DESC LIMIT ?', (limit,))]

    def put_decision(self, kind, signal, confidence, explanation, metadata):
        with self.connect() as db:
            db.execute('INSERT INTO decisions(at,kind,signal,confidence,explanation,metadata) VALUES(?,?,?,?,?,?)',
                       (time.time(), kind, signal, confidence, explanation[:1200], json.dumps(metadata, ensure_ascii=False)))
            from .line_notify import decision_hook
            from . import notification_policy as policy
            (policy.decision_hook if policy.active(db) else decision_hook)(db,kind,signal,confidence,metadata)

    def latest_decision(self, kind):
        with self.connect() as db:
            x = db.execute('SELECT * FROM decisions WHERE kind=? ORDER BY id DESC LIMIT 1', (kind,)).fetchone()
            return dict(x) if x else None

    def decisions(self, limit=50):
        with self.connect() as db:
            return [dict(x) for x in db.execute('SELECT * FROM decisions ORDER BY id DESC LIMIT ?', (limit,))]

    def decision_timeline(self, account, symbol, now=None):
        """Read-only, pair/account-scoped observation decisions, capped per analysis."""
        now=time.time() if now is None else now
        if symbol not in ('USDJPY','MXNJPY','AUDJPY','AUDUSD'):raise ValueError('Invalid symbol')
        result=dict(as_of=now,account_ready=account is not None,truncated=False,rows=[])
        if account is None:return result
        with self.connect() as db:
            for kind in ('technical','fundamental'):
                key=kind if symbol=='USDJPY' else kind+':'+symbol
                # CASE prevents malformed historical JSON from failing the query.
                found=db.execute("""SELECT id,at,signal,confidence,explanation FROM (
                    SELECT *,CASE WHEN json_valid(metadata) THEN metadata ELSE '{}' END AS m
                    FROM decisions WHERE kind=? AND at<=?
                    ) WHERE json_extract(m,'$.account')=? AND json_extract(m,'$.symbol')=?
                    AND json_extract(m,'$.mode')='observation'
                    AND signal IN ('BUY','SELL','HOLD','KEEP','CLOSE')
                    AND confidence BETWEEN 0 AND 1
                    ORDER BY at DESC,id DESC LIMIT 501""",(key,now,account,symbol)).fetchall()
                result['truncated']|=len(found)>500
                result['rows'].extend(dict(row,kind=kind) for row in found[:500])
        result['rows'].sort(key=lambda row:(row['at'],row['id']))
        return result

    def take_slot(self, slot):
        with self.connect() as db:
            row = db.execute('INSERT OR IGNORE INTO slots(slot,at) VALUES (?,?)', (slot, time.time()))
            return row.rowcount == 1

    def get(self, key, fallback=None):
        with self.connect() as db:
            x = db.execute('SELECT value FROM kv WHERE key=?', (key,)).fetchone()
            return x['value'] if x else fallback

    def set(self, key, value):
        with self.connect() as db:
            db.execute('INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, str(value)))

    def daily_spend(self,month_prefix):
        with self.connect() as db:
            return [dict(r) for r in db.execute("""SELECT strftime('%Y-%m-%d',at,'unixepoch','+9 hours') AS day,
                SUM(COALESCE(actual_jpy,reserve_jpy)) AS jpy,COUNT(*) AS calls
                FROM ledger WHERE strftime('%Y-%m',at,'unixepoch','+9 hours')=? GROUP BY day ORDER BY day""",(month_prefix,))]

    def month_spent(self, month_prefix):
        with self.connect() as db:
            row = db.execute('SELECT COALESCE(SUM(COALESCE(actual_jpy,reserve_jpy)),0) as total FROM ledger WHERE strftime("%Y-%m", at, "unixepoch", "+9 hours")=?', (month_prefix,)).fetchone()
            return float(row['total'])

    def budget_breakdown(self,month_prefix,budget):
        from .budget import allocation, counts, LIMITS
        with self.connect() as db:
            spent=self._spend_by_kind(db,month_prefix)
            result=allocation(budget,spent)
            result["purpose_calls"]={k:dict(zip(("day","month","day_cap","month_cap"),(*counts(db,k,time.time()),*v))) for k,v in LIMITS.items()}
        return result

    @staticmethod
    def _spend_by_kind(db,month_prefix):
        return {r[0]:float(r[1]) for r in db.execute("SELECT kind,SUM(COALESCE(actual_jpy,reserve_jpy)) FROM ledger WHERE strftime('%Y-%m',at,'unixepoch','+9 hours')=? GROUP BY kind",(month_prefix,))}

    def reserve(self, kind, amount, budget, month_prefix, *, partitioned=False):
        # BEGIN IMMEDIATE makes the check + reservation atomic across processes.
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            used = float(db.execute('SELECT COALESCE(SUM(COALESCE(actual_jpy,reserve_jpy)),0) FROM ledger WHERE strftime("%Y-%m",at,"unixepoch","+9 hours")=?', (month_prefix,)).fetchone()[0])
            if used + amount > budget:
                return None
            if partitioned:
                from .budget import permitted, available
                if not available(db,kind,time.time()):return None
                if not permitted(kind,amount,budget,self._spend_by_kind(db,month_prefix)):return None
            return db.execute('INSERT INTO ledger(at,kind,reserve_jpy,status) VALUES(?,?,?,?)', (time.time(), kind, amount, 'reserved')).lastrowid

    def settle(self, id, cost, input_tokens, output_tokens, status):
        with self.connect() as db:
            db.execute('UPDATE ledger SET actual_jpy=?,input_tokens=?,output_tokens=?,status=? WHERE id=?',
                       (cost, input_tokens, output_tokens, status, id))

    def pending(self):
        with self.connect() as db:
            row = db.execute("SELECT * FROM commands WHERE status='pending' ORDER BY id LIMIT 1").fetchone()
            return dict(row) if row else None

    def command(self, kind, payload):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT 1 FROM commands WHERE status='pending' LIMIT 1").fetchone():
                raise RuntimeError('Prior order still pending; fail closed until ack is received')
            # Millisecond UTC IDs survive database reinitialization and are exactly representable
            # by MT4 terminal global-variable doubles for many decades.
            latest=int(db.execute('SELECT COALESCE(MAX(id),0) FROM commands').fetchone()[0])
            id=max(int(time.time()*1000),latest+1)
            db.execute('INSERT INTO commands(id,at,kind,payload,status) VALUES(?,?,?,?,?)',
                       (id,time.time(),kind,json.dumps(payload),'pending'))
            return id

    def finish_command(self, id, result, success):
        with self.connect() as db:
            db.execute('UPDATE commands SET status=?, result=? WHERE id=? AND status="pending"',
                       ('done' if success else 'rejected', result[:1000], id))

    def import_trades(self, trades):
        with self.connect() as db:
            inserted=0
            for t in trades:
                if not 0 < t['lots'] <= 100 or t['close_time']<=t['open_time'] or t['ticket']<=0:
                    continue
                net=t['pnl']+t['swap']+t['commission']
                cursor=db.execute('INSERT OR IGNORE INTO trades(ticket,side,lots,open_price,close_price,pnl,swap,commission,net,open_time,close_time) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                    (t['ticket'],t['side'],t['lots'],t['open_price'],t['close_price'],t['pnl'],t['swap'],t['commission'],net,t['open_time'],t['close_time']))
                inserted+=cursor.rowcount
            return inserted

    def trades(self,limit=40):
        with self.connect() as db:
            results=[dict(x) for x in db.execute('SELECT * FROM trades ORDER BY close_time DESC LIMIT ?', (limit,))]
            r=db.execute('SELECT COUNT(*) AS total,COALESCE(SUM(net),0) AS net,COALESCE(SUM(swap),0) AS swap,COALESCE(SUM(CASE WHEN net>0 THEN 1 ELSE 0 END),0) AS wins FROM trades').fetchone()
            perf=dict(r)
            perf['win_rate_pct']=round(100*perf['wins']/perf['total'],1) if perf['total'] else 0
            return results,perf

    def realized_series(self):
        with self.connect() as db:
            rows=db.execute('SELECT close_time,pnl,swap,commission,net FROM trades ORDER BY close_time,ticket')
            totals=dict(pnl=0,swap=0,commission=0,net=0)
            out=[]
            for r in rows:
                for k in totals:totals[k]+=r[k]
                out.append(dict(at=r['close_time'],**totals))
            return out

    def commands(self, limit=40):
        with self.connect() as db:
            return [dict(x) for x in db.execute('SELECT * FROM commands ORDER BY id DESC LIMIT ?', (limit,))]
