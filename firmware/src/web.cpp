#include "web.h"

#include <Arduino.h>
#include <LittleFS.h>
#include <Preferences.h>
#include <WiFi.h>
#include <esp_http_server.h>
#include <esp_random.h>
#include <esp_timer.h>

#include <cstdio>
#include <cstdlib>
#include <mutex>

#include "page.h"

namespace web {
namespace {

constexpr char kName[] = "Scoreboard";
constexpr size_t kPasswordLength = 10;
constexpr int64_t kEarliestUtcMs = 1767225600000;  // 2026-01-01, to catch a wrong clock
constexpr int64_t kLatestUtcMs = 4102444800000;    // 2100-01-01

std::mutex mutex;  // guards state and clock
State state;
std::optional<int64_t> clock_start;
const char* log_path = "";
String password;

// Each board makes its own password, so that none is in the public code.
void LoadPassword() {
  Preferences store;
  store.begin("wifi");
  password = store.getString("password");
  if (password.length() != kPasswordLength) {
    // 32 characters that are hard to mix up.
    constexpr char kLetters[] = "abcdefghijkmnpqrstuvwxyz23456789";
    static_assert(sizeof kLetters == 33);
    password = "";
    for (size_t i = 0; i < kPasswordLength; ++i) password += kLetters[esp_random() % 32];
    store.putString("password", password);
  }
  store.end();
}

esp_err_t SendPage(httpd_req_t* request) {
  httpd_resp_set_type(request, "text/html");
  return httpd_resp_send(request, kPage, HTTPD_RESP_USE_STRLEN);
}

esp_err_t SendStatus(httpd_req_t* request) {
  State now;
  {
    const std::lock_guard<std::mutex> lock(mutex);
    now = state;
  }
  char body[128];
  std::snprintf(body, sizeof body,
                "{\"home\":%d,\"guest\":%d,\"seq\":%lu,\"clock_set\":%s,\"log_ok\":%s}",
                now.score.home, now.score.guest, static_cast<unsigned long>(now.seq),
                now.clock_set ? "true" : "false", now.log_ok ? "true" : "false");
  httpd_resp_set_type(request, "application/json");
  httpd_resp_set_hdr(request, "Cache-Control", "no-store");
  return httpd_resp_send(request, body, HTTPD_RESP_USE_STRLEN);
}

esp_err_t SendLog(httpd_req_t* request) {
  File file = LittleFS.open(log_path, "r");
  if (!file) return httpd_resp_send_err(request, HTTPD_404_NOT_FOUND, "No log yet");
  uint32_t seq = 0;
  {
    const std::lock_guard<std::mutex> lock(mutex);
    seq = state.seq;
  }
  char disposition[64];
  std::snprintf(disposition, sizeof disposition, "attachment; filename=\"score-%lu.jsonl\"",
                static_cast<unsigned long>(seq));
  httpd_resp_set_type(request, "application/octet-stream");
  httpd_resp_set_hdr(request, "Content-Disposition", disposition);
  httpd_resp_set_hdr(request, "Cache-Control", "no-store");
  char buffer[1024];
  // Stop at the size from the start, in case points are added meanwhile.
  size_t left = file.size();
  while (left > 0) {
    const size_t size =
        file.read(reinterpret_cast<uint8_t*>(buffer), left < sizeof buffer ? left : sizeof buffer);
    // An error closes the connection, so the phone doesn't keep half a log.
    if (size == 0 || size > left) return ESP_FAIL;
    if (httpd_resp_send_chunk(request, buffer, size) != ESP_OK) return ESP_FAIL;
    left -= size;
  }
  return httpd_resp_send_chunk(request, nullptr, 0);
}

esp_err_t SetTime(httpd_req_t* request) {
  char body[24] = {};
  const int size = httpd_req_recv(request, body, sizeof body - 1);
  const int64_t up_ms = esp_timer_get_time() / 1000;
  char* end = body;
  const int64_t utc_ms = size > 0 ? std::strtoll(body, &end, 10) : 0;
  if (*end != '\0' || utc_ms < kEarliestUtcMs || utc_ms > kLatestUtcMs) {
    return httpd_resp_send_err(request, HTTPD_400_BAD_REQUEST, "Not a valid time");
  }
  {
    const std::lock_guard<std::mutex> lock(mutex);
    clock_start = utc_ms - up_ms;
  }
  return httpd_resp_sendstr(request, "OK");
}

bool Serve() {
  httpd_config_t config = HTTPD_DEFAULT_CONFIG();
  config.task_priority = tskIDLE_PRIORITY + 1;  // below the buttons, see setup()
  config.stack_size = 8192;
  config.lru_purge_enable = true;  // phones leave connections open
  httpd_handle_t server = nullptr;
  if (httpd_start(&server, &config) != ESP_OK) return false;
  const httpd_uri_t routes[] = {
      {"/", HTTP_GET, SendPage, nullptr},
      {"/status", HTTP_GET, SendStatus, nullptr},
      {"/log", HTTP_GET, SendLog, nullptr},
      {"/time", HTTP_POST, SetTime, nullptr},
  };
  for (const auto& route : routes) {
    if (httpd_register_uri_handler(server, &route) != ESP_OK) return false;
  }
  return true;
}

}  // namespace

bool Start(const char* path) {
  log_path = path;
  // The radio makes esp_random truly random, so it has to start first.
  if (!WiFi.mode(WIFI_AP)) return false;
  LoadPassword();
  return WiFi.softAP(kName, password) && Serve();
}

void Publish(const State& next) {
  const std::lock_guard<std::mutex> lock(mutex);
  state = next;
}

std::optional<int64_t> TakeClock() {
  const std::lock_guard<std::mutex> lock(mutex);
  const auto taken = clock_start;
  clock_start.reset();
  return taken;
}

void PrintNetwork() {
  Serial.printf("{\"ssid\":\"%s\",\"password\":\"%s\",\"url\":\"http://%s\"}\n", kName,
                password.c_str(), WiFi.softAPIP().toString().c_str());
}

}  // namespace web
