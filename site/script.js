const navToggle = document.querySelector(".nav-toggle");
const navLinks = document.querySelector("#navLinks");
const navAnchors = [...document.querySelectorAll(".nav-links a")];
const main = document.querySelector("main");

if (main) {
  const visualOrder = ["#evidence", "#ai-workflow", "#process", "#audit"];
  visualOrder.forEach((selector) => {
    const section = main.querySelector(selector);
    if (section) main.appendChild(section);
  });
}

if (navToggle && navLinks) {
  navToggle.addEventListener("click", () => {
    const isOpen = navLinks.classList.toggle("open");
    navToggle.setAttribute("aria-expanded", String(isOpen));
  });

  navAnchors.forEach((link) => {
    link.addEventListener("click", () => {
      navLinks.classList.remove("open");
      navToggle.setAttribute("aria-expanded", "false");
    });
  });
}

const sections = [...document.querySelectorAll("main section[id]")];
const navObserver = new IntersectionObserver(
  (entries) => {
    const visible = entries
      .filter((entry) => entry.isIntersecting)
      .sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];

    if (!visible) return;
    navAnchors.forEach((link) => {
      link.classList.toggle(
        "active",
        link.getAttribute("href") === `#${visible.target.id}`,
      );
    });
  },
  { rootMargin: "-25% 0px -58%", threshold: [0.08, 0.25, 0.5] },
);

sections.forEach((section) => navObserver.observe(section));

const revealElements = document.querySelectorAll(".reveal");
const revealObserver = new IntersectionObserver(
  (entries, observer) => {
    entries.forEach((entry) => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add("visible");
      observer.unobserve(entry.target);
    });
  },
  { threshold: 0.08 },
);

revealElements.forEach((element) => revealObserver.observe(element));
