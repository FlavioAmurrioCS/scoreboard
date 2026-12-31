// The scoring rules, without any hardware calls, so they can be tested on a
// computer. Times are milliseconds since the board started.
#pragma once

#include <cstddef>
#include <cstdint>
#include <optional>
#include <string>

namespace score_core {

enum class Gesture { kHomePress, kHomeHold, kGuestPress, kGuestHold, kBoth };

struct Timing {
  uint32_t debounce_ms = 30;  // a contact must be steady for this long
  uint32_t lockout_ms = 400;  // after a press, ignore the same button this long
  uint32_t hold_ms = 1000;    // holding one button this long takes a point away
  uint32_t both_ms = 300;     // holding both buttons this long resets the score
};

// Removes the bounce of one button.
class Button {
 public:
  bool Update(uint64_t now, bool raw, uint32_t debounce_ms);

 private:
  bool stable_ = false;
  bool last_raw_ = false;
  uint64_t changed_at_ = 0;
};

// Turns two buttons into gestures. Call Update every few milliseconds.
class GestureDetector {
 public:
  explicit GestureDetector(Timing timing = {}) : timing_(timing) {}
  std::optional<Gesture> Update(uint64_t now, bool home_raw, bool guest_raw);

 private:
  struct Side {
    Button button;
    bool was_down = false;
    bool active = false;  // this press can still become a gesture
    uint64_t down_at = 0;
    uint64_t locked_until = 0;
  };
  bool Track(uint64_t now, bool raw, Side& side);
  std::optional<Gesture> Single(uint64_t now, bool down, Side& side, Gesture press, Gesture hold);

  Timing timing_;
  Side home_;
  Side guest_;
  bool both_down_ = false;
  uint64_t both_since_ = 0;
};

struct Score {
  int home = 0;
  int guest = 0;
};

// Applies a gesture. Returns the event type for the log, or nullptr if the
// score is at its limit and nothing changes.
const char* Apply(Gesture gesture, Score& score);

struct Event {
  uint32_t seq = 0;
  uint32_t boot = 0;
  uint64_t up_ms = 0;
  std::optional<int64_t> utc_ms;
  const char* type = "";
  Score score;
};

// Writes one line of the log. docs/score-log.md describes the format.
std::string FormatEvent(const Event& event);

struct Counters {
  uint32_t seq = 0;
  uint32_t boot = 0;
};

// Finds the counters to continue from in the end of a log. Ignores a last
// line that a power loss cut off.
Counters LastCounters(const std::string& tail);

struct PulseTiming {
  uint32_t press_ms = 100;
  uint32_t hold_ms = 1500;
  uint32_t both_ms = 600;
  uint32_t gap_ms = 150;
};

struct Outputs {
  bool home = false;
  bool guest = false;
};

// Presses the scoreboard's buttons, one gesture at a time.
class Pulser {
 public:
  explicit Pulser(PulseTiming timing = {}) : timing_(timing) {}
  // Returns false if too many gestures are waiting.
  bool Add(Gesture gesture);
  Outputs Update(uint64_t now);

 private:
  static constexpr size_t kCapacity = 16;
  uint32_t Length(Gesture gesture) const;

  PulseTiming timing_;
  Gesture queue_[kCapacity] = {};
  size_t head_ = 0;
  size_t count_ = 0;
  bool running_ = false;
  uint64_t started_at_ = 0;
};

}  // namespace score_core
