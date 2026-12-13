/* Customer site behaviour. The site works without it: links and forms are
 * plain HTML. This file adds the theme toggle, scroll reveals, the home
 * slideshow, car type filters, count-up numbers and htmx's page swaps
 * (hx-boost on <body>) with a view transition. */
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

  /* Home slideshow: [data-slider] holds [data-slide] panels. Autoplays
   * unless the visitor asks for reduced motion; stops while hovered or
   * focused, and for good when they press pause. */
  function initSlider(slider) {
    if (slider.dataset.ready) return;
    slider.dataset.ready = "1";
    var slides = Array.prototype.slice.call(slider.querySelectorAll("[data-slide]"));
    if (slides.length < 2) return;
    var dots = slider.querySelectorAll("[data-goto]");
    var pause = slider.querySelector("[data-pause]");
    var interval = parseInt(slider.dataset.interval, 10) || 6500;
    slider.style.setProperty("--hero-interval", interval + "ms");
    var current = 0;
    var timer = null;
    var hovered = false;
    var focused = false;
    var stopped = reduceMotion.matches; /* pause button or reduced motion */

    function show(index) {
      index = (index + slides.length) % slides.length;
      slides.forEach(function (slide, i) {
        var active = i === index;
        slide.toggleAttribute("data-active", active);
        slide.toggleAttribute("inert", !active);
        if (active) slide.removeAttribute("aria-hidden");
        else slide.setAttribute("aria-hidden", "true");
      });
      dots.forEach(function (dot, i) {
        if (i === index) dot.setAttribute("aria-current", "true");
        else dot.removeAttribute("aria-current");
      });
      current = index;
      schedule();
    }

    function schedule() {
      clearTimeout(timer);
      var held = hovered || focused;
      slider.toggleAttribute("data-paused", stopped || held);
      if (stopped || held) return;
      timer = setTimeout(function () {
        if (!slider.isConnected) return;
        if (document.hidden) return schedule();
        show(current + 1);
      }, interval);
    }

    function setStopped(value) {
      stopped = value;
      if (pause) {
        pause.setAttribute("aria-pressed", value ? "true" : "false");
        pause.setAttribute("aria-label", value ? pause.dataset.labelPlay : pause.dataset.labelPause);
      }
      schedule();
    }

    slider.addEventListener("click", function (event) {
      var target = event.target.closest("[data-goto],[data-prev],[data-next],[data-pause]");
      if (!target) return;
      if (target.hasAttribute("data-pause")) return setStopped(!stopped);
      if (target.hasAttribute("data-prev")) return show(current - 1);
      if (target.hasAttribute("data-next")) return show(current + 1);
      show(parseInt(target.getAttribute("data-goto"), 10));
    });
    slider.addEventListener("keydown", function (event) {
      if (event.key === "ArrowLeft") show(current - 1);
      else if (event.key === "ArrowRight") show(current + 1);
    });
    slider.addEventListener("mouseenter", function () { hovered = true; schedule(); });
    slider.addEventListener("mouseleave", function () { hovered = false; schedule(); });
    slider.addEventListener("focusin", function () { focused = true; schedule(); });
    slider.addEventListener("focusout", function (event) {
      if (!slider.contains(event.relatedTarget)) { focused = false; schedule(); }
    });

    var startX = null;
    slider.addEventListener("pointerdown", function (event) {
      if (event.pointerType !== "mouse") startX = event.clientX;
    });
    slider.addEventListener("pointerup", function (event) {
      if (startX === null) return;
      var dx = event.clientX - startX;
      startX = null;
      if (Math.abs(dx) > 50) show(current + (dx < 0 ? 1 : -1));
    });

    if (pause) setStopped(stopped);
    else schedule();
  }

  /* "Find a car" buttons: glide to the trip search and put the cursor in it. */
  document.addEventListener("click", function (event) {
    var link = event.target.closest("[data-open-search]");
    if (!link) return;
    var target = document.querySelector(link.getAttribute("href"));
    if (!target) return;
    event.preventDefault();
    target.scrollIntoView({ behavior: reduceMotion.matches ? "auto" : "smooth", block: "start" });
    var card = target.querySelector(".search-card") || target;
    card.classList.remove("is-calling");
    void card.offsetWidth;
    card.classList.add("is-calling");
    var field = target.querySelector("select, input:not([type=radio]):not([type=hidden])");
    if (field) setTimeout(function () { field.focus({ preventScroll: true }); }, reduceMotion.matches ? 0 : 450);
  });

  /* Car type chips above the fleet list. */
  document.addEventListener("click", function (event) {
    var chip = event.target.closest("[data-filter]");
    if (!chip) return;
    var bar = chip.closest("[data-filter-bar]");
    var list = bar && bar.parentElement.querySelector("[data-filter-list]");
    if (!list) return;
    var kind = chip.getAttribute("data-filter");
    bar.querySelectorAll("[data-filter]").forEach(function (other) {
      other.setAttribute("aria-pressed", other === chip ? "true" : "false");
    });
    Array.prototype.forEach.call(list.children, function (item) {
      item.hidden = !!kind && item.getAttribute("data-kind") !== kind;
    });
  });

  /* Numbers that count up when they scroll into view. */
  function countUp(element) {
    var end = parseInt(element.getAttribute("data-count-to"), 10);
    if (!(end > 0)) return;
    var format = new Intl.NumberFormat(root.lang || undefined);
    if (reduceMotion.matches) {
      element.textContent = format.format(end);
      return;
    }
    var start = null;
    function step(time) {
      if (start === null) start = time;
      var t = Math.min((time - start) / 900, 1);
      element.textContent = format.format(Math.round(end * (1 - Math.pow(1 - t, 3))));
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  var counter =
    "IntersectionObserver" in window
      ? new IntersectionObserver(function (entries) {
          entries.forEach(function (entry) {
            if (entry.isIntersecting) {
              countUp(entry.target);
              counter.unobserve(entry.target);
            }
          });
        })
      : null;

  function onLoad(scope) {
    reveal(scope);
    syncToggles();
    scope.querySelectorAll("[data-slider]").forEach(initSlider);
    scope.querySelectorAll("[data-count-to]").forEach(function (element) {
      if (counter) counter.observe(element);
      else countUp(element);
    });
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
