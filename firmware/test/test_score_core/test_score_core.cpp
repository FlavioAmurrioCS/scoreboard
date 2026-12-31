#include <unity.h>

#include <random>
#include <string>
#include <vector>

#include "score_core.h"

using namespace score_core;

namespace {

struct Span {
  bool home;
  bool guest;
  uint32_t ms;
};

// Plays button levels, one millisecond at a time, and returns the gestures.
std::vector<Gesture> Play(const std::vector<Span>& spans, Timing timing = {}) {
  GestureDetector detector(timing);
  std::vector<Gesture> gestures;
  uint64_t now = 1000;
  for (const Span& span : spans) {
    for (uint32_t i = 0; i < span.ms; ++i) {
      if (const auto gesture = detector.Update(now++, span.home, span.guest)) {
        gestures.push_back(*gesture);
      }
    }
  }
  return gestures;
}

void Expect(const std::vector<Gesture>& expected, const std::vector<Gesture>& actual) {
  TEST_ASSERT_EQUAL_size_t(expected.size(), actual.size());
  for (size_t i = 0; i < expected.size(); ++i) {
    TEST_ASSERT_EQUAL_INT(static_cast<int>(expected[i]), static_cast<int>(actual[i]));
  }
}

constexpr Span kIdle = {false, false, 1000};

}  // namespace

void setUp() {}
void tearDown() {}

void test_press_and_hold() {
  Expect({Gesture::kHomePress}, Play({{true, false, 120}, kIdle}));
  Expect({Gesture::kGuestPress}, Play({{false, true, 120}, kIdle}));
  Expect({Gesture::kHomeHold}, Play({{true, false, 3000}, kIdle}));
  Expect({Gesture::kGuestHold}, Play({{false, true, 3000}, kIdle}));
}

void test_double_click_counts_once() {
  Expect({Gesture::kHomePress}, Play({{true, false, 80},
                                      {false, false, 60},
                                      {true, false, 70},
                                      {false, false, 90},
                                      {true, false, 60},
                                      kIdle}));
}

void test_buttons_do_not_block_each_other() {
  Expect({Gesture::kHomePress, Gesture::kGuestPress},
         Play({{true, false, 100}, {false, false, 100}, {false, true, 100}, kIdle}));
}

void test_presses_after_the_lockout_count() {
  Expect({Gesture::kHomePress, Gesture::kHomePress},
         Play({{true, false, 100}, {false, false, 500}, {true, false, 100}, kIdle}));
}

void test_bounce_adds_nothing() {
  std::mt19937 random(7);
  std::uniform_int_distribution<uint32_t> length(1, 12);
  std::vector<Span> spans;
  for (int press = 0; press < 100; ++press) {
    for (int i = 0; i < 6; ++i) spans.push_back({i % 2 == 0, false, length(random)});
    spans.push_back({true, false, 120});
    for (int i = 0; i < 6; ++i) spans.push_back({i % 2 == 1, false, length(random)});
    spans.push_back({false, false, 700});
  }
  TEST_ASSERT_EQUAL_size_t(100, Play(spans).size());
}

void test_noise_is_not_a_press() { Expect({}, Play({{true, false, 15}, kIdle})); }

void test_both_buttons_reset_once() {
  Expect({Gesture::kBoth},
         Play({{true, false, 80}, {true, true, 2500}, {false, true, 1500}, kIdle}));
}

void test_brushing_both_buttons_does_nothing() {
  Expect({}, Play({{true, false, 60}, {true, true, 150}, {false, true, 60}, kIdle}));
}

void test_score_limits() {
  Score score;
  TEST_ASSERT_NULL(Apply(Gesture::kHomeHold, score));
  TEST_ASSERT_NULL(Apply(Gesture::kGuestHold, score));
  for (int i = 0; i < 99; ++i)
    TEST_ASSERT_EQUAL_STRING("home_inc", Apply(Gesture::kHomePress, score));
  TEST_ASSERT_NULL(Apply(Gesture::kHomePress, score));
  TEST_ASSERT_EQUAL_STRING("guest_inc", Apply(Gesture::kGuestPress, score));
  TEST_ASSERT_EQUAL_STRING("home_dec", Apply(Gesture::kHomeHold, score));
  TEST_ASSERT_EQUAL_INT(98, score.home);
  TEST_ASSERT_EQUAL_INT(1, score.guest);
  TEST_ASSERT_EQUAL_STRING("reset", Apply(Gesture::kBoth, score));
  TEST_ASSERT_EQUAL_INT(0, score.home + score.guest);
}

void test_log_line() {
  Event event{41, 7, 812345, 1798600000000, "home_inc", {12, 9}};
  TEST_ASSERT_EQUAL_STRING(
      "{\"seq\":41,\"boot\":7,\"up_ms\":812345,\"utc_ms\":1798600000000,"
      "\"type\":\"home_inc\",\"home\":12,\"guest\":9}\n",
      FormatEvent(event).c_str());
  event.utc_ms.reset();
  TEST_ASSERT_TRUE(FormatEvent(event).find("\"utc_ms\":null,") != std::string::npos);
}

void test_counters_survive_a_power_loss() {
  TEST_ASSERT_EQUAL_UINT32(0, LastCounters("").seq);
  const std::string full = FormatEvent({41, 7, 1, std::nullopt, "reset", {}});
  const std::string cut = FormatEvent({42, 7, 2, std::nullopt, "home_inc", {1, 0}}).substr(0, 20);
  // The tail can also start in the middle of a line.
  const Counters counters = LastCounters("\"home\":1}\n" + full + cut);
  TEST_ASSERT_EQUAL_UINT32(41, counters.seq);
  TEST_ASSERT_EQUAL_UINT32(7, counters.boot);
}

void test_pulses_are_clean_and_separate() {
  Pulser pulser;
  TEST_ASSERT_TRUE(pulser.Add(Gesture::kHomePress));
  TEST_ASSERT_TRUE(pulser.Add(Gesture::kHomePress));
  TEST_ASSERT_TRUE(pulser.Add(Gesture::kGuestHold));
  TEST_ASSERT_TRUE(pulser.Add(Gesture::kBoth));
  int home_edges = 0, home_ms = 0, guest_ms = 0, both_ms = 0;
  bool last = false;
  for (uint64_t now = 0; now < 5000; ++now) {
    const Outputs out = pulser.Update(now);
    home_edges += out.home && !last;
    last = out.home;
    both_ms += out.home && out.guest;
    home_ms += out.home && !out.guest;
    guest_ms += out.guest && !out.home;
  }
  TEST_ASSERT_EQUAL_INT(3, home_edges);
  TEST_ASSERT_EQUAL_INT(200, home_ms);
  TEST_ASSERT_EQUAL_INT(1500, guest_ms);
  TEST_ASSERT_EQUAL_INT(600, both_ms);
}

void test_pulser_reports_a_full_queue() {
  Pulser pulser;
  for (int i = 0; i < 16; ++i) TEST_ASSERT_TRUE(pulser.Add(Gesture::kHomePress));
  TEST_ASSERT_FALSE(pulser.Add(Gesture::kHomePress));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_press_and_hold);
  RUN_TEST(test_double_click_counts_once);
  RUN_TEST(test_buttons_do_not_block_each_other);
  RUN_TEST(test_presses_after_the_lockout_count);
  RUN_TEST(test_bounce_adds_nothing);
  RUN_TEST(test_noise_is_not_a_press);
  RUN_TEST(test_both_buttons_reset_once);
  RUN_TEST(test_brushing_both_buttons_does_nothing);
  RUN_TEST(test_score_limits);
  RUN_TEST(test_log_line);
  RUN_TEST(test_counters_survive_a_power_loss);
  RUN_TEST(test_pulses_are_clean_and_separate);
  RUN_TEST(test_pulser_reports_a_full_queue);
  return UNITY_END();
}
