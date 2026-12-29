#pragma once
#include <stdint.h>

enum class Zone {CLEAR, FAR, NEAR, DANGER, FAULT};
inline const char* zoneName(Zone z) {
  switch(z){case Zone::CLEAR:return "CLEAR";case Zone::FAR:return "FAR";
  case Zone::NEAR:return "NEAR";case Zone::DANGER:return "DANGER";default:return "FAULT";}
}
// Millisecond subtraction is safe across uint32_t millis() rollover.
struct DistanceLogic {
  int samples[5]={}; unsigned count=0, pos=0; uint32_t lastValid=0;
  bool seen=false; Zone zone=Zone::FAULT; int filtered=-1;
  void add(int mm,uint32_t now) {
    if(mm<30 || mm>4000) return;
    samples[pos++%5]=mm; if(count<5)count++;
    int a[5];for(unsigned i=0;i<count;i++)a[i]=samples[i];
    for(unsigned i=0;i<count;i++)for(unsigned j=i+1;j<count;j++)if(a[j]<a[i]){int t=a[i];a[i]=a[j];a[j]=t;}
    filtered=a[count/2];lastValid=now;seen=true;
    // Hysteresis 100 mm on leaving each warning zone.
    if(zone==Zone::DANGER && filtered<=600)return;
    if(zone==Zone::NEAR && filtered>500 && filtered<=1100)return;
    if(zone==Zone::FAR && filtered>1000 && filtered<=1600)return;
    zone=filtered<=500?Zone::DANGER:filtered<=1000?Zone::NEAR:filtered<=1500?Zone::FAR:Zone::CLEAR;
  }
  void tick(uint32_t now) {
    if(!seen || uint32_t(now-lastValid)>500){zone=Zone::FAULT;count=0;pos=0;filtered=-1;}
  }
};

enum class ButtonEvent {NONE, ARMED, CANCELLED, COMMIT};
struct SosButton {
  bool raw=false,stable=false,armed=false,used=false,released=false;
  uint32_t changeAt=0,pressedAt=0,armedAt=0;
  ButtonEvent tick(bool down,uint32_t now) {
    if(down!=raw){raw=down;changeAt=now;}
    if(raw!=stable && uint32_t(now-changeAt)>=30){
      stable=raw;
      if(stable){pressedAt=now;if(armed&&released){armed=false;used=true;return ButtonEvent::CANCELLED;}}
      else {if(armed)released=true;else used=false;}
    }
    if(!armed && stable && !used && uint32_t(now-pressedAt)>=2000){
      armed=true;used=true;released=false;armedAt=now;return ButtonEvent::ARMED;
    }
    if(armed && uint32_t(now-armedAt)>=5000){armed=false;used=stable;return ButtonEvent::COMMIT;}
    return ButtonEvent::NONE;
  }
};