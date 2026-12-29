#include <Arduino.h>
#include <driver/gpio.h>
#include <Wire.h>
#include <TinyGPSPlus.h>
#include <ArduinoJson.h>
#include <Preferences.h>

#include "config.h"
#include "logic.h"
#if !SIM_SENSORS
#include <VL53L1X.h>
VL53L1X tof;
#endif
#include "Link.h"
TinyGPSPlus gps;
HardwareSerial gnss(1);
Preferences prefs;
DistanceLogic distanceLogic;
SosButton button;
constexpr int SOS_STATUS_PIN = SIM_SENSORS ? 42 : -1; // Wokwi test indicator only
String pendingId, pendingPayload;
uint32_t bootId=0,eventSeq=0,lastAttempt=0;
bool storeOk=false, tofOk=false;
double lastLat=0,lastLon=0;
bool havePosition=false,batteryValid=false,lowBattery=false;
float voltage=0,soc=0;
uint32_t lastFixAt=0,feedbackAt=0,lastLowNotice=0;
unsigned feedbackKind=0;

void feedback(unsigned kind){feedbackKind=kind;feedbackAt=millis();}

bool readRegs(uint8_t addr,uint16_t reg,bool wide,uint8_t* b,uint8_t n){
  Wire.beginTransmission(addr);
  if(wide)Wire.write(uint8_t(reg>>8));
  Wire.write(uint8_t(reg));
  if(Wire.endTransmission(false)!=0)return false;
  if(Wire.requestFrom(addr,n)!=n)return false;
  for(uint8_t i=0;i<n;i++)b[i]=Wire.read();
  return true;
}

#if !SIM_SENSORS
uint32_t tofLastFrameAt=0, tofLastAttemptAt=0, tofFrames=0, tofGoodFrames=0;
uint32_t tofInitAttempts=0;
int tofLastRangeStatus=-1, tofLastRawMm=-1;
uint8_t tofI2cStatus=0;

// Retry sensor initialization when the I2C module disconnects or stops ranging.
bool beginTof(){
  tofLastAttemptAt=millis();
  ++tofInitAttempts;
  distanceLogic=DistanceLogic{};
  tofLastRangeStatus=-1;
  tofLastRawMm=-1;
  Wire.beginTransmission(0x29);
  tofI2cStatus=Wire.endTransmission();
  if(tofI2cStatus!=0){
    Serial.printf("TOF init failed: I2C=%u; check VCC/GND/SDA/SCL/PS\n",tofI2cStatus);
    return false;
  }
  tof.setTimeout(100);
  tof.timeoutOccurred();
  bool ready=tof.init();
  if(ready)ready=tof.setDistanceMode(VL53L1X::Long);
  if(ready)ready=tof.setMeasurementTimingBudget(50000);
  if(ready)tof.startContinuous(50);
  tofI2cStatus=tof.last_status;
  bool timedOut=tof.timeoutOccurred();
  ready=ready&&tofI2cStatus==0&&!timedOut;
  tofLastFrameAt=millis();
  Serial.printf("TOF init=%s I2C=%u attempt=%lu\n",ready?"OK":"FAIL",
                tofI2cStatus,(unsigned long)tofInitAttempts);
  return ready;
}

void failTof(const char* reason){
  tofOk=false;
  tofLastAttemptAt=millis();
  distanceLogic=DistanceLogic{};
  Serial.printf("TOF lost: %s I2C=%u; retry in 2 s\n",reason,tofI2cStatus);
}

void printTofStatus(){
  Serial.printf("TOF ready=%d I2C=%u frames=%lu good=%lu status=%d raw_mm=%d attempts=%lu",
                tofOk,tofI2cStatus,(unsigned long)tofFrames,
                (unsigned long)tofGoodFrames,tofLastRangeStatus,tofLastRawMm,
                (unsigned long)tofInitAttempts);
  if(tofFrames)Serial.printf(" frame_age_ms=%lu",(unsigned long)(millis()-tofLastFrameAt));
  Serial.println();
}
#endif

void sampleDistance(uint32_t now){
#if SIM_SENSORS
  // Reduced Wokwi model ONLY. This is NOT the real VL53L1X driver.
  uint8_t b[3];
  if(readRegs(0x29,0x0096,true,b,3)&&b[2]==0)distanceLogic.add((b[0]<<8)|b[1],now);
#else
  if(!tofOk){
    if(uint32_t(now-tofLastAttemptAt)>=2000)tofOk=beginTof();
    return;
  }
  bool ready=tof.dataReady();
  tofI2cStatus=tof.last_status;
  if(tofI2cStatus!=0){failTof("I2C");return;}
  if(!ready){
    if(uint32_t(now-tofLastFrameAt)>=1500)failTof("no frames");
    return;
  }
  int mm=tof.read(false);
  tofI2cStatus=tof.last_status;
  bool timedOut=tof.timeoutOccurred();
  if(tofI2cStatus!=0||timedOut){failTof("read");return;}
  tofLastFrameAt=millis();
  ++tofFrames;
  tofLastRawMm=mm;
  tofLastRangeStatus=int(tof.ranging_data.range_status);
  if(tof.ranging_data.range_status==VL53L1X::RangeValid&&mm>=30&&mm<=4000){
    ++tofGoodFrames;
    distanceLogic.add(mm,tofLastFrameAt);
  }
#endif
}
#if BATTERY_MONITOR_ENABLED
// Approximate state of charge from cell voltage. This is less accurate while
// charging or while Wi-Fi / the motor draws current; battery_v is the measured value.
float estimatedPercent(float v){
  const float volts[]={3.00f,3.30f,3.50f,3.60f,3.70f,3.80f,3.90f,4.00f,4.10f,4.20f};
  const float pct[]  ={0,    5,    10,   20,   40,   60,   75,   85,   95,   100};
  if(v<=volts[0])return 0;
  for(unsigned i=1;i<sizeof(volts)/sizeof(volts[0]);i++)
    if(v<volts[i])return pct[i-1]+(v-volts[i-1])*(pct[i]-pct[i-1])/(volts[i]-volts[i-1]);
  return 100;
}
void sampleBattery(){
  // Convert GPIO4 voltage to cell voltage using the measured divider ratio.
  // 6 dB range accommodates about 1.26 V at a full 4.2 V cell.
  uint32_t sumMv=0;
  for(int i=0;i<16;i++)sumMv+=analogReadMilliVolts(BATTERY_ADC_PIN);
  voltage=(sumMv/16.0f)*BATTERY_ADC_FACTOR/1000.0f;
  batteryValid=voltage>=2.5f&&voltage<=4.3f;
  if(!batteryValid){soc=0;lowBattery=false;return;}
  soc=estimatedPercent(voltage);
  if(soc<=15)lowBattery=true;else if(soc>=20)lowBattery=false;
}
#endif
void updateGps(uint32_t now){
  while(gnss.available())gps.encode(gnss.read());
  if(gps.location.isUpdated()&&gps.location.isValid()&&gps.location.age()<2000){
    lastLat=gps.location.lat();lastLon=gps.location.lng();lastFixAt=now;havePosition=true;
  }
}
String payload(bool sosEvent){
  JsonDocument j;uint32_t now=millis();
  j["schema"]=1;j["device_id"]=DEVICE_ID;j["type"]=sosEvent?"sos":"telemetry";
  j["uptime_ms"]=now;
  if(sosEvent)j["event_id"]=pendingId;
  j["distance_valid"]=distanceLogic.zone!=Zone::FAULT;
  if(distanceLogic.filtered>=0)j["distance_mm"]=distanceLogic.filtered;else j["distance_mm"]=nullptr;
  j["zone"]=zoneName(distanceLogic.zone);j["battery_valid"]=batteryValid;
  if(batteryValid)j["battery_low"]=lowBattery;else j["battery_low"]=nullptr;
  if(batteryValid){j["battery_v"]=voltage;j["battery_pct"]=soc;}else{j["battery_v"]=nullptr;j["battery_pct"]=nullptr;}
  const uint32_t age=now-lastFixAt;
  bool usable=havePosition&&age<=300000;
  j["gps_valid"]=havePosition&&age<=5000;
  j["location_source"]=!usable?"unavailable":age<=5000?"live":"last_known";
  if(havePosition)j["location_age_ms"]=age;else j["location_age_ms"]=nullptr;
  if(usable){j["lat"]=lastLat;j["lon"]=lastLon;}else{j["lat"]=nullptr;j["lon"]=nullptr;}
  String s;serializeJson(j,s);return s;
}
void commitSos(){
  if(pendingId.length()){Serial.println("SOS already pending; keep existing event_id");feedback(3);return;}
  char suffix[10];snprintf(suffix,sizeof(suffix),"-%08lx",(unsigned long)esp_random());
  pendingId=String(DEVICE_ID)+"-"+String(bootId)+"-"+String(++eventSeq)+suffix;
  pendingPayload=payload(true);
  // One atomic NVS value contains BOTH event_id (inside JSON) and snapshot.
  bool saved=storeOk&&prefs.putString("outbox",pendingPayload)>0;
  Serial.printf("SOS pending id=%s persisted=%d\n",pendingId.c_str(),saved);
  if(!saved)Serial.println("STORAGE ERROR: pending event is RAM-only");
  lastAttempt=millis();feedback(3);
}
void acceptAck(const char* id){
  if(!pendingId.length()||pendingId!=id){Serial.println("ACK ignored: event_id mismatch/no pending event");return;}
  // Clear durable copy before success feedback; retry safely if erase fails.
  if(storeOk&&prefs.isKey("outbox")&&!prefs.remove("outbox")){Serial.println("ACK storage clear failed; keep pending");return;}
  Serial.printf("ACK matched id=%s (application acknowledgement)\n",id);
  pendingId="";pendingPayload="";feedback(2);
}

void serialCommands(){
  static String line;
  while(Serial.available()){
    char c=Serial.read();if(c=='\r')continue;
    if(c!='\n'){if(line.length()<120)line+=c;continue;}
    line.trim();
    if(line=="pair")Link::pairing();
    if(line=="gps"){
      Serial.printf("GPS bytes=%lu | NMEA_OK=%lu | checksum_err=%lu | ",
                    (unsigned long)gps.charsProcessed(),
                    (unsigned long)gps.passedChecksum(),
                    (unsigned long)gps.failedChecksum());
      if(gps.satellites.isValid()&&gps.satellites.age()<=5000)
        Serial.printf("sat_used=%lu",(unsigned long)gps.satellites.value());
      else Serial.print("sat_used=?");
      Serial.printf(" | fresh=%d\n",havePosition&&millis()-lastFixAt<=5000);
    }
#if !SIM_SENSORS
    if(line=="tof")printTofStatus();
#endif
    if(line=="status")Serial.println(payload(false));
    if(line=="help")Serial.println("tof | gps | status | help | pair");
    line="";
  }
}
void driveMotor(uint32_t now){
  // Digital 0/1 patterns: real motor must have a regulated 3.0 V supply.
  bool on=false;uint32_t phase=now%1000;
  switch(distanceLogic.zone){
    case Zone::DANGER:on=true;break;
    case Zone::NEAR:on=(now%350)<100;break;
    case Zone::FAR:on=(now%800)<80;break;
    case Zone::FAULT:on=(phase<60)||(phase>=150&&phase<210);break;
    default:break;
  }
  // Obstacle/sensor-fault warning takes priority over other haptic messages.
  if(distanceLogic.zone==Zone::CLEAR && feedbackKind){
    uint32_t t=now-feedbackAt;
    if(t>1600)feedbackKind=0;
    else if(feedbackKind==2)on=t<600; // application ACK
    else if(feedbackKind==1)on=t<100||(t>=250&&t<350); // armed
    else if(feedbackKind==4)on=t<70||(t>=200&&t<270)||(t>=400&&t<470); // low battery
    else on=t<120; // cancel/pending
  }
  // S8550 la PNP phia duong: LOW bat, HIGH tat. Wokwi LED active HIGH.
  digitalWrite(MOTOR_PIN, SIM_SENSORS ? (on ? HIGH : LOW) : (on ? LOW : HIGH));
}
const char* sosPhase(){if(pendingId.length())return "WAIT_ACK";if(button.armed)return "CANCEL_WINDOW";if(button.stable)return "HOLD";return "IDLE";}
void setup(){
  Serial.begin(115200);if(SOS_STATUS_PIN>=0){pinMode(SOS_STATUS_PIN,OUTPUT);digitalWrite(SOS_STATUS_PIN,LOW);}
  // Dat muc tat truoc khi bat output de tranh kich rung luc khoi dong.
  gpio_set_level((gpio_num_t)MOTOR_PIN, SIM_SENSORS ? 0 : 1);
  pinMode(MOTOR_PIN,OUTPUT);
  digitalWrite(MOTOR_PIN, SIM_SENSORS ? LOW : HIGH);
  pinMode(SOS_PIN,INPUT_PULLUP);Wire.begin(SDA_PIN,SCL_PIN);Wire.setClock(100000);Wire.setTimeOut(20);
#if BATTERY_MONITOR_ENABLED
  pinMode(BATTERY_ADC_PIN,INPUT);analogSetPinAttenuation(BATTERY_ADC_PIN,ADC_6db);
#endif
  gnss.begin(9600,SERIAL_8N1,GNSS_RX,GNSS_TX);
  // Tách SOS thật khỏi hàng đợi cũ của bản MOCK.
  storeOk=prefs.begin("cane_iot",false);
  if(storeOk){bootId=prefs.getUInt("boot",0)+1;storeOk=prefs.putUInt("boot",bootId)>0;}
  if(!storeOk)bootId=esp_random();
  if(storeOk){pendingPayload=prefs.getString("outbox","");if(pendingPayload.length()){
    JsonDocument j;if(!deserializeJson(j,pendingPayload))pendingId=String(j["event_id"]|"");
    if(!pendingId.length()){Serial.println("Invalid NVS outbox; clear manually before demo");pendingPayload="";}
  }}
#if !SIM_SENSORS
  tofOk=beginTof();
#endif
  bool bleOk=storeOk && Link::begin(prefs);
  Serial.printf("READY BLE=%d restored_sos=%s (pair for private key)\n",bleOk,pendingId.c_str());
  Serial.println("Hold SOS 2 s, release; press again within 5 s to cancel. help for commands.");
}
void loop(){
  uint32_t now=millis();static uint32_t sampled=0,teleAt=0,logAt=0;
  updateGps(now);serialCommands();
  if(now-sampled>=50){sampled=now;sampleDistance(now);}
  now=millis();
  distanceLogic.tick(now);
#if BATTERY_MONITOR_ENABLED
  static uint32_t batAt=0;
  if(now-batAt>=1000){batAt=now;sampleBattery();}
#endif
  if(lowBattery&&(lastLowNotice==0||now-lastLowNotice>=60000)){lastLowNotice=now;feedback(4);Serial.println("LOW BATTERY <=15% (estimated)");}
  bool wasPressed=button.stable;
  ButtonEvent e=button.tick(digitalRead(SOS_PIN)==LOW,now);
  if(button.stable!=wasPressed){
    Serial.printf("SOS BUTTON GPIO1=%s phase=%s\n",button.stable?"LOW / PRESSED":"HIGH / RELEASED",sosPhase());
    if(!button.stable && !button.armed && !pendingId.length() && uint32_t(now-button.pressedAt)<2000)Serial.println("SHORT PRESS: ignored; hold until SOS ARMED (2 seconds)");
  }
  if(e==ButtonEvent::ARMED){Serial.println("SOS ARMED: 5 s cancel window");feedback(1);}
  if(e==ButtonEvent::CANCELLED){Serial.println("SOS CANCELLED: no event created");feedback(3);}
  if(e==ButtonEvent::COMMIT)commitSos();
  if(Link::confirmed(pendingId))acceptAck(pendingId.c_str());
  // Đọc trạng thái hiện tại kể cả khi SOS cũ đang chờ xác nhận.
  if(now-teleAt>=1000){
    teleAt=now;
    JsonDocument j;
    j["d"]=DEVICE_ID; j["b"]=bootId; j["t"]=now;
    j["z"]=zoneName(distanceLogic.zone); j["mm"]=distanceLogic.filtered;
    j["p"]=sosPhase();
    if(batteryValid){j["mv"]=int(voltage*1000+0.5f);j["pct"]=int(soc+0.5f);j["low"]=lowBattery;}
    if(havePosition && now-lastFixAt<=300000){
      j["a"]=now-lastFixAt; j["x"]=lastLat; j["y"]=lastLon;
    }
    if(gps.satellites.isValid()&&gps.satellites.age()<5000)j["sat"]=gps.satellites.value();
    j["nmea"]=gps.passedChecksum();
    if(pendingId.length() && eventSeq) j["since"]=uint32_t(now-lastAttempt);
    Link::send(j,pendingId);
  }
  if(now-logAt>=1000){logAt=now;Serial.printf("STATE mm=%d zone=%s battery=%s %.2fV ~%.0f%% gps_fresh=%d sos=%s\n",distanceLogic.filtered,zoneName(distanceLogic.zone),batteryValid?"OK":"FAULT",voltage,soc,havePosition&&(now-lastFixAt<=5000),pendingId.length()?pendingId.c_str():"none");}
  if(SOS_STATUS_PIN>=0){bool lamp=pendingId.length()?true:button.armed?((now%500)<250):button.stable;digitalWrite(SOS_STATUS_PIN,lamp?HIGH:LOW);}
  static uint32_t sosLogAt=0;
  if(now-sosLogAt>=500){sosLogAt=now;if(button.stable||button.armed||pendingId.length())Serial.printf("SOS UI phase=%s hold_ms=%lu cancel_remaining_ms=%lu\n",sosPhase(),button.stable?(unsigned long)(now-button.pressedAt):0UL,button.armed?(unsigned long)(5000-min(uint32_t(5000),uint32_t(now-button.armedAt))):0UL);}
  driveMotor(now);delay(2);
}
