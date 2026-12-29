// Biên dịch trên máy tính. Dùng chính logic.h của firmware.
#include "../SmartCane/logic.h"
#include <cassert>
#include <cstdio>

int main(){
    DistanceLogic tof;
    tof.tick(10);assert(tof.zone==Zone::FAULT);
    uint32_t t=15;
    auto feed=[&](int mm){for(int n=0;n<5;n++)tof.add(mm,t+=50);};
    feed(1800);assert(tof.zone==Zone::CLEAR);
    feed(1200);assert(tof.zone==Zone::FAR);
    feed(840);assert(tof.zone==Zone::NEAR);
    feed(440);assert(tof.zone==Zone::DANGER);
    feed(550);assert(tof.zone==Zone::DANGER);
    feed(620);assert(tof.zone==Zone::NEAR);
    tof.tick(t+501);assert(tof.zone==Zone::FAULT&&tof.filtered==-1);
    t+=510;feed(1800);assert(tof.zone==Zone::CLEAR);
    SosButton btn;
    using E=ButtonEvent;
    auto press=[&](uint32_t at,bool down){
        btn.tick(down,at);return btn.tick(down,at+31);
    };
    press(0,true);press(300,false);assert(!btn.armed);
    press(1000,true);assert(btn.tick(true,3030)==E::NONE);
    assert(btn.tick(true,3031)==E::ARMED);
    press(3200,false);assert(press(3800,true)==E::CANCELLED);
    press(4000,false);assert(btn.tick(false,10000)==E::NONE);
    press(11000,true);assert(btn.tick(true,13031)==E::ARMED);
    press(13200,false);assert(btn.tick(false,18030)==E::NONE);
    assert(btn.tick(false,18031)==E::COMMIT);
    assert(btn.tick(false,19000)==E::NONE);
    press(UINT32_MAX-1000,true);assert(btn.tick(true,1060)==E::ARMED);
    assert(btn.tick(true,6060)==E::COMMIT);
    assert(btn.tick(true,9060)==E::NONE);
    puts("PASS: zones, hysteresis, sensor timeout, recovery, short press, arm, cancel, commit, timer wrap");
}
