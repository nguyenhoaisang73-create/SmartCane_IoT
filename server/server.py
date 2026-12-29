"""SmartCane • MQTT, Telegram, Blynk tùy chọn và web riêng của gia đình."""
import hmac
import json
from pathlib import Path
import ssl
import threading
import time
import urllib.request
import paho.mqtt.client as mqtt
from flask import Flask, request, jsonify, send_file, abort
from waitress import serve
from core import DEVICE, TOPIC, Store, clock

HERE=Path(__file__).resolve().parent


def client(name, user, password):
    c=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id=name)
    c.username_pw_set(user,password)
    c.tls_set_context(ssl.create_default_context())
    c.reconnect_delay_set(2,40)
    return c


class Bridge:
    def __init__(self, db, broker):
        self.db,self.broker=db,broker
        self.connected=False
        broker.on_connect=self.connect
        broker.on_subscribe=self.subscribed
        broker.on_disconnect=self.disconnected
        broker.on_message=self.message

    def connect(self,c,user,flags,reason,props):
        if reason.is_failure:
            print("MQTT từ chối kết nối", reason,flush=True)
        else:
            c.subscribe([(TOPIC+"telemetry",0),(TOPIC+"event/sos",1)])

    def subscribed(self,c,user,mid,reasons,props):
        self.connected=len(reasons)==2 and all(not r.is_failure for r in reasons)
        print("Máy chủ đã đăng ký MQTT" if self.connected else "Kiểm tra quyền đọc MQTT",flush=True)

    def disconnected(self,*args):
        self.connected=False

    def respond(self,eid,stage):
        path="event/ack" if stage=="confirmed" else "event/stored"
        self.broker.publish(TOPIC+path,json.dumps(dict(device_id=DEVICE,event_id=eid,status=stage)),qos=1,retain=False)

    def confirm(self,eid):
        if not self.db.confirm(eid):
            return False
        self.respond(eid,"confirmed")
        return True

    def message(self,c,user,msg):
        if msg.retain or len(msg.payload)>8192:return
        kind={TOPIC+"telemetry":"telemetry",TOPIC+"event/sos":"sos"}.get(msg.topic)
        if kind is None:return
        try:
            data=json.loads(msg.payload)
            result=self.db.ingest(kind,data)
            if kind=="sos":self.respond(data["event_id"],result)
        except (ValueError,TypeError,KeyError,RecursionError):
            print("Bỏ bản tin sai cấu trúc hoặc sai thời gian",flush=True)
        except Exception as e:
            print("Không lưu / trả lời được",type(e).__name__,flush=True)


def website(bridge,password):
    app=Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=1024)
    @app.after_request
    def headers(resp):
        resp.headers.update({"Cache-Control":"no-store","X-Frame-Options":"DENY",
            "X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer",
            "Content-Security-Policy":"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'"})
        return resp
    @app.before_request
    def check():
        if request.path.startswith("/api/"):
            supplied=request.headers.get("Authorization","").encode()
            if not password or not hmac.compare_digest(supplied,("Bearer "+password).encode()):
                abort(401)
    @app.get("/")
    def index():
        return send_file(HERE/"dashboard.html")
    @app.get("/api/state")
    def state():
        return jsonify(**bridge.db.state(),mqtt=bridge.connected)
    @app.post("/api/ack")
    def confirm():
        data=request.get_json()
        if not isinstance(data,dict) or not bridge.confirm(data.get("event_id")):abort(404)
        return jsonify(ok=True)
    return app


class Telegram:
    def __init__(self,bridge,config):
        self.bridge=bridge
        self.store=bridge.db
        self.chat=str(config["chat_id"])
        self.users={str(x) for x in config["user_ids"]}
        self.url="https://api.telegram.org/bot"+config["token"]+"/"

    def call(self,method,**body):
        req=urllib.request.Request(self.url+method,data=json.dumps(body).encode(),
                                   headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=18) as response:
            result=json.load(response)
        if not result.get("ok"):raise RuntimeError("telegram")
        return result["result"]

    def send_next(self):
        with self.store.lock:
            row=self.store.db.execute("""SELECT * FROM events WHERE delivery='pending'
                AND confirmed_ms IS NULL AND next_try<=? ORDER BY (kind='sos') DESC,created_ms LIMIT 1""",
                (clock(),)).fetchone()
        if not row:return
        args=dict(chat_id=self.chat,text=row["text"],disable_web_page_preview=True)
        if row["kind"]=="sos":
            args["reply_markup"]={"inline_keyboard":[[{"text":"Tôi đã nhận SOS","callback_data":"ack:"+row["id"]}]]}
        try:
            self.call("sendMessage",**args)
        except Exception:
            delay=min(300,5*(2**min(6,row["attempt"])))
            with self.store.lock,self.store.db:
                self.store.db.execute("UPDATE events SET attempt=attempt+1,next_try=? WHERE id=?",
                                      (clock()+1000*delay,row["id"]))
            print("Telegram chưa gửi được, sẽ thử lại",flush=True)
            return
        with self.store.lock,self.store.db:
            self.store.db.execute("UPDATE events SET delivery='sent' WHERE id=?",(row["id"],))

    def callback(self,q):
        allowed=str(q.get("message",{}).get("chat",{}).get("id"))==self.chat and str(q.get("from",{}).get("id")) in self.users
        data=q.get("data","")
        ok=allowed and data.startswith("ack:") and self.bridge.confirm(data[4:])
        self.call("answerCallbackQuery",callback_query_id=q["id"],
                  text="Đã ghi nhận xác nhận" if ok else "Không được phép hoặc sai sự kiện")
        return ok

    def command(self,m):
        if (str(m.get("chat",{}).get("id"))!=self.chat or
            str(m.get("from",{}).get("id")) not in self.users or
            m.get("text","").split("@")[0].strip()!="/vitri"):
            return
        s=self.store.state()
        l=s["location"]
        text=["SmartCane • "+DEVICE]
        if not self.bridge.connected or not s["online"]:
            text.append("Thiếu dữ liệu mới từ máy chủ hoặc điện thoại.")
        elif not s["ble"]:
            text.append("Mất BLE. Điện thoại có thể đang ở xa gậy.")
        if l["lat"] is None:
            text.append("Chưa có tọa độ trong 5 phút qua.")
        else:
            old=l["source"]=="last_known" or not self.bridge.connected
            source="điện thoại" if l["origin"]=="phone" else "GPS gậy"
            text.append(("Vị trí cũ • " if old else "Vị trí • ")+source+f' • {l["age_ms"]//1000} giây trước')
            if l["accuracy_m"] is not None:text.append(f'Sai số khoảng {l["accuracy_m"]} m')
            text.append(f'https://maps.google.com/?q={l["lat"]:.6f},{l["lon"]:.6f}')
        if s.get("battery_pct") is not None:text.append(f'Pin gậy ước tính {s["battery_pct"]}%')
        self.call("sendMessage",chat_id=self.chat,text="\n".join(text),disable_web_page_preview=True)

    def poll(self):
        offset=0
        while True:
            try:
                for update in self.call("getUpdates",offset=offset,timeout=10,allowed_updates=["callback_query","message"]):
                    offset=update["update_id"]+1
                    if "callback_query" in update:self.callback(update["callback_query"])
                    if "message" in update:self.command(update["message"])
            except Exception:
                print("Không đọc được phản hồi Telegram. Kiểm tra bot và webhook.",flush=True)
                time.sleep(10)

    def worker(self):
        while True:
            try:self.send_next()
            except Exception as e:print("Lỗi hàng đợi",type(e).__name__,flush=True)
            time.sleep(1)


def datastreams(s,names):
    loc=s["location"]
    values={k:s.get(k) for k in ("battery_pct","battery_v","distance_mm","zone","phase")}
    values.update(online=int(s["online"]),ble=int(s["ble"]),source=loc["source"],battery_valid=int(s.get("battery_pct") is not None))
    if loc["source"] in ("phone","cane_gps"):values["position"]=[loc["lon"],loc["lat"]]
    return {name:values[k] for k,name in names.items() if name and values.get(k) is not None}


def mirror(config,db):
    c=client("sc-"+DEVICE,"device",config["token"])
    c.on_connect=lambda client,u,f,reason,p:print("Blynk MQTT",reason,flush=True)
    c.connect_async(config["host"],8883,45)
    c.loop_start()
    while True:
        if c.is_connected():
            values=datastreams(db.state(),config["streams"])
            if values:c.publish("batch_ds",json.dumps(values),qos=1)
        time.sleep(10)


def start(fn,*args):
    threading.Thread(target=fn,args=args,daemon=True).start()


def main():
    path=HERE/"settings.json"
    if not path.exists():raise SystemExit("Cần sao chép settings.example.json thành settings.json rồi điền thông tin.")
    cfg=json.loads(path.read_text(encoding="utf-8-sig"))
    m=cfg["mqtt"]; tg=cfg["telegram"]; bl=cfg["blynk"]
    password=cfg["web_password"]
    if not (password.isascii() and len(password.strip())>=16 and all(m.get(k) for k in ("host","user","password"))):
        raise SystemExit("Cần tài khoản MQTT và mật khẩu web ít nhất 16 ký tự ASCII.")
    if tg["token"] and not (tg["chat_id"] and tg["user_ids"]):
        raise SystemExit("Điền chat_id và danh sách user_ids được xác nhận Telegram.")
    db=Store(HERE/"smartcane.sqlite",bool(tg["token"]))
    mqtt_client=client("server-"+DEVICE,m["user"],m["password"])
    bridge=Bridge(db,mqtt_client)
    mqtt_client.connect_async(m["host"],int(m["port"]),35)
    mqtt_client.loop_start()
    if tg["token"]:
        bot=Telegram(bridge,tg)
        start(bot.worker);start(bot.poll)
    if bl["token"]:start(mirror,bl,db)
    print("Telegram",bool(tg["token"])," | Blynk",bool(bl["token"]),flush=True)
    print("Web nội bộ http://127.0.0.1:"+str(cfg["web_port"]),flush=True)
    serve(website(bridge,password),host="127.0.0.1",port=int(cfg["web_port"]))


if __name__=="__main__":main()
