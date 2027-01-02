// The logger: reads the buttons, logs every score change, and presses the
// scoreboard's buttons. docs/serial-protocol.md describes the USB commands.
#include <Arduino.h>
#include <LittleFS.h>
#include <esp_timer.h>

#include <optional>
#include <string>

#include "score_core.h"
#include "web.h"

namespace {

using score_core::Gesture;

constexpr char kLogPath[] = "/score.jsonl";
constexpr size_t kTailBytes = 512;
constexpr size_t kMaxCommand = 64;
constexpr int64_t kClockToleranceMs = 500;

score_core::GestureDetector detector;
score_core::Pulser pulser;
score_core::Score score;
score_core::Counters counters;
std::optional<int64_t> utc_at_start;  // UTC milliseconds when the board started
bool clock_logged = false;            // the log can date events from before the clock was set
bool log_ok = false;
std::string command;

uint64_t UpMs() { return static_cast<uint64_t>(esp_timer_get_time()) / 1000; }

std::optional<int64_t> UtcMs(uint64_t up_ms) {
  if (!utc_at_start) return std::nullopt;
  return *utc_at_start + static_cast<int64_t>(up_ms);
}

void Log(const char* type) {
  const uint64_t up_ms = UpMs();
  ++counters.seq;
  const std::string line =
      score_core::FormatEvent({counters.seq, counters.boot, up_ms, UtcMs(up_ms), type, score});
  // Closing the file after each line is what makes it survive a power loss.
  File file = LittleFS.open(kLogPath, "a");
  log_ok = file && file.print(line.c_str()) == line.size();
  file.close();
}

// A phone sends its clock each time the page opens. Log it only when that
// changes something.
void SetClockFromPhone(int64_t start) {
  const bool moved = !utc_at_start || llabs(start - *utc_at_start) > kClockToleranceMs;
  if (!moved && clock_logged) return;
  utc_at_start = start;
  Log("clock");
  clock_logged = log_ok;
}

void OpenLog() {
  // The first start on a new board has no file system yet.
  if (!LittleFS.begin(false) && !LittleFS.begin(true)) return;
  File file = LittleFS.open(kLogPath, "r");
  if (!file) return;
  if (file.size() > kTailBytes) file.seek(file.size() - kTailBytes);
  std::string tail;
  while (file.available()) tail.push_back(static_cast<char>(file.read()));
  file.close();
  counters = score_core::LastCounters(tail);
  if (!tail.empty() && tail.back() != '\n') {
    File repair = LittleFS.open(kLogPath, "a");
    repair.print('\n');
    repair.close();
  }
}

void PrintInfo() {
  const uint64_t up_ms = UpMs();
  const auto utc = UtcMs(up_ms);
  Serial.printf("{\"boot\":%lu,\"seq\":%lu,\"up_ms\":%llu,\"utc_ms\":%s,\"log_ok\":%s}\n",
                static_cast<unsigned long>(counters.boot), static_cast<unsigned long>(counters.seq),
                static_cast<unsigned long long>(up_ms), utc ? std::to_string(*utc).c_str() : "null",
                log_ok ? "true" : "false");
}

void PrintLog() {
  File file = LittleFS.open(kLogPath, "r");
  uint8_t buffer[256];
  while (file && file.available()) {
    const size_t size = file.read(buffer, sizeof buffer);
    Serial.write(buffer, size);
  }
  file.close();
  Serial.println("END");
}

void Run(const std::string& line) {
  if (line == "INFO") {
    PrintInfo();
  } else if (line == "LOG") {
    PrintLog();
  } else if (line == "WIFI") {
    web::PrintNetwork();
  } else if (line.rfind("TIME ", 0) == 0) {
    const int64_t utc = strtoll(line.c_str() + 5, nullptr, 10);
    if (utc > 0) utc_at_start = utc - static_cast<int64_t>(UpMs());
    Serial.println(utc > 0 ? "OK" : "ERROR");
  } else if (line == "CLEAR " + std::to_string(counters.seq)) {
    // The number proves that the computer has the whole log. Keep the counters
    // going, so that event numbers never repeat.
    if (LittleFS.exists(kLogPath) && !LittleFS.remove(kLogPath)) {
      Serial.println("ERROR");  // a phone is downloading it
      return;
    }
    clock_logged = false;
    score = {};
    pulser.Add(Gesture::kBoth);
    Log("reset");
    Serial.println(log_ok ? "OK" : "ERROR");
  } else {
    Serial.println("ERROR");
  }
}

void ReadCommands() {
  while (Serial.available() > 0) {
    const char c = static_cast<char>(Serial.read());
    if (c == '\n') {
      Run(command);
      command.clear();
    } else if (c != '\r' && command.size() < kMaxCommand) {
      command.push_back(c);
    }
  }
}

void Write(score_core::Outputs outputs) {
#if defined(PIN_HOME_OUTPUT) && defined(PIN_GUEST_OUTPUT)
  digitalWrite(PIN_HOME_OUTPUT, outputs.home ? HIGH : LOW);
  digitalWrite(PIN_GUEST_OUTPUT, outputs.guest ? HIGH : LOW);
#else
  (void)outputs;
#endif
}

}  // namespace

void setup() {
#if defined(PIN_HOME_OUTPUT) && defined(PIN_GUEST_OUTPUT)
  pinMode(PIN_HOME_OUTPUT, OUTPUT);
  pinMode(PIN_GUEST_OUTPUT, OUTPUT);
#endif
  Write({});
  pinMode(PIN_HOME_BUTTON, INPUT_PULLUP);
  pinMode(PIN_GUEST_BUTTON, INPUT_PULLUP);
#ifdef PIN_ANTENNA_SELECT
  // The metal case blocks the antenna on the board. Use the external one.
  pinMode(PIN_ANTENNA_SELECT, OUTPUT);
  digitalWrite(PIN_ANTENNA_SELECT, HIGH);
#endif
  Serial.begin(115200);
  OpenLog();
  ++counters.boot;
  Log("boot");
  // The scoreboard may show an old score, so start both from 0.
  pulser.Add(Gesture::kBoth);
  // The buttons come before the web server, which has priority 1.
  vTaskPrioritySet(nullptr, 2);
  if (!web::Start(kLogPath)) Serial.println("Wi-Fi failed");
}

void loop() {
  const uint64_t now = UpMs();
  const auto gesture = detector.Update(now, digitalRead(PIN_HOME_BUTTON) == LOW,
                                       digitalRead(PIN_GUEST_BUTTON) == LOW);
  if (gesture) {
    // At a limit nothing changes, and the scoreboard must not see the press.
    if (const char* type = score_core::Apply(*gesture, score)) {
      pulser.Add(*gesture);
      Log(type);
    }
  }
  Write(pulser.Update(now));
  ReadCommands();
  if (const auto start = web::TakeClock()) SetClockFromPhone(*start);
  web::Publish({score, counters.seq, utc_at_start.has_value(), log_ok});
  delay(1);
}
