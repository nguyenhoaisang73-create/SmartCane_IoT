"""Logic thuần của SmartCane. Thời gian dùng mili giây Unix, tuổi mẫu dùng ms."""
import json
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone, timedelta

DEVICE = "cane-demo-01"
TOPIC = "cane/" + DEVICE + "/"
VN = timezone(timedelta(hours=7))


def clock():
    return int(time.time()*1000)


def number(v, lo, hi):
    return type(v) in (int, float) and lo <= v <= hi


def location(samples, now):
    """Ưu tiên GPS gậy, rồi Android, cuối cùng là vị trí gần nhất trong 5 phút."""
    old = []
    for origin in ("cane_gps", "phone"):
        p = samples.get(origin)
        if not p:
            continue
        age = max(0, now - p["at"])
        if age > 300000:
            continue
        fresh = age <= (5000 if origin == "cane_gps" else 30000)
        v = dict(source=origin if fresh else "last_known", origin=origin, age_ms=age,
                 lat=p["lat"], lon=p["lon"], accuracy_m=p.get("accuracy_m"))
        if fresh and not p.get("stale") and (origin == "phone" or samples.get("ble")):
            return v
        v["source"] = "last_known"
        old.append(v)
    return min(old, key=lambda p:p["age_ms"]) if old else dict(
        source="unavailable", origin=None, lat=None, lon=None, age_ms=None, accuracy_m=None)


def normalize(msg, kind, now):
    if not isinstance(msg,dict) or msg.get("schema")!=2 or msg.get("device_id")!=DEVICE or msg.get("type")!=kind:
        raise ValueError("schema/device/type")
    ts = msg.get("sent_ms")
    if not number(ts, 1, now+15000) or (kind=="telemetry" and now-ts>30000):
        raise ValueError("timestamp")
    ts = min(ts,now)
    c = msg.get("cane") if msg.get("ble") is True else {}
    if not isinstance(c,dict) or (msg.get("ble") is True and c.get("d")!=DEVICE):
        raise ValueError("cane")
    dt = msg.get("read_age_ms",0)
    if not number(dt,0,7000):
        raise ValueError("read_age_ms")
    valid = bool(c)
    battery = valid and number(c.get("mv"),2500,4300) and number(c.get("pct"),0,100)
    zone = c.get("z")
    if zone not in ("NEAR","FAR","DANGER","CLEAR","FAULT") or not number(c.get("mm"),30,4000):
        zone = "FAULT" if valid else None
    s = dict(ble=valid, sent_ms=ts, received_ms=now, device_id=DEVICE,
             zone=zone,distance_mm=c.get("mm") if zone and zone!="FAULT" else None,
             battery_pct=c["pct"] if battery else None,
             battery_v=c["mv"]/1000 if battery else None,
             battery_low=(c.get("low") is True or c["pct"]<=15) if battery else None,
             sat=c.get("sat") if number(c.get("sat"),0,255) else None,
             nmea=c.get("nmea") if number(c.get("nmea"),0,2**32) else None,
             phase=c.get("p") if c.get("p") in ("IDLE","HOLD","CANCEL_WINDOW","WAIT_ACK") else None)
    if number(c.get("a"),0,300000) and number(c.get("x"),-90,90) and number(c.get("y"),-180,180):
        s["cane_gps"]=dict(lat=c["x"],lon=c["y"],at=ts-dt-c["a"])
    p=msg.get("phone")
    if isinstance(p,dict) and number(p.get("age_ms"),0,300000) and number(p.get("accuracy_m"),0,100) and number(p.get("lat"),-90,90) and number(p.get("lon"),-180,180):
        s["phone"]=dict(lat=p["lat"],lon=p["lon"],at=ts-p["age_ms"],accuracy_m=round(p["accuracy_m"]))
    if kind=="sos":
        eid=msg.get("event_id")
        if not isinstance(eid,str) or not re.fullmatch(re.escape(DEVICE)+r"-[0-9]{1,10}-[0-9]{1,10}-[0-9a-f]{8}",eid) or c.get("id")!=eid:
            raise ValueError("event_id")
        s["event_id"]=eid
        s["event_ms"]=ts-dt-c["since"] if number(c.get("since"),0,2**32) else None
    return s


def message(s, kind, now):
    pct=s["battery_pct"]
    lines=["🆘 SOS • Gậy thông minh" if kind=="sos" else "🔋 Pin gậy yếu"]
    if kind=="sos":
        lines.append(s["event_id"])
        if s["event_ms"] is None:
            lines.append("SOS khôi phục sau khởi động. Chưa rõ giờ nhấn.")
        else:
            lines.append("Giờ kích hoạt " + datetime.fromtimestamp(s["event_ms"]/1000,VN).strftime("%H:%M:%S %d/%m/%Y"))
    lines.append(f"Pin gậy ước tính {pct}%" if pct is not None else "Chưa đo được pin")
    if kind=="sos":
        l=location(s,now)
        if l["lat"] is None:
            lines.append("Chưa có vị trí. Hãy liên hệ ngay với người dùng.")
        else:
            name="điện thoại" if l["origin"]=="phone" else "GPS gậy"
            label="Vị trí cũ" if l["source"]=="last_known" else "Vị trí"
            lines.append(f"{label} từ {name} lúc "+datetime.fromtimestamp((now-l["age_ms"])/1000,VN).strftime("%H:%M:%S %d/%m/%Y"))
            if l["accuracy_m"] is not None:
                lines.append(f'Sai số Android báo khoảng {l["accuracy_m"]} m')
            lines.append(f'https://maps.google.com/?q={l["lat"]:.6f},{l["lon"]:.6f}')
    return "\n".join(lines)


class Store:
    def __init__(self, path, notify=False):
        self.notify=notify
        self.lock=threading.RLock()
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS readings(at INTEGER PRIMARY KEY, data TEXT);
            CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,kind TEXT,created_ms INTEGER,
                text TEXT,confirmed_ms INTEGER,delivery TEXT,next_try INTEGER DEFAULT 0,attempt INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS flags(name TEXT PRIMARY KEY,value INTEGER);
        """)

    def add(self, eid, kind, s, now):
        self.db.execute("INSERT OR IGNORE INTO events(id,kind,created_ms,text,delivery) VALUES(?,?,?,?,?)",
            (eid,kind,now,message(s,kind,now),"pending" if self.notify else "off"))

    def ingest(self, kind, msg, now=None):
        now=now or clock()
        s=normalize(msg,kind,now)
        with self.lock,self.db:
            if kind=="sos":
                eid=s["event_id"]
                self.add(eid,kind,s,now)
                return "confirmed" if self.db.execute("SELECT confirmed_ms FROM events WHERE id=?",(eid,)).fetchone()[0] else "stored"
            if kind!="telemetry":
                raise ValueError("kind")
            row=self.db.execute("SELECT data FROM readings ORDER BY at DESC LIMIT 1").fetchone()
            if row:
                prev=json.loads(row[0])
                if prev["sent_ms"]>s["sent_ms"]:
                    return None
                for origin in ("phone","cane_gps"):
                    if origin not in s and origin in prev and now-prev[origin]["at"]<=300000:
                        # Khi mất BLE chỉ giữ tọa độ cũ với nhãn rõ ràng.
                        s[origin]=prev[origin]
                        s[origin]["stale"]=True
            self.db.execute("INSERT OR REPLACE INTO readings VALUES(?,?)",(now,json.dumps(s)))
            self.db.execute("DELETE FROM readings WHERE at<?",(now-86400000,))
            self.db.execute("DELETE FROM events WHERE created_ms<? AND (confirmed_ms IS NOT NULL OR kind='low')",(now-30*86400000,))
            pct=s["battery_pct"]
            if pct is not None:
                low=self.db.execute("SELECT value FROM flags WHERE name='low'").fetchone()
                if pct<=15 and not (low and low[0]):
                    self.add("low-"+str(now),"low",s,now)
                    self.db.execute("INSERT OR REPLACE INTO flags VALUES('low',1)")
                elif pct>=20:
                    self.db.execute("INSERT OR REPLACE INTO flags VALUES('low',0)")
        return s

    def confirm(self, eid):
        if not isinstance(eid,str):
            return False
        with self.lock,self.db:
            result=self.db.execute("UPDATE events SET confirmed_ms=COALESCE(confirmed_ms,?) WHERE kind='sos' AND id=?",(clock(),eid))
            return result.rowcount==1

    def state(self,now=None):
        now=now or clock()
        with self.lock:
            rows=self.db.execute("SELECT at,data FROM readings ORDER BY at DESC LIMIT 120").fetchall()
            events=[dict(r) for r in self.db.execute("SELECT id,kind,created_ms,text,confirmed_ms,delivery FROM events ORDER BY (kind='sos' AND confirmed_ms IS NULL) DESC,created_ms DESC LIMIT 40")]
        history=[]
        for at,raw in reversed(rows):
            s=json.loads(raw)
            loc=location(s,at)
            history.append(dict(at=at,battery_pct=s["battery_pct"],zone=s["zone"],distance_mm=s["distance_mm"],
                                lat=loc["lat"],lon=loc["lon"],source=loc["source"]))
        if not rows:
            s=dict(received_ms=None,ble=False,device_id=DEVICE)
        s["online"]=bool(rows and 0<=now-s["sent_ms"]<=20000 and now-s["received_ms"]<=20000)
        if not s["online"]:
            s["ble"]=False
            for k in ("battery_pct","battery_v","battery_low","distance_mm","zone","sat","phase","nmea"):
                s[k]=None
            for k in ("phone","cane_gps"):
                if k in s:s[k]["stale"]=True
        s["location"]=location(s,now)
        for k in ("cane_gps","phone"):s.pop(k,None)
        return dict(s,history=history,events=events,demo=False)
