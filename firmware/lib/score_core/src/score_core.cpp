#include "score_core.h"

#include <cinttypes>
#include <cstdio>
#include <cstdlib>

namespace score_core {

namespace {
constexpr int kMaxScore = 99;

std::optional<uint32_t> Number(const std::string& line, const char* key) {
  const size_t at = line.find(key);
  if (at == std::string::npos) return std::nullopt;
  return static_cast<uint32_t>(
      std::strtoul(line.c_str() + at + std::string(key).size(), nullptr, 10));
}
}  // namespace

bool Button::Update(uint64_t now, bool raw, uint32_t debounce_ms) {
  if (raw != last_raw_) {
    last_raw_ = raw;
    changed_at_ = now;
  }
  if (raw != stable_ && now - changed_at_ >= debounce_ms) stable_ = raw;
  return stable_;
}

bool GestureDetector::Track(uint64_t now, bool raw, Side& side) {
  const bool down = side.button.Update(now, raw, timing_.debounce_ms);
  if (down && !side.was_down) {
    side.down_at = now;
    side.active = now >= side.locked_until;
  }
  return down;
}

std::optional<Gesture> GestureDetector::Single(uint64_t now, bool down, Side& side, Gesture press,
                                               Gesture hold) {
  std::optional<Gesture> gesture;
  if (side.active && down && now - side.down_at >= timing_.hold_ms) {
    gesture = hold;
    side.active = false;
  } else if (side.active && !down && side.was_down) {
    gesture = press;
    side.active = false;
  }
  if (!down && side.was_down) side.locked_until = now + timing_.lockout_ms;
  side.was_down = down;
  return gesture;
}

std::optional<Gesture> GestureDetector::Update(uint64_t now, bool home_raw, bool guest_raw) {
  const bool home = Track(now, home_raw, home_);
  const bool guest = Track(now, guest_raw, guest_);
  std::optional<Gesture> gesture;
  if (home && guest) {
    if (!both_down_) {
      both_down_ = true;
      both_since_ = now;
    }
    // From here on neither button counts by itself, even if one lifts first.
    const bool fresh = home_.active || guest_.active;
    if (fresh && now - both_since_ >= timing_.both_ms) {
      gesture = Gesture::kBoth;
      home_.active = guest_.active = false;
    }
    home_.was_down = guest_.was_down = true;
    return gesture;
  }
  if (both_down_) {
    both_down_ = false;
    home_.active = guest_.active = false;
  }
  gesture = Single(now, home, home_, Gesture::kHomePress, Gesture::kHomeHold);
  const auto other = Single(now, guest, guest_, Gesture::kGuestPress, Gesture::kGuestHold);
  return gesture ? gesture : other;
}

const char* Apply(Gesture gesture, Score& score) {
  switch (gesture) {
    case Gesture::kHomePress:
      if (score.home >= kMaxScore) return nullptr;
      ++score.home;
      return "home_inc";
    case Gesture::kHomeHold:
      if (score.home <= 0) return nullptr;
      --score.home;
      return "home_dec";
    case Gesture::kGuestPress:
      if (score.guest >= kMaxScore) return nullptr;
      ++score.guest;
      return "guest_inc";
    case Gesture::kGuestHold:
      if (score.guest <= 0) return nullptr;
      --score.guest;
      return "guest_dec";
    case Gesture::kBoth:
      score = {};
      return "reset";
  }
  return nullptr;
}

std::string FormatEvent(const Event& event) {
  char utc[24] = "null";
  if (event.utc_ms) std::snprintf(utc, sizeof utc, "%" PRId64, *event.utc_ms);
  char line[192];
  std::snprintf(line, sizeof line,
                "{\"seq\":%" PRIu32 ",\"boot\":%" PRIu32 ",\"up_ms\":%" PRIu64
                ",\"utc_ms\":%s,\"type\":\"%s\",\"home\":%d,\"guest\":%d}\n",
                event.seq, event.boot, event.up_ms, utc, event.type, event.score.home,
                event.score.guest);
  return line;
}

Counters LastCounters(const std::string& tail) {
  Counters counters;
  size_t start = 0;
  for (size_t end = tail.find('\n'); end != std::string::npos; end = tail.find('\n', start)) {
    const std::string line = tail.substr(start, end - start);
    start = end + 1;
    if (line.empty() || line.front() != '{' || line.back() != '}') continue;
    const auto seq = Number(line, "\"seq\":");
    const auto boot = Number(line, "\"boot\":");
    if (seq && boot) counters = {*seq, *boot};
  }
  return counters;
}

bool Pulser::Add(Gesture gesture) {
  if (count_ == kCapacity) return false;
  queue_[(head_ + count_) % kCapacity] = gesture;
  ++count_;
  return true;
}

uint32_t Pulser::Length(Gesture gesture) const {
  switch (gesture) {
    case Gesture::kHomeHold:
    case Gesture::kGuestHold:
      return timing_.hold_ms;
    case Gesture::kBoth:
      return timing_.both_ms;
    default:
      return timing_.press_ms;
  }
}

Outputs Pulser::Update(uint64_t now) {
  if (count_ == 0) return {};
  if (!running_) {
    running_ = true;
    started_at_ = now;
  }
  const Gesture gesture = queue_[head_];
  const uint64_t elapsed = now - started_at_;
  if (elapsed < Length(gesture)) {
    const bool both = gesture == Gesture::kBoth;
    const bool home = gesture == Gesture::kHomePress || gesture == Gesture::kHomeHold;
    return {both || home, both || !home};
  }
  if (elapsed >= Length(gesture) + timing_.gap_ms) {
    head_ = (head_ + 1) % kCapacity;
    --count_;
    running_ = false;
  }
  return {};
}

}  // namespace score_core
