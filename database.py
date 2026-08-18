import sqlite3, json, random
from datetime import datetime, timezone, timedelta

class DB:
    def __init__(self,path="giveaway.db"):
        self.c=sqlite3.connect(path,check_same_thread=False)
        self.c.row_factory=sqlite3.Row
        self.c.executescript("""
        CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY,username TEXT,first_name TEXT,joined_at TEXT);
        CREATE TABLE IF NOT EXISTS channels(id INTEGER PRIMARY KEY AUTOINCREMENT,username TEXT UNIQUE,button_name TEXT);
        CREATE TABLE IF NOT EXISTS giveaways(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,prize TEXT,description TEXT,winners INTEGER,end_at TEXT,status TEXT DEFAULT 'active');
        CREATE TABLE IF NOT EXISTS participants(giveaway_id INTEGER,user_id INTEGER,name TEXT,referrer_id INTEGER,joined_at TEXT,PRIMARY KEY(giveaway_id,user_id));
        CREATE TABLE IF NOT EXISTS pending(user_id INTEGER,giveaway_id INTEGER,referrer_id INTEGER,PRIMARY KEY(user_id,giveaway_id));
        CREATE TABLE IF NOT EXISTS states(user_id INTEGER PRIMARY KEY,state TEXT,value TEXT);
        """)
        self.c.commit()
        # Backward-compatible column for databases created by older versions.
        try: self.c.execute("ALTER TABLE channels ADD COLUMN button_name TEXT")
        except sqlite3.OperationalError: pass
        self.c.execute("UPDATE channels SET button_name=COALESCE(button_name,username)")
        self.c.commit()

    def add_user(self,u,n,f):
        self.c.execute("INSERT OR REPLACE INTO users VALUES(?,?,?,COALESCE((SELECT joined_at FROM users WHERE user_id=?),?))",(u,n,f,u,datetime.now(timezone.utc).isoformat())); self.c.commit()
    def users(self): return [r[0] for r in self.c.execute("SELECT user_id FROM users")]
    def channels(self): return self.c.execute("SELECT id,username,button_name,('https://t.me/'||substr(username,2)) join_url FROM channels ORDER BY id").fetchall()
    def add_channel(self,ch,name): self.c.execute("INSERT OR REPLACE INTO channels(username,button_name) VALUES(?,?)",(ch,name)); self.c.commit()
    def remove_channel(self,i): self.c.execute("DELETE FROM channels WHERE id=?",(i,)); self.c.commit()

    def state(self,u,s,v=None):
        self.c.execute("INSERT OR REPLACE INTO states VALUES(?,?,?)",(u,s,json.dumps(v or {}))); self.c.commit()
    def get_state(self,u):
        r=self.c.execute("SELECT state FROM states WHERE user_id=?",(u,)).fetchone(); return r["state"] if r else None
    def get_state_data(self,u):
        r=self.c.execute("SELECT value FROM states WHERE user_id=?",(u,)).fetchone(); return json.loads(r["value"]) if r else {}
    def clear_state(self,u): self.c.execute("DELETE FROM states WHERE user_id=?",(u,)); self.c.commit()

    def set_pending(self,u,g,r):
        self.c.execute("INSERT OR REPLACE INTO pending VALUES(?,?,?)",(u,g,r)); self.c.commit()
    def pending(self,u,g):
        return self.c.execute("SELECT * FROM pending WHERE user_id=? AND giveaway_id=?",(u,g)).fetchone()
    def clear_pending(self,u,g):
        self.c.execute("DELETE FROM pending WHERE user_id=? AND giveaway_id=?",(u,g)); self.c.commit()

    def create_giveaway(self,n,p,d,w,mins):
        end=(datetime.now(timezone.utc)+timedelta(minutes=mins)).isoformat()
        x=self.c.execute("INSERT INTO giveaways(name,prize,description,winners,end_at) VALUES(?,?,?,?,?)",(n,p,d,w,end)); self.c.commit(); return x.lastrowid
    def get_giveaway(self,g): return self.c.execute("SELECT * FROM giveaways WHERE id=?",(g,)).fetchone()
    def expired(self): return self.c.execute("SELECT * FROM giveaways WHERE status='active' AND end_at<=?",(datetime.now(timezone.utc).isoformat(),)).fetchall()
    def join(self,g,u,r,username,first):
        if self.c.execute("SELECT 1 FROM participants WHERE giveaway_id=? AND user_id=?",(g,u)).fetchone():
            return {"joined":False}
        ref=None
        if r and r!=u and self.c.execute("SELECT 1 FROM participants WHERE giveaway_id=? AND user_id=?",(g,r)).fetchone():
            ref=r
        self.c.execute("INSERT INTO participants VALUES(?,?,?,?,?)",(g,u,username or first or str(u),ref,datetime.now(timezone.utc).isoformat()))
        self.c.commit()
        added=ref is not None
        count=self.c.execute("SELECT COUNT(*) FROM participants WHERE giveaway_id=? AND referrer_id=?",(g,ref)).fetchone()[0] if added else 0
        refname=None
        if ref:
            rr=self.c.execute("SELECT username,first_name FROM users WHERE user_id=?",(ref,)).fetchone()
            refname=(rr["username"] if rr and rr["username"] else rr["first_name"] if rr else None)
        return {"joined":True,"referral_added":added,"referral_count":count,"referrer_name":refname,"giveaway_name":self.get_giveaway(g)["name"]}

    def participants_count(self,g): return self.c.execute("SELECT COUNT(*) FROM participants WHERE giveaway_id=?",(g,)).fetchone()[0]
    def leaderboard(self,g,l):
        return self.c.execute("""SELECT p.user_id,p.name,COUNT(r.user_id) c
        FROM participants p LEFT JOIN participants r ON r.giveaway_id=p.giveaway_id AND r.referrer_id=p.user_id
        WHERE p.giveaway_id=? GROUP BY p.user_id ORDER BY c DESC,p.joined_at ASC LIMIT ?""",(g,l)).fetchall()
    def pick_winners(self,g,n):
        ids=[r[0] for r in self.c.execute("SELECT user_id FROM participants WHERE giveaway_id=?",(g,))]
        return random.sample(ids,min(n,len(ids)))
    def finish(self,g): self.c.execute("UPDATE giveaways SET status='ended' WHERE id=?",(g,)); self.c.commit()
    def stats(self):
        return tuple(self.c.execute("SELECT (SELECT COUNT(*) FROM users),(SELECT COUNT(*) FROM giveaways),(SELECT COUNT(*) FROM participants),(SELECT COUNT(*) FROM participants WHERE referrer_id IS NOT NULL)").fetchone())
