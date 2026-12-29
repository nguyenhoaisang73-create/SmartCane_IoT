"""Ghép bot sau khi đã chạy thử MQTT. Dừng máy chủ trước khi dùng."""
from setup_local import folder, discover, getpass, json
path=folder/"settings.json"
if not path.exists():raise SystemExit("Chạy setup_local.py trước.")
cfg=json.loads(path.read_text(encoding="utf-8-sig"))
if cfg["telegram"]["token"]:raise SystemExit("Bot đã được cấu hình. Xem lại settings.json.")
token=getpass.getpass("Token bot mới từ BotFather (ẩn khi gõ) ").strip()
chat,user=discover(token)
if chat:
    cfg["telegram"].update(token=token,chat_id=chat,user_ids=[user])
    path.write_text(json.dumps(cfg,indent=2),encoding="utf8")
    print("Ghép xong. Khởi động lại máy chủ.")
else:print("Chưa ghép được. Giữ nguyên cấu hình.")
