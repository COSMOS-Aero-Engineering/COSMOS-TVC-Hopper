// 호스트 검사용 Wire 대역(stub). I2C 경로는 이 검사가 쓰지 않는다(#297).
#pragma once
#include "Arduino.h"

class TwoWire : public Stream {
public:
  void begin() {}
  void beginTransmission(uint8_t) {}
  uint8_t endTransmission(bool = true) { return 0; }
  size_t write(uint8_t) { return 1; }
  uint8_t requestFrom(uint8_t, size_t) { return 0; }
  void setClock(uint32_t) {}
};

extern TwoWire Wire;
