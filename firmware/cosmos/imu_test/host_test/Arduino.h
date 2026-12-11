// 호스트 검사용 Arduino 대역(stub). BNO080.cpp를 Teensy 없이 PC에서 컴파일하려고 쓴다(#297).
// 실제 Arduino API의 일부만 흉내 낸다. 핀 동작은 fake_hw.h의 FakeHw가 정한다.
#pragma once
#include <stdint.h>
#include <stddef.h>
#include <math.h>
#include <string.h>

typedef bool boolean;
typedef uint8_t byte;

#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1
#define INPUT_PULLUP 2
#define HEX 16
#define DEC 10
#define F(s) (s)

void pinMode(uint8_t pin, uint8_t mode);
void digitalWrite(uint8_t pin, uint8_t value);
int digitalRead(uint8_t pin);
void delay(unsigned long ms);
unsigned long millis();
unsigned long micros();

class Stream {
public:
  template <typename T> size_t print(T) { return 0; }
  template <typename T> size_t print(T, int) { return 0; }
  template <typename T> size_t println(T) { return 0; }
  template <typename T> size_t println(T, int) { return 0; }
  size_t println() { return 0; }
  int available() { return 0; }
  int read() { return -1; }
};

extern Stream Serial;
