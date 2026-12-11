// BNO080::beginSPI()가 제품 ID 응답일 때만 true를 돌려주는지 PC에서 검사한다(#297).
//
// Teensy와 IMU 없이 BNO080.cpp를 그대로 컴파일하고, 가짜 SPI가 정해 둔 패킷을 돌려준다.
// 경우 5개:
//   1. 마지막 응답이 제품 ID 응답(0xF8)이다           -> true
//   2. 마지막 응답이 다른 보고(명령 응답 0xF1)다       -> false (중괄호 누락 결함이 있으면 true)
//   3. 마지막 패킷을 받지 못한다(INT가 HIGH로 남는다) -> false
//   4. 첫 바이트가 0xF8이지만 자이로 채널(5)의 패킷이다 -> false
//   5. 제어 채널이지만 0xF8 한 바이트뿐이다(아래 디버그 출력이 읽는 14바이트보다 짧다) -> false
//
// 빌드와 실행: python tasks.py bno080 (또는 아래 한 줄)
//   c++ -std=c++17 -DARDUINO=100 -I firmware/cosmos/imu_test/host_test \
//       firmware/cosmos/imu_test/host_test/test_begin_spi.cpp firmware/cosmos/imu_test/src/BNO080.cpp
#include <stdio.h>
#include <vector>

#include "../src/BNO080.h"

namespace {

// 트랜잭션(beginTransaction-endTransaction) 하나마다 돌려줄 바이트 목록.
std::vector<std::vector<uint8_t>> g_replies;
size_t g_txn = 0;        // 지금까지 시작한 트랜잭션 수
size_t g_pos = 0;        // 지금 트랜잭션에서 읽은 바이트 수
size_t g_int_high_from = (size_t)-1;  // 이 수만큼 트랜잭션을 시작한 뒤에는 INT가 HIGH(데이터 없음)

const uint8_t PIN_CS = 10, PIN_WAKE = 22, PIN_INT = 21, PIN_RST = 20;  // imu_test.ino와 같은 핀

std::vector<uint8_t> packet(uint8_t channel, std::vector<uint8_t> data) {
  const uint16_t len = (uint16_t)(data.size() + 4);
  std::vector<uint8_t> p = {(uint8_t)(len & 0xFF), (uint8_t)(len >> 8), channel, 0};
  p.insert(p.end(), data.begin(), data.end());
  return p;
}

void reset_fake(std::vector<std::vector<uint8_t>> replies, size_t int_high_from) {
  g_replies = replies;
  g_txn = 0;
  g_pos = 0;
  g_int_high_from = int_high_from;
}

}  // namespace

Stream Serial;
TwoWire Wire;
SPIClass SPI;

void pinMode(uint8_t, uint8_t) {}
void digitalWrite(uint8_t, uint8_t) {}
int digitalRead(uint8_t pin) {
  if (pin == PIN_INT) return g_txn >= g_int_high_from ? HIGH : LOW;
  return LOW;
}
void delay(unsigned long) {}
unsigned long millis() { return 0; }
unsigned long micros() { return 0; }

void SPIClass::begin() {}
void SPIClass::beginTransaction(SPISettings) { g_pos = 0; g_txn++; }
uint8_t SPIClass::transfer(uint8_t) {
  const size_t i = g_txn - 1;
  if (i < g_replies.size() && g_pos < g_replies[i].size()) return g_replies[i][g_pos++];
  g_pos++;
  return 0;
}
void SPIClass::endTransaction() {}

namespace {

// beginSPI의 트랜잭션 순서: 시작 광고 수신, 초기화 응답 수신, 제품 ID 요청 송신, 응답 수신.
std::vector<std::vector<uint8_t>> replies_with_last(std::vector<uint8_t> last) {
  return {
      packet(CHANNEL_COMMAND, {0x00, 0x01}),                   // 시작 광고(내용은 쓰지 않는다)
      packet(CHANNEL_EXECUTABLE, {0x01}),                      // 초기화 응답(내용은 쓰지 않는다)
      {},                                                      // 송신. 받는 바이트는 무시된다
      last,
  };
}

int check(const char* name, bool got, bool want) {
  printf("%s: beginSPI() = %s (기대 %s) %s\n", name, got ? "true" : "false", want ? "true" : "false",
         got == want ? "OK" : "FAIL");
  return got == want ? 0 : 1;
}

}  // namespace

int main() {
  int failures = 0;

  {
    reset_fake(replies_with_last(packet(CHANNEL_CONTROL, {SHTP_REPORT_PRODUCT_ID_RESPONSE, 0, 3, 2,
                                                          0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0})),
               (size_t)-1);
    BNO080 imu(PIN_CS, PIN_WAKE, PIN_INT, PIN_RST);
    failures += check("1 제품 ID 응답", imu.beginSPI(), true);
  }
  {
    reset_fake(replies_with_last(packet(CHANNEL_CONTROL, {SHTP_REPORT_COMMAND_RESPONSE, 0, 0, 0})),
               (size_t)-1);
    BNO080 imu(PIN_CS, PIN_WAKE, PIN_INT, PIN_RST);
    failures += check("2 다른 응답(0xF1)", imu.beginSPI(), false);
  }
  {
    // 제품 ID 요청을 보낸 뒤(트랜잭션 3개) INT가 HIGH로 남는다. 응답 패킷이 오지 않는 경우다.
    reset_fake(replies_with_last({}), 3);
    BNO080 imu(PIN_CS, PIN_WAKE, PIN_INT, PIN_RST);
    failures += check("3 패킷 수신 실패", imu.beginSPI(), false);
  }

  {
    reset_fake(replies_with_last(packet(CHANNEL_GYRO, {SHTP_REPORT_PRODUCT_ID_RESPONSE, 0, 0, 0, 0, 0, 0,
                                                       0, 0, 0, 0, 0, 0, 0, 0, 0})),
               (size_t)-1);
    BNO080 imu(PIN_CS, PIN_WAKE, PIN_INT, PIN_RST);
    failures += check("4 다른 채널의 0xF8", imu.beginSPI(), false);
  }
  {
    reset_fake(replies_with_last(packet(CHANNEL_CONTROL, {SHTP_REPORT_PRODUCT_ID_RESPONSE})), (size_t)-1);
    BNO080 imu(PIN_CS, PIN_WAKE, PIN_INT, PIN_RST);
    failures += check("5 짧은 0xF8 패킷", imu.beginSPI(), false);
  }

  if (failures) {
    printf("FAIL %d건\n", failures);
    return 1;
  }
  printf("beginSPI 검사 5건 통과\n");
  return 0;
}
