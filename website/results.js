const chart = document.querySelector(".results-preview");
const memory = document.querySelector(".memory");
const limits = [...memory.querySelectorAll("button")];
const fullResults = document.querySelector(".view-results");
const views = document.querySelector(".views");

function showView(selected) {
  for (const button of views.querySelectorAll("button")) {
    const active = button === selected;
    button.setAttribute("aria-pressed", String(active));
    document.getElementById(button.getAttribute("aria-controls")).hidden = !active;
  }
}

function showResults(selected) {
  const limit = Number(selected.value);
  for (const button of limits) {
    button.setAttribute("aria-pressed", String(button === selected));
  }
  for (const row of document.querySelectorAll("tr[data-tier]")) {
    row.hidden = Number(row.dataset.tier) > limit;
  }
  if (fullResults) fullResults.href = `results.html?ram=${limit}`;

  const points = chart.querySelector(".points");
  const frontier = [];
  points.replaceChildren();
  // A shorter wait is better. For equal waits, only the highest score qualifies.
  const rows = [...chart.querySelectorAll("tbody tr:not([hidden])")];
  for (const row of rows) {
    const time = Number(row.dataset.time);
    const score = Number(row.dataset.score);
    const name = row.cells[0].textContent;
    const best = !rows.some((other) => {
      const seconds = Number(other.dataset.time);
      const value = Number(other.dataset.score);
      return seconds <= time && value >= score && (seconds < time || value > score);
    });
    if (best) frontier.push({ name, time, score });
    row.classList.toggle("best", best);
    const point = document.createElement("span");
    point.classList.toggle("best", best);
    point.textContent = name;
    point.style.left = `${(time / 60) * 100}%`;
    point.style.bottom = `${score * 100}%`;
    point.title = `Model ${name} · ${row.dataset.tier} GB · ${time.toFixed(1)} s · ${score.toFixed(2)}`;
    points.append(point);
  }
  // Rows are rendered in increasing order of median time to answer.
  chart.querySelector("polyline").setAttribute("points",
    frontier.map(({ time, score }) => `${time},${(1 - score) * 100}`).join(" "));
  chart.querySelector("#frontier").textContent =
    `Pareto frontier · ${frontier.map((system) => system.name).join(", ")}`;
}

if (views) {
  views.hidden = false;
  for (const button of views.querySelectorAll("button")) {
    button.addEventListener("click", () => showView(button));
  }
  showView(views.querySelector('[aria-pressed="true"]'));
}
memory.hidden = false;
chart.hidden = false;
limits.forEach((button) => button.addEventListener("click", () => showResults(button)));
const initialRam = new URLSearchParams(location.search).get("ram");
showResults(limits.find((button) => button.value === initialRam) || memory.querySelector('[aria-pressed="true"]'));
