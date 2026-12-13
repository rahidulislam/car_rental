/* Customer site behaviour. The site works without it: links and forms are
 * plain HTML. This file adds the theme toggle, scroll reveals and htmx's
 * page swaps (hx-boost on <body>) with a view transition. */
(function () {
  "use strict";

  var root = document.documentElement;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  function currentTheme() {
    var picked = root.getAttribute("data-theme");
    if (picked) return picked;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function syncToggles() {
    var dark = currentTheme() === "dark";
    document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
      button.setAttribute("aria-pressed", dark ? "true" : "false");
    });
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-theme-toggle]");
    if (!button) return;
    var next = currentTheme() === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try {
      localStorage.setItem("theme", next);
    } catch (e) {
      /* private mode: the choice lasts for this page only */
    }
    syncToggles();
  });

  var observer =
    "IntersectionObserver" in window
      ? new IntersectionObserver(
          function (entries) {
            entries.forEach(function (entry) {
              if (entry.isIntersecting) {
                entry.target.classList.add("is-visible");
                observer.unobserve(entry.target);
              }
            });
          },
          { rootMargin: "0px 0px -8% 0px" }
        )
      : null;

  function reveal(scope) {
    scope.querySelectorAll("[data-reveal]").forEach(function (element) {
      if (!observer || reduceMotion.matches) {
        element.classList.add("is-visible");
      } else {
        observer.observe(element);
      }
    });
  }

  function onLoad(scope) {
    reveal(scope);
    syncToggles();
  }

  if (window.htmx) {
    htmx.config.globalViewTransitions = !reduceMotion.matches;
    htmx.config.scrollBehavior = "instant";
    htmx.onLoad(onLoad);
  } else {
    document.addEventListener("DOMContentLoaded", function () {
      onLoad(document);
    });
  }
})();
