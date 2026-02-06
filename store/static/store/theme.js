document.addEventListener("DOMContentLoaded", () => {
    const toggle = document.getElementById("themeToggle");
    const body = document.body;

    // 1️⃣ Load saved theme
    const savedTheme = localStorage.getItem("theme");

    if (savedTheme === "dark") {
        body.classList.add("dark");
        if (toggle) toggle.innerText = "☀️";
    } else {
        body.classList.remove("dark");
        if (toggle) toggle.innerText = "🌙";
    }

    // 2️⃣ Toggle theme on click
    if (toggle) {
        toggle.addEventListener("click", () => {
            body.classList.toggle("dark");

            const isDark = body.classList.contains("dark");
            localStorage.setItem("theme", isDark ? "dark" : "light");

            toggle.innerText = isDark ? "☀️" : "🌙";
        });
    }
});
