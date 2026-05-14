/**
 * Show a toast notification.
 * @param {string} message  - Text to display
 * @param {"success"|"error"|"info"} type - Visual style
 * @param {number} duration - Auto-dismiss in ms (default 4000)
 */
function showToast(message, type = "info", duration = 4000) {
    const container = getOrCreateToastContainer();

    const icons = {
        success: "✓",
        error:   "✕",
        info:    "ℹ",
    };

    const styles = {
        success: "bg-green-50 border-green-300 text-green-800",
        error:   "bg-red-50 border-red-300 text-red-800",
        info:    "bg-blue-50 border-blue-300 text-blue-800",
    };

    const toast = document.createElement("div");
    toast.className = `
        flex items-start gap-3 px-4 py-3 rounded-lg border shadow-md text-sm
        transition-all duration-300 opacity-0 translate-y-2
        ${styles[type] || styles.info}
    `.trim();

    toast.innerHTML = `
        <span class="font-bold mt-0.5">${icons[type] || icons.info}</span>
        <span class="flex-1">${message}</span>
        <button class="ml-2 opacity-50 hover:opacity-100 font-bold leading-none"
                onclick="this.parentElement.remove()">×</button>
    `;

    container.appendChild(toast);

    requestAnimationFrame(() => {
        toast.classList.remove("opacity-0", "translate-y-2");
    });

    setTimeout(() => {
        toast.classList.add("opacity-0", "translate-y-2");
        toast.addEventListener("transitionend", () => toast.remove(), { once: true });
    }, duration);
}

function getOrCreateToastContainer() {
    let container = document.getElementById("toast-container");
    if (!container) {
        container = document.createElement("div");
        container.id        = "toast-container";
        container.className = "fixed bottom-6 right-6 z-50 flex flex-col gap-2 w-80";
        document.body.appendChild(container);
    }
    return container;
}