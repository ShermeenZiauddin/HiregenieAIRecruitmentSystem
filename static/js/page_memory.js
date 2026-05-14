/**
 * page_memory.js
 * Lightweight page-state persistence using localStorage.
 * Each page registers what state to save/restore.
 * Keys are namespaced by company_id (injected by Jinja into window.APP_CTX).
 */

const PageMemory = (() => {
    function _key(page, field) {
        const cid = (window.APP_CTX && window.APP_CTX.company_id) || "0";
        return `hg_${cid}_${page}_${field}`;
    }

    function save(page, field, value) {
        try {
            localStorage.setItem(_key(page, field), JSON.stringify(value));
        } catch (e) {}
    }

    function load(page, field, defaultVal = null) {
        try {
            const raw = localStorage.getItem(_key(page, field));
            return raw !== null ? JSON.parse(raw) : defaultVal;
        } catch (e) { return defaultVal; }
    }

    function clear(page) {
        const cid = (window.APP_CTX && window.APP_CTX.company_id) || "0";
        const prefix = `hg_${cid}_${page}_`;
        Object.keys(localStorage)
              .filter(k => k.startsWith(prefix))
              .forEach(k => localStorage.removeItem(k));
    }

    return { save, load, clear };
})();