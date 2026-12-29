#pragma once
// Wokwi: 1. Physical sensors: 0. Select independently of transport.
#define SIM_SENSORS 0
constexpr int SDA_PIN=8, SCL_PIN=9, GNSS_RX=7, GNSS_TX=6;
constexpr int SOS_PIN=1, MOTOR_PIN=2;
// Battery voltage measured at GPIO4 through the assembled divider.
// Calibration from two simultaneous multimeter readings: cell 3.84 V,
// divider output 1.15 V. Recalibrate if the wiring/resistors change.
// MAX17043 is not used.
#define BATTERY_MONITOR_ENABLED 1
constexpr int BATTERY_ADC_PIN=4;
constexpr float BATTERY_ADC_FACTOR=3.84f/1.15f;
constexpr char DEVICE_ID[]="cane-demo-01"; // Change per physical device.
