document.addEventListener("DOMContentLoaded", function () {

    lucide.createIcons();

    const sidebar       = document.getElementById("sidebar");
    const sidebarToggle = document.getElementById("sidebar-toggle");
    const sidebarOpen   = document.getElementById("sidebar-open");
    const mainContent   = document.getElementById("main-content");


    function collapseSidebar() {
        sidebar.classList.add("-translate-x-full");
        sidebarOpen.classList.remove("hidden");
        mainContent.classList.replace("ml-64", "ml-0");
    }

    function expandSidebar() {
        sidebar.classList.remove("-translate-x-full");
        sidebarOpen.classList.add("hidden");
        mainContent.classList.replace("ml-0", "ml-64");
    }

    sidebarToggle.addEventListener("click", collapseSidebar);
    sidebarOpen.addEventListener("click", expandSidebar);

    const currentPath = window.location.pathname;

    document.querySelectorAll(".sidebar-link").forEach(link => {
        const linkPath = new URL(link.href, window.location.origin).pathname;

        if (linkPath === currentPath) {
            link.classList.add("bg-indigo-50", "text-indigo-600", "font-medium");
            link.querySelectorAll("i[data-lucide]").forEach(icon => {
                icon.classList.add("text-indigo-500");
                icon.classList.remove("text-gray-400");
            });
        }
    });

});