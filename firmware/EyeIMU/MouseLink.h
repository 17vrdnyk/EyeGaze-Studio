#pragma once
// ESP32 Arduino core 2.0.17. Only one paired mouse interface, no keyboard.
#include <BLEDevice.h>
#include <BLEHIDDevice.h>
#include <BLESecurity.h>
#include <BLE2902.h>

namespace MouseLink {
#ifdef ABSOLUTE_MOUSE
constexpr bool absolute = true;
#else
constexpr bool absolute = false;
#endif
// Report 1. Two buttons + padding, followed by signed relative or unsigned absolute X/Y.
static uint8_t descriptor[] = {
  0x05,1, 0x09,2, 0xA1,1, 0x85,1, 0x09,1, 0xA1,0,
  0x05,9, 0x19,1, 0x29,2, 0x15,0, 0x25,1, 0x95,2, 0x75,1, 0x81,2,
  0x95,1, 0x75,6, 0x81,3, 0x05,1, 0x09,0x30, 0x09,0x31,
#ifdef ABSOLUTE_MOUSE
  0x15,0, 0x26,0xff,0x7f, 0x75,16, 0x95,2, 0x81,2,
#else
  0x15,0x81, 0x25,0x7f, 0x75,8, 0x95,2, 0x81,6,
#endif
  0xc0, 0xc0
};
static BLECharacteristic* input;
static BLEAdvertising* adv;
static volatile bool linked = false, secured = false, enabled = false;
static bool advertising = false, pressed = false;
static uint32_t opened, lastCommand, lastStatus, pressAt;
static int lastX = 0, lastY = 0;
static volatile bool resetPending = false;
static char line[48];
static size_t n = 0;
static bool overflow = false;
static uint32_t firstByte = 0;

class Link : public BLEServerCallbacks {
  void onConnect(BLEServer*) override { linked = true; enabled = false; resetPending = true; }
  void onDisconnect(BLEServer*) override {
    enabled = false;
    secured = false;
    linked = false;
    resetPending = true;
    auto cccd=static_cast<BLE2902*>(input->getDescriptorByUUID(BLEUUID((uint16_t)0x2902)));
    if (cccd) cccd->setNotifications(false);
  }
};
class Security : public BLESecurityCallbacks {
  uint32_t onPassKeyRequest() override { return 0; }
  void onPassKeyNotify(uint32_t) override {}
  bool onConfirmPIN(uint32_t) override { return false; }
  bool onSecurityRequest() override { return true; }
  void onAuthenticationComplete(esp_ble_auth_cmpl_t auth) override { secured = auth.success; }
};

inline bool ready() {
  if (!linked || !secured) return false;
  auto cccd = static_cast<BLE2902*>(input->getDescriptorByUUID(BLEUUID((uint16_t)0x2902)));
  return cccd && cccd->getNotifications();
}
inline void begin() {
  BLEDevice::init(absolute ? "EyeGaze Point" : "EyeGaze Mouse");
  BLEDevice::setEncryptionLevel(ESP_BLE_SEC_ENCRYPT);
  BLEDevice::setSecurityCallbacks(new Security());
  auto server = BLEDevice::createServer();
  server->setCallbacks(new Link());
  auto hid = new BLEHIDDevice(server);
  input = hid->inputReport(1);
  hid->manufacturer()->setValue("EyeGaze project");
  hid->hidInfo(0x00, 0x00);
  hid->reportMap(descriptor, sizeof(descriptor));
  hid->startServices();
  auto security = new BLESecurity();
  security->setCapability(ESP_IO_CAP_NONE);
  security->setAuthenticationMode(ESP_LE_AUTH_BOND);
  security->setInitEncryptionKey(ESP_BLE_ENC_KEY_MASK | ESP_BLE_ID_KEY_MASK);
  security->setRespEncryptionKey(ESP_BLE_ENC_KEY_MASK | ESP_BLE_ID_KEY_MASK);
  adv = server->getAdvertising();
  adv->setAppearance(HID_MOUSE);
  adv->addServiceUUID(hid->hidService()->getUUID());
  adv->setScanResponse(true);
}
inline void report(int x, int y, uint8_t button) {
  if (!ready()) return;
  uint8_t v[5] = {button, uint8_t(x), uint8_t(y), 0, 0};
  if (absolute) {
    v[2] = uint8_t(x >> 8); v[3] = uint8_t(y); v[4] = uint8_t(y >> 8);
  }
  input->setValue(v, absolute ? 5 : 3);
  input->notify();
}
inline void release() {
  if (pressed) report(absolute ? lastX : 0, absolute ? lastY : 0, 0);
  pressed = false;
}
inline void stop() { enabled = false; release(); }
inline void discardPending() {
  stop();
  n = 0;
  overflow = false;
  while (Serial.available()) Serial.read();
}

inline void command(const char* line, uint32_t now) {
  if (!strcmp(line, "PAIR") && !linked && !enabled) {
    adv->start(); advertising = true; opened = now; return;
  }
  if (!strcmp(line, "STOP")) { stop(); return; }
  if (!ready()) return;
  if (!strcmp(line, "ARM")) { release(); enabled = true; lastCommand = now; return; }
  if (!enabled) return;
  if (!strcmp(line, "HOLD")) { release(); lastCommand = now; return; }
  int x, y, button;
  char mode, extra;
  if (sscanf(line, "%c,%6d,%6d,%1d%c", &mode, &x, &y, &button, &extra) != 4
      || mode != (absolute ? 'A' : 'R') || button < 0 || button > 2
      || (absolute ? (x < 0 || x > 32767 || y < 0 || y > 32767)
                   : (x < -127 || x > 127 || y < -127 || y > 127))) {
    stop(); return;
  }
  lastCommand = now;
  if (pressed) return;
  lastX = x; lastY = y;
  report(x, y, button);
  if (button) { pressed = true; pressAt = now; }
}
inline void tick() {
  const uint32_t now = millis();
  if (resetPending || digitalRead(0) == LOW || (enabled && now-lastCommand > 350) ||
      Serial.available() > 96 || (n && now-firstByte>100)) {
    resetPending = false;
    discardPending();
  }
  if (!ready()) stop();
  if (pressed && now-pressAt >= 32) release();
  if (advertising && (linked || now-opened > 60000)) {
    if (!linked) adv->stop();
    advertising = false;
  }
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      line[n] = '\0';
      if (!overflow && digitalRead(0) == HIGH) command(line, now);
      else stop();
      n = 0; overflow = false;
    } else if (c != '\r') {
      if (!n) firstByte = now;
      if (n < sizeof(line)-1 && c >= 32 && c <= 126) line[n++] = c;
      else {overflow = true; stop();}
    }
  }
  if (now-lastStatus >= 150) {
    Serial.printf("#HID,%s,%s\n", absolute ? "absolute" : "relative",
      !linked ? (advertising ? "pairing" : "offline") :
      (!ready() ? "connecting" : (enabled ? "armed" : "ready")));
    lastStatus = now;
  }
}
}  // namespace MouseLink
