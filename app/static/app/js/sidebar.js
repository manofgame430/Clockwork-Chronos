// Left sidebar: resizing, hiding, and remembering if the project list is open
const MIN_WIDTH = 180;
const MAX_WIDTH = 420;
const DEFAULT_WIDTH = 240;
const HIDE_BELOW = 110; // drag further left than this to hide the sidebar
const page = document.documentElement;

function setSidebarWidth(pixels) {
    const width = Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, pixels));
    page.style.setProperty("--sidebar-width", width + "px");
    localStorage.setItem("sidebarWidth", width);
}

function setSidebarHidden(hidden) {
    page.classList.toggle("sidebar-hidden", hidden);
    localStorage.setItem("sidebarHidden", hidden);
}

// Restore the saved sidebar right away so the page doesn't jump
const savedWidth = Number(localStorage.getItem("sidebarWidth"));
if (savedWidth) setSidebarWidth(savedWidth);
if (localStorage.getItem("sidebarHidden") === "true") setSidebarHidden(true);

document.addEventListener("DOMContentLoaded", () => {
    const sidebar = document.querySelector(".sidebar");
    if (!sidebar) return; // visitors don't have a sidebar

    const handle = sidebar.querySelector(".sidebar-resizer");
    const isHidden = () => page.classList.contains("sidebar-hidden");
    let startX = 0;
    let dragged = false;

    handle.addEventListener("pointerdown", (event) => {
        event.preventDefault();
        startX = event.clientX;
        dragged = false;
        handle.setPointerCapture(event.pointerId);
        document.body.classList.add("resizing");
    });
    handle.addEventListener("pointermove", (event) => {
        if (!handle.hasPointerCapture(event.pointerId)) return;
        if (!dragged && Math.abs(event.clientX - startX) < 4) return; // just a click
        dragged = true;
        const hide = event.clientX < HIDE_BELOW;
        setSidebarHidden(hide);
        if (!hide) setSidebarWidth(event.clientX);
    });
    handle.addEventListener("lostpointercapture", () => document.body.classList.remove("resizing"));

    // Clicking the tab brings a hidden sidebar back
    handle.addEventListener("click", () => {
        if (isHidden() && !dragged) setSidebarHidden(false);
    });
    handle.addEventListener("dblclick", () => setSidebarWidth(DEFAULT_WIDTH));

    // Keyboard: arrows resize or hide, Enter shows it again
    handle.addEventListener("keydown", (event) => {
        const step = { ArrowLeft: -20, ArrowRight: 20 }[event.key];
        if (isHidden()) {
            if (event.key === "Enter" || event.key === "ArrowRight") setSidebarHidden(false);
        } else if (step) {
            event.preventDefault();
            if (step < 0 && sidebar.offsetWidth <= MIN_WIDTH) setSidebarHidden(true);
            else setSidebarWidth(sidebar.offsetWidth + step);
        }
    });

    // Keep "Your projects" closed if it was closed on the last page
    const section = sidebar.querySelector(".side-section");
    if (section) {
        section.open = localStorage.getItem("projectsOpen") !== "false";
        section.addEventListener("toggle", () => localStorage.setItem("projectsOpen", section.open));
    }
});