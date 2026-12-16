const searchForm = document.getElementById("search-form");

if (searchForm) {
  const cityInput = document.getElementById("city-input");
  const formError = document.getElementById("form-error");
  const searchButton = document.getElementById("search-btn");

  searchForm.addEventListener("submit", function (event) {
    if (cityInput.value.trim() === "") {
      event.preventDefault();
      formError.textContent = "Please enter a city name.";
      formError.hidden = false;
      cityInput.focus();
      return;
    }

    formError.hidden = true;
    searchButton.disabled = true;
    searchButton.textContent = "Searching...";
  });

  cityInput.addEventListener("input", function () {
    formError.hidden = true;
  });

  window.addEventListener("pageshow", function () {
    searchButton.disabled = false;
    searchButton.textContent = "Search";
  });
}

document.querySelectorAll("form[data-confirm]").forEach(function (form) {
  form.addEventListener("submit", function (event) {
    if (!confirm(form.dataset.confirm)) {
      event.preventDefault();
    }
  });
});

const fx = document.querySelector(".fx");
const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function random(min, max) {
  return Math.random() * (max - min) + min;
}

function makeRain(count) {
  for (let i = 0; i < count; i++) {
    const drop = document.createElement("span");
    drop.className = "drop";
    drop.style.left = random(0, 120) + "%";
    drop.style.height = random(40, 90) + "px";
    drop.style.opacity = random(0.25, 0.6);
    drop.style.animationDuration = random(0.7, 1.4) + "s";
    drop.style.animationDelay = "-" + random(0, 2) + "s";
    fx.appendChild(drop);
  }
}

function makeSnow(count) {
  for (let i = 0; i < count; i++) {
    const flake = document.createElement("span");
    const size = random(3, 7);
    flake.className = "flake";
    flake.style.left = random(0, 100) + "%";
    flake.style.width = size + "px";
    flake.style.height = size + "px";
    flake.style.opacity = random(0.5, 0.9);
    flake.style.animationDuration = random(6, 12) + "s";
    flake.style.animationDelay = "-" + random(0, 10) + "s";
    fx.appendChild(flake);
  }
}

if (fx && !reduceMotion) {
  const body = document.body;

  if (body.classList.contains("theme-rain") || body.classList.contains("theme-thunder")) {
    makeRain(70);
  } else if (body.classList.contains("theme-snow")) {
    makeSnow(45);
  }
}
document.querySelectorAll("time.local-time").forEach(function (el) {
  const when = new Date(el.getAttribute("datetime"));

  if (!isNaN(when)) {
    el.textContent = when.toLocaleString("en-GB", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true
    });
  }
});