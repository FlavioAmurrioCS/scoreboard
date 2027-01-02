// The Wi-Fi network and the page that a phone opens. Runs in its own task, so
// a slow download never delays the buttons.
#pragma once

#include <cstdint>
#include <optional>

#include "score_core.h"

namespace web {

struct State {
  score_core::Score score;
  uint32_t seq = 0;
  bool clock_set = false;
  bool log_ok = false;
};

// Starts the network. The logger works without it, so a failure isn't fatal.
bool Start(const char* log_path);

// Gives the page the newest state.
void Publish(const State& state);

// Returns the UTC time at the board's start, in milliseconds, once after a
// phone has sent its clock.
std::optional<int64_t> TakeClock();

// Prints the network's name and password over USB.
void PrintNetwork();

}  // namespace web
