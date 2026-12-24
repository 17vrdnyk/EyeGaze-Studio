// ESP32 Dev Module + MPU-6050 + paired BLE mouse. No illumination output.
#include <Arduino.h>
#include <Wire.h>
#include "MouseLink.h"

constexpr uint8_t ADDRESS = 0x68;  // AD0 low
constexpr int SDA_PIN = 21, SCL_PIN = 22;
constexpr uint32_t INTERVAL_US = 10000;

bool writeReg(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(ADDRESS);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission() == 0;
}

bool readRegs(uint8_t reg, uint8_t *data, size_t count) {
  Wire.beginTransmission(ADDRESS);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(ADDRESS, count, true) != count) return false;
  for (size_t i = 0; i < count; ++i) data[i] = Wire.read();
  return true;
}

int16_t signedWord(const uint8_t *p) {
  return static_cast<int16_t>((uint16_t(p[0]) << 8) | p[1]);
}

bool configure() {
  uint8_t id;
  if (!readRegs(0x75, &id, 1) || id != 0x68 || !writeReg(0x6B, 1)) return false;
  delay(100);
  return writeReg(0x1A, 3) && writeReg(0x19, 9)   // DLPF on, 1 kHz / 10
      && writeReg(0x1B, 0) && writeReg(0x1C, 0);   // 250 deg/s, 2 g
}

void setup() {
  Serial.begin(115200);
  pinMode(0, INPUT_PULLUP);
  MouseLink::begin();
  Wire.begin(SDA_PIN, SCL_PIN, 400000);
  Wire.setTimeOut(25);
  while (!configure()) {
    MouseLink::stop();
    Serial.println("# MPU6050 missing: check address, power and I2C");
    delay(1000);
  }
}

void loop() {
  MouseLink::tick();
  static uint32_t last = 0;
  uint32_t now = micros();
  if (uint32_t(now - last) < INTERVAL_US) {
    delay(1);
    return;
  }
  last = uint32_t(now - last) < 2 * INTERVAL_US ? last + INTERVAL_US : now;
  uint8_t d[14];
  if (!readRegs(0x3B, d, sizeof d)) {
    MouseLink::stop();
    Serial.println("# MPU6050 read error");
    // Restore sensor configuration after brownout. Discard queued movement.
    do {
      delay(250);
      Serial.println("# MPU6050 recovering");
    } while (!configure());
    MouseLink::discardPending();
    last=micros();
    return;
  }
  // Skip temperature at bytes 6 and 7. Timestamp, acceleration in g, gyro in deg/s.
  Serial.printf("%lu,%.5f,%.5f,%.5f,%.4f,%.4f,%.4f\n",
                static_cast<unsigned long>(now),
                signedWord(d)/16384.0, signedWord(d+2)/16384.0, signedWord(d+4)/16384.0,
                signedWord(d+8)/131.0, signedWord(d+10)/131.0, signedWord(d+12)/131.0);
}
