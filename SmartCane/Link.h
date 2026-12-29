#pragma once
#include <BLEDevice.h>
#include <BLEServer.h>
#include <mbedtls/gcm.h>
#include <esp_random.h>

// Android đọc một bản tin đã mã hóa, rồi ghi lại mã xác nhận 16 byte
// chỉ khi người thân xác nhận đúng sự kiện. Không đưa khóa lên MQTT.
namespace Link {
constexpr char SERVICE[] = "612ed001-9fc3-4710-9650-35ccb2c34700";
constexpr char DATA[]    = "612ed002-9fc3-4710-9650-35ccb2c34700";
constexpr char RECEIPT[] = "612ed003-9fc3-4710-9650-35ccb2c34700";
BLECharacteristic *data=nullptr;
uint8_t key[16], receipt[16];
QueueHandle_t inbox=nullptr;
struct Frame {uint8_t bytes[500]; uint16_t len;};
QueueHandle_t latest=nullptr;
// Giữ nguyên khung trong suốt một lần đọc GATT nhiều đoạn.
class Reader : public BLECharacteristicCallbacks {
  void onRead(BLECharacteristic *c) override {
    Frame f;
    if(xQueuePeek(latest,&f,0))c->setValue(f.bytes,f.len);
  }
};
String activeId;

String hex(const uint8_t *v, size_t n) {
  String r; char pair[3];
  for(size_t i=0;i<n;i++){snprintf(pair,3,"%02x",v[i]); r+=pair;}
  return r;
}
class Received : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic *c) override {
    if(c->getLength()==16 && inbox) xQueueSend(inbox,c->getData(),0);
  }
};
bool begin(Preferences& prefs) {
  BLEDevice::init("SmartCane");
  BLEDevice::setMTU(517);
  if(prefs.getBytesLength("blekey")!=sizeof(key)){
    esp_fill_random(key,sizeof(key));
    if(prefs.putBytes("blekey",key,sizeof(key))!=sizeof(key)) return false;
  }
  if(prefs.getBytes("blekey",key,sizeof(key))!=sizeof(key))return false;
  inbox=xQueueCreate(4,16);
  latest=xQueueCreate(1,sizeof(Frame));
  if(!inbox||!latest)return false;
  auto server=BLEDevice::createServer();
  server->advertiseOnDisconnect(true);
  auto service=server->createService(SERVICE);
  data=service->createCharacteristic(DATA,BLECharacteristic::PROPERTY_READ);
  data->setCallbacks(new Reader());
  auto ack=service->createCharacteristic(RECEIPT,BLECharacteristic::PROPERTY_WRITE);
  ack->setCallbacks(new Received());
  service->start();
  auto adv=BLEDevice::getAdvertising();
  adv->addServiceUUID(SERVICE);
  adv->setScanResponse(true);
  adv->start();
  return true;
}
void pairing(){
  if(data)Serial.printf("BLE MAC=%s KEY=%s (PRIVATE)\n",
    BLEDevice::getAddress().toString().c_str(),hex(key,16).c_str());
  else Serial.println("BLE unavailable");
}
bool confirmed(const String& event){
  uint8_t b[16];
  if(!inbox || !xQueueReceive(inbox,b,0) || !event.length() || event!=activeId)return false;
  return memcmp(b,receipt,16)==0;
}
// AES-GCM 128 bit. Bản tin = nonce 12 byte | JSON mã hóa | tag 16 byte.
void send(JsonDocument& j, const String& event) {
  if(!data)return;
  if(activeId!=event){activeId=event; esp_fill_random(receipt,sizeof(receipt));}
  if(event.length()){j["id"]=event; j["r"]=hex(receipt,16);}
  String s; serializeJson(j,s);
  Frame f{};
  auto& frame=f.bytes;
  if(s.length()+28>sizeof(frame)){Serial.println("BLE oversized");return;}
  esp_fill_random(frame,12);
  mbedtls_gcm_context ctx;
  mbedtls_gcm_init(&ctx);
  int rc=mbedtls_gcm_setkey(&ctx,MBEDTLS_CIPHER_ID_AES,key,128);
  if(!rc)rc=mbedtls_gcm_crypt_and_tag(&ctx,MBEDTLS_GCM_ENCRYPT,s.length(),
      frame,12,nullptr,0,(const uint8_t*)s.c_str(),frame+12,16,frame+12+s.length());
  mbedtls_gcm_free(&ctx);
  if(!rc){f.len=s.length()+28;xQueueOverwrite(latest,&f);}
}
}
