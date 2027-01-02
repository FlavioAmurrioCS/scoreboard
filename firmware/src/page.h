#pragma once

namespace web {

constexpr char kPage[] = R"html(<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scoreboard</title>
<style>
  body { margin: 0; min-height: 100vh; display: flex; flex-direction: column;
    justify-content: center; gap: 2rem; padding: 1.5rem; box-sizing: border-box;
    background: #111; color: #eee; font: 1.1rem system-ui, sans-serif;
    text-align: center; }
  main { display: flex; justify-content: space-evenly; }
  h2 { margin: 0; font-size: 1.1rem; }
  output { font-size: 32vw; line-height: 1; font-weight: 700;
    font-variant-numeric: tabular-nums; }
  @media (orientation: landscape) { output { font-size: 45vh; } }
  #home { color: #ff5a4f; }
  #guest { color: #4cd964; }
  a { padding: 1rem; border-radius: .75rem; background: #eee; color: #111;
    font-weight: 600; text-decoration: none; }
  a:not([href]) { opacity: .4; }
  p { margin: 0; min-height: 1.5em; }
</style>
</head>
<body>
<main>
  <div><h2>HOME</h2><output id="home">-</output></div>
  <div><h2>GUEST</h2><output id="guest">-</output></div>
</main>
<a id="log" role="button" aria-disabled="true">Download log</a>
<p id="note" role="status">Connecting</p>
<script>
  const find = (id) => document.getElementById(id);
  const ask = (path, options) =>
    fetch(path, { cache: "no-store", signal: AbortSignal.timeout(4000), ...options })
      .then((reply) => { if (!reply.ok) throw new Error(reply.status); return reply; });
  let sent = false;
  async function update() {
    try {
      if (!sent) {
        await ask("/time", { method: "POST", body: String(Date.now()) });
        sent = true;
      }
      const state = await (await ask("/status")).json();
      // After a restart the logger needs the time again.
      if (!state.clock_set) sent = false;
      find("home").value = state.home;
      find("guest").value = state.guest;
      // The log needs the clock first, or its events have no time.
      if (state.clock_set) {
        find("log").href = "/log";
        find("log").removeAttribute("aria-disabled");
      }
      find("note").textContent = !state.log_ok ? "The last point was not saved"
        : state.clock_set ? "Connected, clock set" : "Setting the clock";
    } catch {
      sent = false;
      find("note").textContent = "Not connected. This score may be old.";
    }
    setTimeout(update, 1000);
  }
  update();
</script>
</body>
</html>
)html";

}  // namespace web
