import sqlite3,json
class HistoryStore:
    def __init__(self,path):
        self.db=sqlite3.connect(path);self.db.execute('CREATE TABLE IF NOT EXISTS readings (seq INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL)');self.db.commit()
    def append(self,payload):
        cur=self.db.execute('INSERT INTO readings(payload) VALUES (?)',(json.dumps(payload,allow_nan=False),));self.db.commit();return cur.lastrowid
    def recent(self,limit=100,after=0,session_id=None):
        rows=self.db.execute('SELECT seq,payload FROM readings WHERE seq>? AND (? IS NULL OR json_extract(payload,\'$.session_id\')=?) ORDER BY seq LIMIT ?',(after,session_id,session_id,limit)).fetchall();return [{'seq':i,**json.loads(p)} for i,p in rows]
    def events(self,session_id=None):
        rows=self.db.execute('SELECT seq,payload FROM readings WHERE (? IS NULL OR json_extract(payload,\'$.session_id\')=?) ORDER BY seq',(session_id,session_id));return [{'seq':i,'session_id':p.get('session_id'),'borehole_id':p.get('borehole_id'),'depth':p.get('depth_to'),**e} for i,raw in rows for p in [json.loads(raw)] for e in p.get('alert_events',[])+p.get('geological_events',[])]
    def close(self):self.db.close()
