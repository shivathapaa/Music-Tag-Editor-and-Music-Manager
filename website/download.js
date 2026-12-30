// Points the main button at the visitor's own system. Without this script it leads to the list of
// every download, which is also where it leads when there is a choice to make (macOS, Linux).
const system = navigator.userAgentData?.platform ?? navigator.platform ?? "";
// An iPad calls itself a Mac, but a Mac has no touchscreen.
const phoneOrTablet =
  /android|iphone|ipad/i.test(navigator.userAgent) ||
  (/mac/i.test(system) && navigator.maxTouchPoints > 1);
const systems = [["Windows", /win/i], ["macOS", /mac/i], ["Linux", /linux/i]];
const name = phoneOrTablet ? undefined : systems.find(([, pattern]) => pattern.test(system))?.[0];

if (name) {
  const row = document.querySelector(`[data-system="${name.toLowerCase()}"]`);
  const button = document.querySelector("[data-download]");
  row.dataset.yours = "";
  button.textContent = `Download for ${name}`;
  if (name === "Windows") button.href = row.querySelector(".button").href;
}
