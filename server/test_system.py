"""Chạy cục bộ. Không kết nối dịch vụ bên ngoài và không dùng mật khẩu thật."""
import json
import tempfile
import unittest
from unittest.mock import Mock
from pathlib import Path
from core import Store, DEVICE, TOPIC, clock
from server import Bridge, Telegram, website, datastreams

ID=DEVICE+"-2-1-d09e517f"


def packet(now,kind="telemetry",pct=65):
    c=dict(d=DEVICE,b=2,t=15000,z="NEAR",mm=850,p="IDLE",sat=6,nmea=128,
           x=10.123456,y=106.123456,a=700)
    if pct is not None:c.update(pct=pct,mv=3800,low=pct<=15)
    obj=dict(schema=2,device_id=DEVICE,type=kind,sent_ms=now,ble=True,read_age_ms=300,cane=c,
             phone=dict(lat=11.222222,lon=107.222222,age_ms=1000,accuracy_m=24))
    if kind=="sos":
        c.update(id=ID,p="WAIT_ACK",since=9000)
        obj["event_id"]=ID
    return obj


class Cases(unittest.TestCase):
    def setUp(self):
        self.db=Store(":memory:",True)
        self.bridge=Bridge(self.db,Mock())
        self.t=clock()
        self.p=packet(self.t)
        self.bot=Telegram(self.bridge,dict(chat_id="-21",user_ids=[88],token="test"))
        self.bot.call=Mock()
    def tearDown(self):self.db.db.close()
    def read(self):
        self.db.ingest("telemetry",self.p,self.t)
        return self.db.state(self.t)

    def test_choose_cane(self):
        s=self.read()
        self.assertEqual(s["location"]["source"],"cane_gps")
        self.assertEqual(s["location"]["age_ms"],1000)
        self.assertEqual(s["battery_v"],3.8)
        self.assertEqual(datastreams(s,{"position":"POS"}),{"POS":[106.123456,10.123456]})

    def test_fallback(self):
        self.p["cane"]["a"]=5500
        l=self.read()["location"]
        self.assertEqual(l["source"],"phone")
        self.assertEqual(l["accuracy_m"],24)

    def test_no_ble(self):
        self.read()
        self.p["ble"]=False
        s=self.read()
        self.assertEqual(s["location"]["source"],"phone")
        self.assertIsNone(s["distance_mm"])
        self.assertIsNone(s["battery_pct"])

    def test_old_and_expired(self):
        self.p["cane"]["a"]=13000
        self.p["phone"]["age_ms"]=60000
        self.assertEqual(self.read()["location"]["source"],"last_known")
        s=self.db.state(self.t+305000)
        self.assertFalse(s["online"])
        self.assertIsNone(s["location"]["lat"])

    def test_no_position(self):
        self.p["cane"]["x"]=123
        self.p["phone"]["accuracy_m"]=501
        self.assertEqual(self.read()["location"]["source"],"unavailable")

    def test_battery(self):
        for n,pct in enumerate([None,15,14,16,None,15,20,15]):
            self.t+=5000
            self.p=packet(self.t,pct=pct)
            self.read()
            self.assertEqual(len(self.db.state(self.t)["events"]),0 if n==0 else 2 if n==7 else 1)

    def test_restart_and_resend(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"cane.sqlite"
            p=packet(self.t,"sos")
            db=Store(path)
            self.assertEqual(db.ingest("sos",p),"stored")
            db.db.close()
            db=Store(path)
            self.assertTrue(db.confirm(ID))
            self.assertEqual(db.ingest("sos",p),"confirmed")
            self.assertEqual(len(db.state()["events"]),1)
            db.db.close()

    def test_reject_bad_message(self):
        self.p["device_id"]="other"
        with self.assertRaises(ValueError):self.read()
        self.p=packet(self.t-40000)
        with self.assertRaises(ValueError):self.read()
        msg=Mock(topic=TOPIC+"event/sos",payload=json.dumps(packet(self.t,"sos")).encode(),retain=True)
        self.bridge.message(None,None,msg)
        self.assertFalse(self.db.state()["events"])

    def test_telegram(self):
        self.db.ingest("sos",packet(self.t,"sos"))
        self.bot.send_next()
        self.bot.send_next()
        self.assertEqual(self.bot.call.call_count,1)
        self.assertIn("maps.google",self.bot.call.call_args.kwargs["text"])
        query={"from":{"id":9},"message":{"chat":{"id":-21}},"id":"1","data":"ack:"+ID}
        self.assertFalse(self.bot.callback(query))
        query["from"]["id"]=88
        self.assertTrue(self.bot.callback(query))
        self.assertEqual(self.bridge.broker.publish.call_args.args[0],TOPIC+"event/ack")

    def test_retry_api(self):
        p=packet(self.t,"sos")
        del p["phone"],p["cane"]["x"]
        self.db.ingest("sos",p)
        self.bot.call.side_effect=TimeoutError()
        self.bot.send_next()
        e=self.db.state()["events"][0]
        self.assertEqual(e["delivery"],"pending")
        self.assertNotIn("maps.google",e["text"])

    def test_location_telegram(self):
        self.p["ble"]=False
        self.read()
        self.bridge.connected=True
        m={"from":{"id":17},"chat":{"id":-21},"text":"/vitri"}
        self.bot.command(m)
        self.bot.call.assert_not_called()
        m["from"]["id"]=88
        self.bot.command(m)
        self.assertIn("Mất BLE",self.bot.call.call_args.kwargs["text"])
        self.assertIn("11.222222",self.bot.call.call_args.kwargs["text"])

    def test_auth_and_ack(self):
        client=website(self.bridge,"test").test_client()
        h={"Authorization":"Bearer test"}
        self.db.ingest("sos",packet(self.t,"sos"))
        self.assertEqual(client.get("/api/state").status_code,401)
        self.assertEqual(client.post("/api/ack",json={"event_id":ID}).status_code,401)
        self.assertEqual(client.post("/api/ack",json={"event_id":"bad"},headers=h).status_code,404)
        self.assertEqual(client.post("/api/ack",json={"event_id":ID},headers=h).status_code,200)
        self.assertTrue(client.get("/api/state",headers=h).json["events"][0]["confirmed_ms"])
        with client.get("/") as page:self.assertEqual(page.status_code,200)


if __name__=="__main__":unittest.main(verbosity=2)
