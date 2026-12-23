"""SQLite manufacturing execution records; only the coordinator writes."""
import json
import sqlite3
import time
import uuid
from dataclasses import asdict
from pathlib import Path

class MES:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.path,timeout=15)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS orders (
           id TEXT PRIMARY KEY, created REAL NOT NULL, status TEXT NOT NULL,
           spec TEXT NOT NULL, summary TEXT, finished REAL
        );
        CREATE TABLE IF NOT EXISTS jobs (
           order_id TEXT NOT NULL REFERENCES orders(id), cell TEXT NOT NULL,
           requested INTEGER NOT NULL, status TEXT NOT NULL, result TEXT,
           PRIMARY KEY(order_id,cell)
        );
        CREATE TABLE IF NOT EXISTS parts (
           order_id TEXT NOT NULL, cell TEXT NOT NULL, part_id TEXT NOT NULL,
           kind TEXT NOT NULL, defect INTEGER NOT NULL, verified INTEGER NOT NULL DEFAULT 0,
           record TEXT, PRIMARY KEY(order_id,part_id),
           FOREIGN KEY(order_id,cell) REFERENCES jobs(order_id,cell)
        );
        CREATE TABLE IF NOT EXISTS events (
           id INTEGER PRIMARY KEY, order_id TEXT NOT NULL REFERENCES orders(id),
           timestamp REAL NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL
        );
        """)
    def __enter__(self):return self
    def __exit__(self,*exc):self.db.close()
    def event(self,oid,event,detail):
        self.db.execute("INSERT INTO events(order_id,timestamp,event,detail) VALUES (?,?,?,?)",
                        (oid,time.time(),event,json.dumps(detail,allow_nan=False)))
    def start(self,order,allocation):
        oid=uuid.uuid4().hex
        with self.db:
            self.db.execute("INSERT INTO orders VALUES (?,?,?,?,?,?)",
                 (oid,time.time(),"RUNNING",json.dumps(asdict(order)),None,None))
            for cell,parts in allocation.items():
                self.db.execute("INSERT INTO jobs VALUES (?,?,?,?,?)",(oid,cell,len(parts),"PENDING",None))
                self.db.executemany("INSERT INTO parts(order_id,cell,part_id,kind,defect) VALUES (?,?,?,?,?)",
                    [(oid,cell,p.name,p.kind,int(p.defect)) for p in parts])
            self.event(oid,"ORDER_CREATED",{"cells":list(allocation)})
        return oid
    def running(self,oid,cell):
        with self.db:
            n=self.db.execute("UPDATE jobs SET status='RUNNING' WHERE order_id=? AND cell=? AND status='PENDING'",(oid,cell)).rowcount
            if n!=1:raise RuntimeError("Invalid job transition.")
            self.event(oid,"JOB_RUNNING",{"cell":cell})
    def finish_job(self,oid,cell,result):
        with self.db:
            expected={r[0] for r in self.db.execute("SELECT part_id FROM parts WHERE order_id=? AND cell=?",(oid,cell))}
            reported=[r["name"] for r in result.get("rows",[])]
            if not set(reported)<=expected or len(set(reported))!=len(reported):
                raise ValueError("Result does not match work order.")
            status="COMPLETE" if result.get("success") and set(reported)==expected else "FAILED"
            for row in result.get("rows",[]):
                n=self.db.execute("UPDATE parts SET record=?,verified=? WHERE order_id=? AND cell=? AND part_id=?",
                    (json.dumps(row,allow_nan=False),int(bool(row.get("verified"))),oid,cell,row["name"])).rowcount
                if n!=1:raise RuntimeError("Unknown part.")
            n=self.db.execute("UPDATE jobs SET status=?,result=? WHERE order_id=? AND cell=? AND status='RUNNING'",
                (status,json.dumps(result,allow_nan=False),oid,cell)).rowcount
            if n!=1:raise RuntimeError("Job was not running.")
            self.event(oid,"JOB_"+status,{"cell":cell,"error":result.get("error")})
    def finish(self,oid,summary):
        with self.db:
            jobs=[r[0] for r in self.db.execute("SELECT status FROM jobs WHERE order_id=?",(oid,))]
            status="COMPLETE" if jobs and all(s=="COMPLETE" for s in jobs) and summary["success"] else "FAILED"
            n=self.db.execute("UPDATE orders SET status=?,summary=?,finished=? WHERE id=? AND status='RUNNING'",
                (status,json.dumps(summary,allow_nan=False),time.time(),oid)).rowcount
            if n!=1:raise RuntimeError("Order not running.")
            self.event(oid,"ORDER_"+status,summary)
        return status
    def abort(self,oid,reason,summary=None):
        with self.db:
            self.db.execute("UPDATE jobs SET status='ABORTED' WHERE order_id=? AND status IN ('PENDING','RUNNING')",(oid,))
            self.db.execute("UPDATE orders SET status='ABORTED',finished=?,summary=? WHERE id=? AND status='RUNNING'",(time.time(),json.dumps(summary,allow_nan=False) if summary else None,oid))
            self.event(oid,"ORDER_ABORTED",{"reason":reason})
    def history(self,mode,cell,kind=None):
        # Only successful prior jobs; separate baseline by mode, cell and part class.
        rows=self.db.execute("""SELECT p.record,o.spec FROM parts p JOIN orders o ON o.id=p.order_id
            JOIN jobs j ON j.order_id=p.order_id AND j.cell=p.cell
            WHERE p.cell=? AND p.verified=1 AND j.status='COMPLETE' AND o.status='COMPLETE'
            ORDER BY o.created DESC,p.part_id DESC LIMIT 500""",(cell,))
        values=[]
        for r,s in rows:
            if json.loads(s).get("mode")!=mode:continue
            d=json.loads(r);v=d.get("motor_effort_rms_nm")
            if v is not None and (kind is None or d.get("kind")==kind):values.append(v)
        return list(reversed(values[:30]))
    def recent(self,limit=20):
        return [{"id":i,"created":t,"state":s,"spec":json.loads(spec),"summary":json.loads(summ) if summ else None}
                for i,t,s,spec,summ in self.db.execute("SELECT id,created,status,spec,summary FROM orders ORDER BY created DESC LIMIT ?",(limit,))]
