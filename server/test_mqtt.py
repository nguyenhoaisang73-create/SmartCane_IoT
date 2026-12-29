"""Broker tạm chỉ nghe loopback. Dùng dữ liệu giả, không truy cập Telegram hay Blynk."""
import asyncio
import json
import socket
from amqtt.broker import Broker
from test_system import packet,ID
from server import *


async def wait(condition):
    for _ in range(100):
        if condition():return
        await asyncio.sleep(.1)
    raise TimeoutError("Không nhận được gói dự kiến")


async def test():
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port=s.getsockname()[1]
    broker=Broker({"listeners":{"default":{"type":"tcp","bind":f"127.0.0.1:{port}"}},
                   "plugins":{"amqtt.plugins.authentication.AnonymousAuthPlugin":{"allow_anonymous":True}}})
    await broker.start()
    server=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id="test-server")
    phone=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id="test-phone")
    db=Store(":memory:")
    b=Bridge(db,server)
    messages=[]
    phone.on_message=lambda c,u,m: messages.append((m.topic,json.loads(m.payload)))
    try:
        for c in (phone,server):
            c.connect_async("127.0.0.1",port,30)
            c.loop_start()
        await wait(lambda:b.connected and phone.is_connected())
        phone.subscribe(TOPIC+"event/#",1)
        phone.publish(TOPIC+"telemetry",json.dumps(packet(clock(),pct=12)))
        await wait(lambda:db.state()["online"])
        sos=json.dumps(packet(clock(),"sos"))
        phone.publish(TOPIC+"event/sos",sos,1)
        await wait(lambda:any(k==TOPIC+"event/stored" and p["event_id"]==ID for k,p in messages))
        assert not any(k==TOPIC+"event/ack" for k,p in messages)
        assert len(db.state()["events"])==2
        http=website(b,"local").test_client()
        assert http.post("/api/ack",json={"event_id":ID},headers={"Authorization":"Bearer local"}).status_code==200
        await wait(lambda:any(k==TOPIC+"event/ack" and p["status"]=="confirmed" and p["event_id"]==ID for k,p in messages))
        phone.publish(TOPIC+"event/sos",sos,1)
        await wait(lambda:len([1 for k,p in messages if k==TOPIC+"event/ack"])==2)
        assert len(db.state()["events"])==2
        print("PASS MQTT localhost · telemetry + low + SOS + stored + web ACK + retry")
    finally:
        for c in (phone,server):c.disconnect()
        await asyncio.sleep(.2)
        for c in (phone,server):c.loop_stop()
        await broker.shutdown()
        db.db.close()


if __name__=="__main__":asyncio.run(test())
