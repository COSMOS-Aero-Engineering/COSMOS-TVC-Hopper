// 호스트 검사용 SPI 대역(stub). 트랜잭션마다 미리 정한 응답 바이트를 돌려준다(#297).
#pragma once
#include "Arduino.h"

#define MSBFIRST 1
#define SPI_MODE3 3

struct SPISettings {
  SPISettings(uint32_t, uint8_t, uint8_t) {}
};

class SPIClass {
public:
  void begin();
  void beginTransaction(SPISettings);
  uint8_t transfer(uint8_t out);
  void endTransaction();
};

extern SPIClass SPI;
