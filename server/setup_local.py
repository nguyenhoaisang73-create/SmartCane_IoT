"""Thiết lập lần đầu trên laptop. Chỉ ghi vào settings.json ở máy của bạn."""
import getpass
import json
from pathlib import Path
import secrets
import urllib.request

folder=Path(__file__).resolve().parent


def ask(text):
    return input(text+" ").strip()


def discover(token):
    # Không gửi tin cho ai. Chỉ đọc phản hồi có mã ngẫu nhiên trong chat riêng.
    phrase="cane"+secrets.token_hex(4)
    print("Mở chat riêng với bot bằng tài khoản người thân, bấm Start rồi gửi đúng mã",phrase)
    input("Sau khi gửi mã, nhấn Enter tại đây. ")
    try:
        url="https://api.telegram.org/bot"+token+"/getUpdates"
        req=urllib.request.Request(url,data=b'{"allowed_updates":["message","callback_query"]}',
                                   headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=10) as f:
            for item in json.load(f)["result"]:
                m=item.get("message",{})
                if m.get("text")==phrase and m["chat"]["type"]=="private":
                    return str(m["chat"]["id"]),str(m["from"]["id"])
    except Exception:
        print("Chưa đọc được Telegram. Kiểm tra mạng, token, webhook và tiến trình bot khác.")
    return None,None


def setup():
    path=folder/"settings.json"
    if path.exists():
        print("Đã có settings.json. Muốn thay đổi, hãy chỉnh trực tiếp tệp này. Không gửi tệp ra ngoài.")
        return
    cfg=json.loads((folder/"settings.example.json").read_text(encoding="utf8"))
    m=cfg["mqtt"]
    m["host"]=ask("Tên miền MQTT, không thêm ssl:// hay cổng")
    m["user"]=ask("Tài khoản MQTT dành cho máy chủ")
    m["password"]=getpass.getpass("Mật khẩu MQTT (ẩn khi gõ) ")
    if not m["host"] or "/" in m["host"] or ":" in m["host"] or not m["user"] or not m["password"]:
        raise SystemExit("Cần đủ thông tin broker. Chạy lại sau khi tạo tài khoản.")
    if ask("Kết nối Telegram riêng ngay? (y/n)").lower()=="y":
        token=getpass.getpass("Token bot từ BotFather (ẩn khi gõ) ").strip()
        chat,user=discover(token)
        if chat:
            cfg["telegram"].update(token=token,chat_id=chat,user_ids=[user])
            print("Đã tìm thấy tài khoản Telegram nhận cảnh báo.")
        else:
            print("Không tìm thấy mã. Tạm tắt Telegram. Bạn có thể cấu hình lại trong settings.json.")
    cfg["web_password"]=secrets.token_urlsafe(18)
    path.write_text(json.dumps(cfg,indent=2),encoding="utf8")
    print("Đã lưu cấu hình riêng. Mật khẩu xem web nằm trong settings.json ở mục web_password.")


if __name__=="__main__":setup()
