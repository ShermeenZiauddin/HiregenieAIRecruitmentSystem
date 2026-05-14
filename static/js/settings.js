document.addEventListener("DOMContentLoaded", () => {

    lucide.createIcons();


    async function apiFetch(url, options = {}) {
        const res  = await fetch(url, options);
        const data = await res.json().catch(() => ({}));
        if (!res.ok || data.error) throw new Error(data.error || `Request failed (${res.status})`);
        return data;
    }


    function validatePassword(pw) {
        if (pw.length < 8)                                   return "Password must be at least 8 characters.";
        if (!/[0-9]/.test(pw))                               return "Password must contain at least one number.";
        if (!/[!@#$%^&*(),.?":{}|<>_\-\+=/\\]/.test(pw))   return "Password must contain at least one special character.";
        return null;
    }


    const newPwInput = document.getElementById("newPw");

    function checkRule(ruleId, passed) {
        const li = document.getElementById(ruleId);
        if (!li) return;
        const icon = li.querySelector("i");
        if (passed) {
            li.classList.replace("text-gray-400", "text-green-600");
            icon.setAttribute("data-lucide", "check-circle");
        } else {
            li.classList.replace("text-green-600", "text-gray-400");
            icon.setAttribute("data-lucide", "circle");
        }
        lucide.createIcons();
    }

    newPwInput?.addEventListener("input", () => {
        const v = newPwInput.value;
        checkRule("rule-len",     v.length >= 8);
        checkRule("rule-num",     /[0-9]/.test(v));
        checkRule("rule-special", /[!@#$%^&*(),.?":{}|<>_\-\+=/\\]/.test(v));
    });


    const pwForm    = document.getElementById("changePasswordForm");
    const submitBtn = document.getElementById("changePasswordBtn");

    pwForm?.addEventListener("submit", async (e) => {
        e.preventDefault();

        const current = document.getElementById("currentPw").value;
        const newPw   = newPwInput.value;
        const confirm = document.getElementById("confirmPw").value;

        const pwError = validatePassword(newPw);
        if (pwError)          { showToast(pwError, "error"); return; }
        if (newPw !== confirm) { showToast("New passwords do not match.", "error"); return; }

        submitBtn.disabled    = true;
        submitBtn.textContent = "Saving...";

        try {
            await apiFetch("/api/change-password", {
                method:  "POST",
                headers: { "Content-Type": "application/json" },
                body:    JSON.stringify({
                    current_password: current,
                    new_password:     newPw,
                    confirm_password: confirm,
                }),
            });
            showToast("Password updated successfully!", "success");
            pwForm.reset();
            ["rule-len", "rule-num", "rule-special"].forEach(id => checkRule(id, false));
        } catch (err) {
            showToast(err.message || "Something went wrong.", "error");
        } finally {
            submitBtn.disabled    = false;
            submitBtn.textContent = "Update Password";
        }
    });

    const memberRows   = document.getElementById("memberRows");
    const noMembersMsg = document.getElementById("noMembersMsg");
    const loadingEl    = document.getElementById("membersLoading");
    const removeModal  = document.getElementById("removeModal");
    const removeName   = document.getElementById("removeMemberName");
    const cancelRemove = document.getElementById("cancelRemoveBtn");
    const confirmRemove = document.getElementById("confirmRemoveBtn");

    if (!memberRows) return; //if not admin stops here

    let pendingRemoveId   = null;
    let pendingRemoveName = null;


    function createMemberRow(member) {
        const initials = member.name
            .split(" ").map(w => w[0]).join("").toUpperCase().slice(0, 2);

        const isAdmin  = member.role === "admin";
        const roleLabel = isAdmin
            ? `<span class="text-xs bg-indigo-100 text-indigo-700 font-semibold px-2.5 py-0.5 rounded-full">Admin</span>`
            : `<span class="text-xs bg-gray-100 text-gray-600 font-medium px-2.5 py-0.5 rounded-full">Member</span>`;

        const row = document.createElement("div");
        row.id        = `member-${member.id}`;
        row.className = "flex items-center justify-between px-4 py-3 " +
                        "bg-gray-50 border border-gray-100 rounded-lg";
        row.innerHTML = `
            <div class="flex items-center gap-3">
                <div class="w-8 h-8 rounded-full bg-gradient-to-br from-gray-400 to-gray-500
                            flex items-center justify-center text-white text-xs font-bold shrink-0">
                    ${initials}
                </div>
                <div>
                    <p class="text-sm font-medium text-gray-800">${member.name}</p>
                    <p class="text-xs text-gray-400">${member.email}</p>
                </div>
            </div>
            <div class="flex items-center gap-2">
                ${roleLabel}

                <!-- Role toggle button -->
                <button class="toggle-role-btn text-xs border border-gray-200 text-gray-500
                               hover:border-indigo-400 hover:text-indigo-600 px-2.5 py-1
                               rounded-lg transition"
                        data-id="${member.id}"
                        data-current-role="${member.role}"
                        title="Toggle role">
                    ${isAdmin ? "Make Member" : "Make Admin"}
                </button>

                <!-- Remove button -->
                <button class="remove-btn text-gray-300 hover:text-red-500 transition ml-1"
                        data-id="${member.id}" data-name="${member.name}"
                        aria-label="Remove ${member.name}">
                    <i data-lucide="x" class="w-4 h-4"></i>
                </button>
            </div>`;

        row.querySelector(".toggle-role-btn").addEventListener("click", async (e) => {
            const btn        = e.currentTarget;
            const currentRole = btn.dataset.currentRole;
            const newRole    = currentRole === "admin" ? "member" : "admin";
            const id         = parseInt(btn.dataset.id);

            btn.disabled    = true;
            btn.textContent = "Updating...";

            try {
                await apiFetch(`/api/update-member-role/${id}`, {
                    method:  "PATCH",
                    headers: { "Content-Type": "application/json" },
                    body:    JSON.stringify({ role: newRole }),
                });

                showToast(`${member.name} is now a ${newRole}.`, "success");

                const updatedMember = { ...member, role: newRole };
                const newRow = createMemberRow(updatedMember);
                row.replaceWith(newRow);
                lucide.createIcons();

            } catch (err) {
                showToast(err.message || "Failed to update role.", "error");
                btn.disabled    = false;
                btn.textContent = isAdmin ? "Make Member" : "Make Admin";
            }
        });

        row.querySelector(".remove-btn").addEventListener("click", () => {
            pendingRemoveId   = member.id;
            pendingRemoveName = member.name;
            removeName.textContent = member.name;
            removeModal.classList.remove("hidden");
            lucide.createIcons();
        });

        return row;
    }


    async function loadMembers() {
        try {
            const data = await apiFetch("/api/team-members");
            loadingEl?.remove();

            if (data.members.length === 0) {
                noMembersMsg.classList.remove("hidden");
            } else {
                noMembersMsg.classList.add("hidden");
                data.members.forEach(m => memberRows.appendChild(createMemberRow(m)));
                lucide.createIcons();
            }
        } catch (err) {
            loadingEl?.remove();
            showToast("Could not load team members.", "error");
        }
    }

    loadMembers();


    function closeRemoveModal() {
        removeModal.classList.add("hidden");
        pendingRemoveId = pendingRemoveName = null;
    }

    cancelRemove?.addEventListener("click", closeRemoveModal);
    removeModal?.addEventListener("click", e => { if (e.target === removeModal) closeRemoveModal(); });

    confirmRemove?.addEventListener("click", async () => {
        if (!pendingRemoveId) return;

        confirmRemove.disabled    = true;
        confirmRemove.textContent = "Removing...";

        try {
            await apiFetch(`/api/remove-member/${pendingRemoveId}`, { method: "DELETE" });

            document.getElementById(`member-${pendingRemoveId}`)?.remove();

            if (memberRows.querySelectorAll("[id^='member-']").length === 0) {
                noMembersMsg.classList.remove("hidden");
            }

            showToast(`${pendingRemoveName} has been removed.`, "success");
            closeRemoveModal();

        } catch (err) {
            showToast(err.message || "Failed to remove member.", "error");
            closeRemoveModal();
        } finally {
            confirmRemove.disabled   = false;
            confirmRemove.innerHTML  = `<i data-lucide="user-minus" class="w-4 h-4"></i> Yes, Remove`;
            lucide.createIcons();
        }
    });


    const inviteBtn      = document.getElementById("inviteBtn");
    const inviteBtnLabel = document.getElementById("inviteBtnLabel");
    const inviteEmail    = document.getElementById("inviteEmail");
    const inviteName     = document.getElementById("inviteName");
    const inviteRole     = document.getElementById("inviteRole");

    async function sendInvite() {
        const email = inviteEmail.value.trim().toLowerCase();
        const name  = inviteName.value.trim();
        const role  = inviteRole.value;

        if (!name || !email) {
            showToast("Please enter both a name and email address.", "error");
            return;
        }
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
            showToast("Please enter a valid email address.", "error");
            return;
        }

        inviteBtn.disabled         = true;
        inviteBtnLabel.textContent = "Sending...";

        try {
            const data = await apiFetch("/api/invite-member", {
                method:  "POST",
                headers: { "Content-Type": "application/json" },
                body:    JSON.stringify({ name, email, role }),
            });

            noMembersMsg.classList.add("hidden");
            memberRows.appendChild(createMemberRow(data.member));
            lucide.createIcons();

            inviteEmail.value = "";
            inviteName.value  = "";
            inviteRole.value  = "member";

            showToast(
                `Invite sent to ${email} as ${role}. They'll receive login credentials by email.`,
                "success"
            );

        } catch (err) {
            showToast(err.message || "Failed to send invite.", "error");
        } finally {
            inviteBtn.disabled         = false;
            inviteBtnLabel.textContent = "Send Invite";
        }
    }

    inviteBtn?.addEventListener("click", sendInvite);
    [inviteEmail, inviteName].forEach(input => {
        input?.addEventListener("keydown", e => {
            if (e.key === "Enter") { e.preventDefault(); sendInvite(); }
        });
    });

});
// ── Knowledge Base Upload ──────────────────────────────────────────────────
const kbFiles = { jd: [], onboarding: [] };

function setupKbZone(zoneId, inputId, type) {
    const zone  = document.getElementById(zoneId);
    const input = document.getElementById(inputId);
    if (!zone || !input) return;

    zone.addEventListener("click",     () => input.click());
    input.addEventListener("change",   () => kbAddFiles(type, input.files));
    zone.addEventListener("dragover",  e => { e.preventDefault(); zone.classList.add("border-indigo-400"); });
    zone.addEventListener("dragleave", () => zone.classList.remove("border-indigo-400"));
    zone.addEventListener("drop", e => {
        e.preventDefault();
        zone.classList.remove("border-indigo-400");
        kbAddFiles(type, e.dataTransfer.files);
    });
}

function kbAddFiles(type, fileList) {
    for (const f of fileList) {
        if (!kbFiles[type].find(x => x.name === f.name)) kbFiles[type].push(f);
    }
    kbRenderList(type);
    const btnId = type === "jd" ? "jdKbUploadBtn" : "obKbUploadBtn";
    const btn = document.getElementById(btnId);
    if (btn) btn.disabled = kbFiles[type].length === 0;
}

function kbRenderList(type) {
    const listId = type === "jd" ? "jdKbFileList" : "obKbFileList";
    const list   = document.getElementById(listId);
    if (!list) return;
    list.innerHTML = kbFiles[type].map((f, i) => `
        <div class="flex items-center justify-between bg-gray-50 rounded-lg px-2 py-1.5">
            <span class="text-xs text-gray-600 truncate flex-1">${f.name}</span>
            <button onclick="kbRemoveFile('${type}',${i})" class="text-gray-300 hover:text-red-400 ml-2 text-xs">✕</button>
        </div>`).join("");
}

function kbRemoveFile(type, idx) {
    kbFiles[type].splice(idx, 1);
    kbRenderList(type);
    const btnId = type === "jd" ? "jdKbUploadBtn" : "obKbUploadBtn";
    const btn = document.getElementById(btnId);
    if (btn) btn.disabled = kbFiles[type].length === 0;
}

async function kbUpload(type) {
    const files = kbFiles[type];
    if (!files.length) return;
    const btnId = type === "jd" ? "jdKbUploadBtn" : "obKbUploadBtn";
    const btn = document.getElementById(btnId);
    btn.disabled  = true;
    btn.innerHTML = `<i class="fas fa-spinner fa-spin mr-1"></i> Uploading…`;

    for (const file of files) {
        const fd = new FormData();
        fd.append("file", file);
        fd.append("doc_type", type);
        try {
            const resp = await fetch("/api/knowledge/upload", { method: "POST", body: fd });
            const data = await resp.json();
            if (data.job_id) kbTrackJob(data.job_id, file.name);
            else showToast(`Failed: ${data.error || "unknown"}`, "error");
        } catch (e) {
            showToast(`Upload failed: ${file.name}`, "error");
        }
    }
    kbFiles[type] = [];
    kbRenderList(type);
    btn.innerHTML = type === "jd" ? "Upload JD Templates" : "Upload Onboarding Docs";
}

function kbTrackJob(jobId, filename) {
    const area  = document.getElementById("kbToastArea");
    const div   = document.createElement("div");
    div.id      = `kbjob-${jobId}`;
    div.className = "flex items-center gap-2 bg-gray-50 border border-gray-100 rounded-lg px-3 py-2";
    div.innerHTML = kbJobHTML("processing", filename);
    if (area) area.prepend(div);

    const interval = setInterval(async () => {
        try {
            const resp = await fetch(`/api/knowledge/status/${jobId}`);
            const data = await resp.json();
            const el = document.getElementById(`kbjob-${jobId}`);
            if (data.status === "done") {
                clearInterval(interval);
                if (el) el.innerHTML = kbJobHTML("done", filename);
                setTimeout(() => el && el.remove(), 5000);
                showToast(`'${filename}' indexed successfully!`, "success");
            } else if (data.status === "error") {
                clearInterval(interval);
                if (el) el.innerHTML = kbJobHTML("error", filename, data.message);
            }
        } catch (e) { clearInterval(interval); }
    }, 2000);
}

function kbJobHTML(status, filename, msg) {
    const icon  = status === "done"   ? "✅" : status === "error" ? "❌" : "⏳";
    const label = status === "done"   ? "Indexed" : status === "error" ? (msg || "Error") : "Processing…";
    return `<span class="text-sm">${icon}</span>
            <div class="min-w-0 flex-1">
                <p class="text-xs font-medium text-gray-700 truncate">${filename}</p>
                <p class="text-xs text-gray-400">${label}</p>
            </div>`;
}

// Init KB dropzones on settings page
document.addEventListener("DOMContentLoaded", () => {
    setupKbZone("jdKbDropZone",  "jdKbInput",  "jd");
    setupKbZone("obKbDropZone",  "obKbInput",  "onboarding");

// ── Notification Preferences ─────────────────────────────────────────────────
const PREF_DEFS = [
    { key: "notif_applications", label: "New Applications",    desc: "Get notified when candidates apply",        default: true  },
    { key: "notif_reminders",    label: "Interview Reminders", desc: "Receive reminders for upcoming interviews", default: true  },
    { key: "notif_job_posts",    label: "Job Posts",           desc: "Get notified when a JD goes live",         default: true  },
    { key: "notif_activity",     label: "Activity Updates",    desc: "Candidate approvals, rejections, etc.",    default: true  },
    { key: "notif_reports",      label: "Weekly Reports",      desc: "Get weekly recruitment analytics reports", default: false },
];

const prefsContainer = document.getElementById("notifPrefsContainer");
const savedLabel     = document.getElementById("notifPrefSaved");

async function loadNotifPrefs() {
    if (!prefsContainer) return;
    try {
        const res   = await fetch("/api/notification-prefs");
        let prefs = {};
        if (res.ok) {
            prefs = await res.json();
        }
        // Fallback to defaults if fetch failed or returned empty
        const defaults = {};
        PREF_DEFS.forEach(p => { defaults[p.key] = p.default; });
        const merged = Object.assign({}, defaults, prefs);

        prefsContainer.innerHTML = buildToggleHTML(merged);
        attachToggleListeners();
    } catch (e) {
        console.error("Load prefs error:", e);
        const defaults = {};
        PREF_DEFS.forEach(p => { defaults[p.key] = p.default; });
        prefsContainer.innerHTML = buildToggleHTML(defaults);
        attachToggleListeners();
    }
}

function buildToggleHTML(prefs) {
    return PREF_DEFS.map(p => {
        const on = !!prefs[p.key];
        return `
        <div class="flex items-center justify-between py-1">
            <div>
                <p class="text-sm font-medium text-gray-800">${p.label}</p>
                <p class="text-xs text-gray-400 mt-0.5">${p.desc}</p>
            </div>
            <label class="inline-flex items-center cursor-pointer select-none">
                <input type="checkbox" data-pref="${p.key}"
                    class="notif-toggle" tabindex="-1" ${on ? "checked" : ""}
                    style="position:fixed;opacity:0;width:0;height:0;pointer-events:none;">
                <div class="notif-track relative w-11 h-6 rounded-full transition-colors duration-200"
                    style="background:${on ? '#4f46e5' : '#d1d5db'}">
                    <div class="notif-thumb absolute top-[2px] left-[2px] w-5 h-5 bg-white rounded-full
                                shadow-sm transition-transform duration-200"
                        style="transform: translateX(${on ? '20px' : '0px'})">
                    </div>
                </div>
            </label>
        </div>`;
    }).join("");
}

function attachToggleListeners() {
    prefsContainer.querySelectorAll(".notif-toggle").forEach(cb => {
        cb.addEventListener("change", function () {
            const track = this.closest("label").querySelector(".notif-track");
            const thumb = this.closest("label").querySelector(".notif-thumb");
            track.style.background = this.checked ? "#4f46e5" : "#d1d5db";
            thumb.style.transform  = this.checked ? "translateX(20px)" : "translateX(0px)";
            saveNotifPrefs();
        });
    });
}

async function saveNotifPrefs() {
    // Build payload from current state of all toggles
    const payload = {};
    prefsContainer.querySelectorAll(".notif-toggle").forEach(cb => {
        payload[cb.dataset.pref] = cb.checked;
    });

    try {
        const res = await fetch("/api/notification-prefs", {
            method:  "POST",
            headers: { "Content-Type": "application/json" },
            body:    JSON.stringify(payload),
        });
        if (!res.ok) throw new Error("Save failed");
        if (savedLabel) {
            savedLabel.classList.remove("hidden");
            setTimeout(() => savedLabel.classList.add("hidden"), 2000);
        }
    } catch (e) {
        showToast("Failed to save preferences.", "error");
    }
}

loadNotifPrefs();

});