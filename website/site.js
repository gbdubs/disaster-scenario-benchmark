const buttons = document.querySelectorAll(".choices button");
function chooseExample(button) {
  for (const item of buttons) {
    const active = item === button;
    item.setAttribute("aria-pressed", String(active));
    document.getElementById(item.getAttribute("aria-controls")).hidden =
      !active;
  }
}
buttons.forEach((button) =>
  button.addEventListener("click", () => chooseExample(button)),
);
chooseExample(document.querySelector('.choices [aria-pressed="true"]'));

const toggle = document.querySelector(".toggle-topics");
const topics = document.querySelector("#topic-counts");
const extraRows = [...topics.tBodies[0].rows].slice(10);
function showAllTopics(expanded) {
  toggle.setAttribute("aria-expanded", String(expanded));
  for (const row of extraRows) row.hidden = !expanded;
  topics.tFoot.hidden = !expanded;
}
toggle.hidden = false;
showAllTopics(false);
toggle.addEventListener("click", () => {
  const expand = toggle.getAttribute("aria-expanded") === "false";
  showAllTopics(expand);
  if (expand) {
    extraRows[0].scrollIntoView({ block: "center" });
    extraRows[0].querySelector("button").focus({ preventScroll: true });
  } else {
    toggle.scrollIntoView({ block: "nearest" });
  }
});

function revealScoring() {
  if (location.hash === "#scoring") document.querySelector("#scoring").open = true;
}
window.addEventListener("hashchange", revealScoring);
revealScoring();

const links = [...document.querySelectorAll('nav a[href^="#"]')];
const sections = links.map((link) => document.querySelector(link.hash));
function markLocation() {
  const top = document.querySelector("header").offsetHeight + 30;
  const inResults = document.querySelector("#results").getBoundingClientRect().top < Math.max(top, window.innerHeight / 2);
  const active = inResults ? null : sections
    .filter((section) => section.getBoundingClientRect().top <= top)
    .pop();
  links.forEach((link, i) => {
    if (sections[i] === active) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  });
}
window.addEventListener("scroll", markLocation, { passive: true });
window.addEventListener("resize", markLocation);
document.documentElement.classList.add("js");

const dialog = document.querySelector("#scenario");
const preview = dialog.querySelector(".preview");
topics.addEventListener("click", (event) => {
  const cell = event.target.closest("button[data-scenario]");
  if (!cell) return;
  const template = document.getElementById(cell.dataset.scenario);
  preview.replaceChildren(template.content.cloneNode(true));
  preview.querySelector("h2").id = "scenario-title";
  dialog.showModal();
  dialog.scrollTop = 0;
});
dialog.addEventListener("click", (event) => {
  if (event.target !== dialog) return;
  const rect = dialog.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right ||
      event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
});
markLocation();
