document.addEventListener("DOMContentLoaded", () => {
    lucide.createIcons();
    loadOnboarding();
});

let onboardingCandidates     = [];
let generatedDocText         = "";
let _docsSelectedCandidateId = null;

async function loadOnboarding() {
    try {
        const res  = await fetch("/api/onboarding-candidates");
        const data = await res.json();
        if (data.error) { showToast("Error loading candidates: " + data.error, "red"); return; }
        onboardingCandidates = data;
        renderStats(data);
        renderOnboardingList(data);
        populateDocsDropdown(data);
        lucide.createIcons();
    } catch (e) {
        console.error("Load error:", e);
        showToast("Failed to load onboarding data.", "red");
    }
}

function renderStats(candidates) {
    const total  = candidates.length;
    const sent   = candidates.filter(c => c.offer_sent).length;
    const pending = total - sent;
    document.getElementById("statTotal").textContent   = total;
    document.getElementById("statSent").textContent    = sent;
    document.getElementById("statPending").textContent = pending;
}

function renderOnboardingList(candidates) {
    const el = document.getElementById("onboardingList");

    if (!candidates.length) {
        el.innerHTML = `
            <div class="text-center py-16">
                <div class="w-16 h-16 rounded-full bg-indigo-50 flex items-center justify-center mx-auto mb-4">
                    <i data-lucide="briefcase" class="w-8 h-8 text-indigo-300"></i>
                </div>
                <h3 class="text-gray-600 font-semibold mb-1">No candidates in onboarding yet</h3>
                <p class="text-sm text-gray-400 max-w-xs mx-auto">
                    Go to <a href="/scheduled-interview" class="text-indigo-600 hover:underline">Scheduled Interviews</a>,
                    mark interviews as conducted, then approve candidates to see them here.
                </p>
            </div>`;
        lucide.createIcons();
        return;
    }

    el.innerHTML = candidates.map(c => {
        const initials    = c.candidate_name.split(" ").map(n => n[0]).join("").toUpperCase().slice(0, 2);
        const salaryVal   = c.onboarding_salary ? `PKR ${parseInt(c.onboarding_salary).toLocaleString()}` : "Not set";
        const salaryColor = c.onboarding_salary ? "color:#047857;font-weight:600;" : "color:#9ca3af;font-style:italic;";
        const sentBadge   = c.offer_sent
            ? `<span class="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-green-100 text-green-700">
                   <i data-lucide="mail-check" class="w-3 h-3"></i> Offer Sent
               </span>`
            : `<span class="inline-flex items-center gap-1 text-xs font-medium px-2 py-0.5 rounded-full bg-amber-100 text-amber-700">
                   <i data-lucide="mail" class="w-3 h-3"></i> Offer Pending
               </span>`;

        return `
        <div class="group flex flex-col sm:flex-row sm:items-center justify-between gap-4
                    border border-gray-100 rounded-xl px-5 py-4 hover:border-indigo-200
                    hover:shadow-sm transition bg-white">

            <!-- Left: Avatar + Info — fixed width -->
            <div class="flex items-center gap-4" style="min-width:240px;max-width:260px;">
                <div class="w-12 h-12 rounded-full bg-gradient-to-br from-indigo-500 to-purple-500
                            text-white flex items-center justify-center font-bold text-sm shrink-0">
                    ${initials}
                </div>
                <div class="min-w-0">
                    <div class="flex items-center gap-2 flex-wrap mb-0.5">
                        <h3 class="font-semibold text-gray-800 text-sm">${escapeHtml(c.candidate_name)}</h3>
                        ${sentBadge}
                    </div>
                    <p class="text-xs text-indigo-600 font-medium">${escapeHtml(c.job_title || "—")}</p>
                    <p class="text-xs text-gray-400 mt-0.5">Approved: ${formatDate(c.approved_at)}</p>
                </div>
            </div>

            <!-- Center: Salary + Start Date — fixed width, always aligned -->
            <div class="flex flex-col gap-3" style="min-width:180px;width:180px;">

                <!-- Salary -->
                <div class="flex flex-col items-start">
                    <span class="text-xs text-gray-500 mb-1">💰 Monthly Salary</span>
                    <div class="flex items-center gap-2">
                        <div id="salaryDisplay-${c.id}"
                             class="flex items-center gap-1 cursor-pointer"
                             onclick="startSalaryEdit(${c.id}, ${c.onboarding_salary || 0})">
                            <span class="text-sm" style="${salaryColor}">${salaryVal}</span>
                            <i data-lucide="pencil" class="w-3 h-3 text-gray-300"></i>
                        </div>
                        <div id="salaryEdit-${c.id}" class="hidden items-center gap-1">
                            <span class="text-xs text-gray-500">PKR</span>
                            <input type="number" id="salaryInput-${c.id}"
                                   value="${c.onboarding_salary || ''}"
                                   min="0" step="1000"
                                   placeholder="e.g. 150000"
                                   class="w-28 border border-indigo-300 rounded-lg px-2 py-1 text-sm
                                          focus:outline-none focus:ring-2 focus:ring-indigo-400"
                                   onkeydown="if(event.key==='Enter') saveSalary(${c.id}); if(event.key==='Escape') cancelSalaryEdit(${c.id});">
                            <button onclick="saveSalary(${c.id})" title="Save"
                                    class="p-1 transition" style="color:#10b981;">
                                <i data-lucide="check" class="w-4 h-4"></i>
                            </button>
                            <button onclick="cancelSalaryEdit(${c.id})" title="Cancel"
                                    class="p-1 text-gray-400 hover:text-gray-600 transition">
                                <i data-lucide="x" class="w-4 h-4"></i>
                            </button>
                        </div>
                    </div>
                </div>

                <!-- Start / Joining Date -->
                <div class="flex flex-col items-start">
                    <span class="text-xs text-gray-500 mb-1">📅 Start Date</span>
                    <div class="flex items-center gap-2">
                        <div id="dateDisplay-${c.id}"
                             class="flex items-center gap-1 cursor-pointer"
                             onclick="startDateEdit(${c.id}, '${c.joining_date || ""}')">
                            <span class="text-sm" style="${c.joining_date ? 'color:#047857;font-weight:600;' : 'color:#9ca3af;font-style:italic;'}">${c.joining_date ? formatDisplayDate(c.joining_date) : 'Not set'}</span>
                            <i data-lucide="pencil" class="w-3 h-3 text-gray-300"></i>
                        </div>
                        <div id="dateEdit-${c.id}" class="hidden items-center gap-2">
                            <input type="date" id="dateInput-${c.id}"
                                   value="${c.joining_date || ''}"
                                   class="border border-indigo-300 rounded-lg px-2 py-1 text-sm
                                          focus:outline-none focus:ring-2 focus:ring-indigo-400"
                                   onkeydown="if(event.key==='Escape') cancelDateEdit(${c.id});"
                                   onchange="saveJoiningDate(${c.id})">
                            <button onclick="cancelDateEdit(${c.id})" title="Cancel"
                                    class="p-1 text-gray-400 hover:text-gray-600 transition">
                                <i data-lucide="x" class="w-4 h-4"></i>
                            </button>
                        </div>
                    </div>
                </div>

            </div>

            <!-- Right: Actions -->
            <div class="flex items-center gap-2 shrink-0">
                <!-- Send individual offer -->
                <button onclick="sendSingleOffer(${c.id}, '${escapeStr(c.candidate_name)}')"
                        class="flex items-center gap-1 text-xs border border-indigo-300 text-indigo-600
                               px-3 py-1.5 rounded-lg hover:bg-indigo-50 transition whitespace-nowrap
                               ${c.offer_sent ? 'opacity-60' : ''}"
                        title="${c.offer_sent ? 'Offer already sent — click to resend' : 'Send offer letter'}">
                    <i data-lucide="send" class="w-3 h-3"></i>
                    ${c.offer_sent ? 'Resend Offer' : 'Send Offer'}
                </button>

                <!-- Cancel / Remove -->
                <button onclick="openCancelOnboardingDialog(${c.id}, '${escapeStr(c.candidate_name)}')"
                        class="flex items-center gap-1 text-xs border border-red-200 text-red-500
                               px-3 py-1.5 rounded-lg hover:bg-red-50 transition whitespace-nowrap">
                    <i data-lucide="x" class="w-3 h-3"></i> Remove
                </button>
            </div>
        </div>`;
    }).join("");

    lucide.createIcons();
}

function startSalaryEdit(candidateId, currentSalary) {
    document.getElementById(`salaryDisplay-${candidateId}`).classList.add("hidden");
    const editEl = document.getElementById(`salaryEdit-${candidateId}`);
    editEl.classList.remove("hidden");
    editEl.classList.add("flex");
    const input = document.getElementById(`salaryInput-${candidateId}`);
    // Pre-fill with JD salary min if salary not yet set, otherwise use current
    const candidate = onboardingCandidates.find(c => c.id === candidateId);
    if (!currentSalary && candidate && candidate.jd_salary_min) {
        input.value = candidate.jd_salary_min;
    } else {
        input.value = currentSalary || "";
    }
    input.focus();
    lucide.createIcons();
}

function cancelSalaryEdit(candidateId) {
    document.getElementById(`salaryDisplay-${candidateId}`).classList.remove("hidden");
    const editEl = document.getElementById(`salaryEdit-${candidateId}`);
    editEl.classList.add("hidden");
    editEl.classList.remove("flex");
}

function startDateEdit(candidateId, currentDate) {
    document.getElementById(`dateDisplay-${candidateId}`).classList.add("hidden");
    const editEl = document.getElementById(`dateEdit-${candidateId}`);
    editEl.classList.remove("hidden");
    editEl.classList.add("flex");
    const input = document.getElementById(`dateInput-${candidateId}`);
    input.value = currentDate || "";
    input.focus();
    lucide.createIcons();
}

function cancelDateEdit(candidateId) {
    document.getElementById(`dateDisplay-${candidateId}`).classList.remove("hidden");
    const editEl = document.getElementById(`dateEdit-${candidateId}`);
    editEl.classList.add("hidden");
    editEl.classList.remove("flex");
}

async function saveJoiningDate(candidateId) {
    const input       = document.getElementById(`dateInput-${candidateId}`);
    const joiningDate = input.value;
    if (!joiningDate) { cancelDateEdit(candidateId); return; }
    try {
        const res  = await fetch(`/api/onboarding-joining-date/${candidateId}`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ joining_date: joiningDate })
        });
        const data = await res.json();
        if (data.error) { showToast("Error: " + data.error, "red"); return; }
        showToast("✅ Start date saved!", "green");
        await loadOnboarding();
    } catch (e) { showToast("Error: " + e.message, "red"); }
}

function formatDisplayDate(dateStr) {
    if (!dateStr) return "Not set";
    try {
        const d = new Date(dateStr + "T00:00:00");
        return d.toLocaleDateString("en-PK", { day: "numeric", month: "short", year: "numeric" });
    } catch { return dateStr; }
}

async function saveSalary(candidateId) {
    const input  = document.getElementById(`salaryInput-${candidateId}`);
    const salary = parseFloat(input.value);
    if (!salary || salary <= 0) { showToast("Please enter a valid salary.", "red"); return; }

    try {
        const res  = await fetch(`/api/onboarding-salary/${candidateId}`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ salary })
        });
        const data = await res.json();
        if (data.error) { showToast("Error: " + data.error, "red"); return; }
        showToast("✅ Salary updated!", "green");
        const c = onboardingCandidates.find(x => x.id === candidateId);
        if (c) c.onboarding_salary = salary;
        loadOnboarding();
    } catch (e) { showToast("Error: " + e.message, "red"); }
}

async function sendAllOffers() {
    const btn = document.getElementById("sendAllBtn");
    const unsent = onboardingCandidates.filter(c => !c.offer_sent);

    if (!unsent.length) {
        showToast("All offer letters have already been sent!", "yellow");
        return;
    }

    const missingSalary = unsent.filter(c => !c.onboarding_salary || parseFloat(c.onboarding_salary) <= 0);
    const missingDate   = unsent.filter(c => !c.joining_date);

    if (missingSalary.length > 0) {
        const names = missingSalary.map(c => c.candidate_name).join(", ");
        showToast(`⚠️ Please set monthly salary for: ${names}`, "red");
        return;
    }
    if (missingDate.length > 0) {
        const names = missingDate.map(c => c.candidate_name).join(", ");
        showToast(`⚠️ Please set start date for: ${names}`, "red");
        return;
    }

    btn.disabled = true;
    btn.innerHTML = `<i data-lucide="loader" class="w-4 h-4 animate-spin"></i> Sending...`;
    lucide.createIcons();

    try {
        const res  = await fetch("/api/send-offer-letters", { method: "POST" });
        const data = await res.json();
        if (data.error) { showToast("Error: " + data.error, "red"); return; }

        const sentCount   = data.sent?.length  || 0;
        const failedCount = data.failed?.length || 0;

        if (sentCount > 0 && failedCount === 0) {
            showToast(`✅ Offer letters sent to ${sentCount} candidate${sentCount > 1 ? "s" : ""}!`, "green");
        } else if (sentCount > 0) {
            showToast(`⚠️ Sent ${sentCount} offer${sentCount > 1 ? "s" : ""}, ${failedCount} failed. Check email settings.`, "yellow");
        } else {
            showToast("Failed to send offer letters. Check SendGrid settings.", "red");
        }
        loadOnboarding();
    } catch (e) { showToast("Error: " + e.message, "red"); }
    finally {
        btn.disabled = false;
        btn.innerHTML = `<i data-lucide="send" class="w-4 h-4"></i> Send All Offer Letters`;
        lucide.createIcons();
    }
}

async function sendSingleOffer(candidateId, candidateName) {
    const candidate = onboardingCandidates.find(c => c.id === candidateId);
    if (!candidate) { showToast("Candidate not found.", "red"); return; }

    if (!candidate.onboarding_salary || parseFloat(candidate.onboarding_salary) <= 0) {
        showToast("⚠️ Please set a monthly salary for " + candidateName + " before sending the offer letter.", "red");
        const salaryDisplay = document.getElementById(`salaryDisplay-${candidateId}`);
        if (salaryDisplay) {
            salaryDisplay.scrollIntoView({ behavior: "smooth", block: "center" });
            startSalaryEdit(candidateId, 0);
        }
        return;
    }

    if (!candidate.joining_date) {
        showToast("⚠️ Please set a start date for " + candidateName + " before sending the offer letter.", "red");
        const dateDisplay = document.getElementById(`dateDisplay-${candidateId}`);
        if (dateDisplay) {
            dateDisplay.scrollIntoView({ behavior: "smooth", block: "center" });
            startDateEdit(candidateId, "");
        }
        return;
    }

    try {
        const res  = await fetch(`/api/send-offer-letter/${candidateId}`, { method: "POST" });
        const data = await res.json();
        if (data.error) { showToast("Error: " + data.error, "red"); return; }
        showToast(`✅ Offer letter sent to ${candidateName}!`, "green");
        loadOnboarding();
    } catch (e) { showToast("Error: " + e.message, "red"); }
}

let _cancelTargetId = null;

function openCancelOnboardingDialog(candidateId, candidateName) {
    _cancelTargetId = candidateId;
    document.querySelector("#cancelOnboardingDialog p.text-sm.text-gray-500").innerHTML =
        `This will remove <strong>${escapeHtml(candidateName)}</strong> from the onboarding list.
         Use this if the candidate was approved by mistake or has withdrawn.`;
    document.getElementById("cancelOnboardingDialog").classList.remove("hidden");
    document.getElementById("cancelOnboardingOkBtn").onclick = confirmCancelOnboarding;
    lucide.createIcons();
}

function closeCancelOnboardingDialog() {
    document.getElementById("cancelOnboardingDialog").classList.add("hidden");
    _cancelTargetId = null;
}

async function confirmCancelOnboarding() {
    if (!_cancelTargetId) return;
    const id = _cancelTargetId;
    closeCancelOnboardingDialog();
    try {
        const res  = await fetch(`/api/cancel-onboarding/${id}`, { method: "POST" });
        const data = await res.json();
        if (data.error) { showToast("Error: " + data.error, "red"); return; }
        showToast("Candidate removed from onboarding.", "red");
        loadOnboarding();
    } catch (e) { showToast("Error: " + e.message, "red"); }
}

function openDocsModal() {
    generatedDocText         = "";
    _docsSelectedCandidateId = null;
    _generatedDocs           = [];
    _currentDocIndex         = 0;
    // Remove nav row if present
    const oldNav = document.getElementById("docNavRow");
    if (oldNav) oldNav.remove();
    document.getElementById("docsModal").classList.remove("hidden");
    document.getElementById("docsOutput").classList.add("hidden");
    document.getElementById("docsSendBtn").classList.add("hidden");
    document.getElementById("docsFileInput").value = "";
    document.getElementById("docsFileName").classList.add("hidden");
    const ta = document.getElementById("docsContent");
    if (ta) {
        ta.value = "";
        document.getElementById("docsCharCount").textContent = "0";
        ta.addEventListener("input", function() {
            document.getElementById("docsCharCount").textContent = this.value.length;
        }, { once: false });
    }
    // Uncheck all candidate checkboxes
    document.querySelectorAll(".docs-candidate-cb").forEach(cb => { cb.checked = false; });
    const selectAll = document.getElementById("docsSelectAll");
    if (selectAll) { selectAll.checked = false; selectAll.indeterminate = false; }
    lucide.createIcons();
}

function closeDocsModal() {
    document.getElementById("docsModal").classList.add("hidden");
}

function populateDocsDropdown(candidates) {
    const container = document.getElementById("docsCandidateCheckboxes");
    if (!container) return;

    const eligible = candidates.filter(c => c.offer_sent && !c.onboarding_doc_sent);

    if (!eligible.length) {
        container.innerHTML = "";
        const msg = document.createElement("p");
        msg.className = "px-3 py-2 text-xs text-gray-400 italic";
        if (!candidates.some(c => c.offer_sent)) {
            msg.textContent = "Send offer letters first before generating onboarding docs";
        } else {
            msg.textContent = "All eligible candidates have already received onboarding docs";
        }
        container.appendChild(msg);
        return;
    }

    container.innerHTML = "";
    // Select All row
    const allRow = document.createElement("label");
    allRow.className = "flex items-center gap-3 px-3 py-2 hover:bg-indigo-50 cursor-pointer bg-indigo-50/50";
    allRow.innerHTML = `
        <input type="checkbox" id="docsSelectAll" class="accent-indigo-600 w-4 h-4 cursor-pointer">
        <span class="text-xs font-semibold text-indigo-700">Select All (${eligible.length})</span>`;
    container.appendChild(allRow);

    eligible.forEach(c => {
        const row = document.createElement("label");
        row.className = "flex items-center gap-3 px-3 py-2 hover:bg-gray-50 cursor-pointer";
        row.innerHTML = `
            <input type="checkbox" class="docs-candidate-cb accent-indigo-600 w-4 h-4 cursor-pointer"
                   value="${c.id}"
                   data-name="${escapeHtml(c.candidate_name)}"
                   data-job-title="${escapeHtml(c.job_title || '')}"
                   data-salary="${c.onboarding_salary || ''}"
                   data-joining-date="${c.joining_date || ''}">
            <div class="min-w-0">
                <p class="text-sm font-medium text-gray-800">${escapeHtml(c.candidate_name)}</p>
                <p class="text-xs text-gray-400">${escapeHtml(c.job_title || 'N/A')}</p>
            </div>`;
        container.appendChild(row);
    });

    // Wire up Select All toggle
    const selectAllCb = document.getElementById("docsSelectAll");

    function updateGenerateBtn() {
        const chkd = document.querySelectorAll(".docs-candidate-cb:checked");
        const btn = document.getElementById("generateDocsBtn");
        if (!btn) return;
        if (chkd.length === 1) {
            btn.innerHTML = `<i data-lucide="sparkles" class="w-4 h-4"></i> Generate &amp; Preview`;
        } else {
            btn.innerHTML = `<i data-lucide="sparkles" class="w-4 h-4"></i> Generate &amp; Preview All`;
        }
        lucide.createIcons();
    }

    selectAllCb.addEventListener("change", () => {
        document.querySelectorAll(".docs-candidate-cb").forEach(cb => { cb.checked = selectAllCb.checked; });
        updateGenerateBtn();
    });
    document.querySelectorAll(".docs-candidate-cb").forEach(cb => {
        cb.addEventListener("change", () => {
            const all  = document.querySelectorAll(".docs-candidate-cb");
            const chkd = document.querySelectorAll(".docs-candidate-cb:checked");
            selectAllCb.indeterminate = chkd.length > 0 && chkd.length < all.length;
            selectAllCb.checked = chkd.length === all.length;
            updateGenerateBtn();
        });
    });
    updateGenerateBtn(); // set initial state
}

function handleTemplateUpload(input) {
    const file = input.files[0];
    if (!file) return;
    const nameEl = document.getElementById("docsFileName");
    nameEl.textContent = `📄 Template: ${file.name}`;
    nameEl.classList.remove("hidden");
}

// Holds all generated docs before sending: [{id, name, text}, ...]
let _generatedDocs = [];
let _currentDocIndex = 0;

async function generateOnboardingDoc() {
    const checked = document.querySelectorAll(".docs-candidate-cb:checked");
    if (!checked.length) { showToast("Please select at least one candidate.", "red"); return; }

    const btn = document.getElementById("generateDocsBtn");
    btn.disabled = true;
    btn.innerHTML = `<i data-lucide="loader" class="w-4 h-4 animate-spin"></i> Generating…`;
    lucide.createIcons();

    // Read uploaded template file if any
    let templateContent = "";
    const fileInput = document.getElementById("docsFileInput");
    if (fileInput.files && fileInput.files[0]) {
        try {
            const raw = await readFileAsText(fileInput.files[0]);
            templateContent = raw.length > 6000 ? raw.slice(0, 6000) + "\n\n[Template truncated]" : raw;
        } catch(e) {}
    }

    const candidates = Array.from(checked).map(cb => ({
        id:           cb.value,
        name:         cb.dataset.name,
        jobTitle:     cb.dataset.jobTitle,
        salary:       cb.dataset.salary,
        joiningDate:  cb.dataset.joiningDate,
    }));

    _generatedDocs   = [];
    _currentDocIndex = 0;

    for (const c of candidates) {
        btn.innerHTML = `<i data-lucide="loader" class="w-4 h-4 animate-spin"></i> Generating for ${c.name}…`;
        lucide.createIcons();
        try {
            const genRes = await fetch("/api/generate-onboarding-doc", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    candidate_name:   c.name,
                    job_title:        c.jobTitle,
                    salary:           c.salary,
                    joining_date:     c.joiningDate,
                    template_content: templateContent,
                })
            });
            const genData = await genRes.json();
            if (!genData.error) {
                _generatedDocs.push({ id: c.id, name: c.name, text: genData.document });
            } else {
                showToast(`Failed to generate doc for ${c.name}`, "red");
            }
        } catch(e) {
            showToast(`Error generating for ${c.name}: ${e.message}`, "red");
        }
    }

    btn.disabled = false;
    btn.innerHTML = `<i data-lucide="sparkles" class="w-4 h-4"></i> Generate &amp; Preview`;
    lucide.createIcons();

    if (!_generatedDocs.length) {
        showToast("No documents were generated.", "red");
        return;
    }

    // Show preview of first doc
    _showDocPreview(0);
}

function _showDocPreview(index) {
    if (index < 0 || index >= _generatedDocs.length) return;
    _currentDocIndex = index;
    const doc = _generatedDocs[index];

    // Show the preview area
    const outputEl = document.getElementById("docsOutput");
    outputEl.classList.remove("hidden");

    // Update preview header
    const total = _generatedDocs.length;
    outputEl.querySelector("p.text-xs.font-semibold").innerHTML =
        `Preview: <span class="text-indigo-600 font-semibold">${escapeHtml(doc.name)}</span>` +
        (total > 1 ? ` <span class="text-gray-400 font-normal">(${index + 1} of ${total})</span>` : "") +
        ` — <span class="text-indigo-500 font-normal">editable</span>`;

    // Fill textarea
    const ta = document.getElementById("docsContent");
    ta.value = doc.text;
    document.getElementById("docsCharCount").textContent = doc.text.length;

    // Show navigation if multiple docs
    _renderDocNav(index, total);

    // Show send button
    const sendBtn = document.getElementById("docsSendBtn");
    sendBtn.classList.remove("hidden");

    // Show "Send All Without Review" only when multiple docs
    const sendAllBtn = document.getElementById("sendAllRemainingBtn");
    if (sendAllBtn) {
        if (_generatedDocs.length > 1) {
            sendAllBtn.classList.remove("hidden");
        } else {
            sendAllBtn.classList.add("hidden");
        }
    }
    sendBtn.innerHTML = total > 1
        ? `<i data-lucide="send" class="w-4 h-4"></i> Send This & Next`
        : `<i data-lucide="send" class="w-4 h-4"></i> Send to ${escapeHtml(doc.name)}`;
    lucide.createIcons();

    // Scroll preview into view
    outputEl.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function _renderDocNav(index, total) {
    // Remove old nav if exists
    const existing = document.getElementById("docNavRow");
    if (existing) existing.remove();
    if (total <= 1) return;

    const outputEl = document.getElementById("docsOutput");
    const nav = document.createElement("div");
    nav.id = "docNavRow";
    nav.className = "flex items-center justify-between mt-2";
    nav.innerHTML = `
        <button onclick="_showDocPreview(${index - 1})"
                class="text-xs px-3 py-1 rounded-lg border border-gray-200 text-gray-600
                       hover:bg-gray-50 transition ${index === 0 ? 'opacity-30 pointer-events-none' : ''}">
            ← Previous
        </button>
        <span class="text-xs text-gray-400">${index + 1} / ${total}</span>
        <button onclick="_showDocPreview(${index + 1})"
                class="text-xs px-3 py-1 rounded-lg border border-gray-200 text-gray-600
                       hover:bg-gray-50 transition ${index === total - 1 ? 'opacity-30 pointer-events-none' : ''}">
            Next →
        </button>`;
    outputEl.appendChild(nav);
}

// ── Send current previewed doc, then advance to next ─────────
async function sendGeneratedDoc() {
    const ta = document.getElementById("docsContent");
    const docText = ta ? ta.value.trim() : "";
    if (!docText || !_generatedDocs.length) {
        showToast("Please generate a document first.", "red");
        return;
    }

    // Sync edits back to the array before sending
    _generatedDocs[_currentDocIndex].text = docText;

    const doc = _generatedDocs[_currentDocIndex];
    const btn = document.getElementById("docsSendBtn");
    btn.disabled = true;
    btn.innerHTML = `<i data-lucide="loader" class="w-4 h-4 animate-spin"></i> Sending...`;
    lucide.createIcons();

    try {
        const res  = await fetch("/api/send-onboarding-email", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                candidate_id:  parseInt(doc.id),
                document_text: doc.text,
            })
        });
        const data = await res.json();
        if (data.error) { showToast("Error: " + data.error, "red"); return; }

        showToast(`✅ Sent to ${doc.name}!`, "green");

        // Remove sent doc from queue
        _generatedDocs.splice(_currentDocIndex, 1);

        if (_generatedDocs.length === 0) {
            // All docs sent — close modal
            closeDocsModal();
            await loadOnboarding();
        } else {
            // Show next doc (stay at same index, which is now the next item)
            const nextIndex = Math.min(_currentDocIndex, _generatedDocs.length - 1);
            _showDocPreview(nextIndex);
        }
    } catch (e) {
        showToast("Error: " + e.message, "red");
    } finally {
        btn.disabled = false;
        lucide.createIcons();
    }
}

// ── Send all remaining docs without individual review ────────
async function sendAllRemaining() {
    if (!_generatedDocs.length) return;

    // Sync current textarea edits before bulk send
    const ta = document.getElementById("docsContent");
    if (ta && _generatedDocs[_currentDocIndex]) {
        _generatedDocs[_currentDocIndex].text = ta.value.trim();
    }

    const btn = document.getElementById("sendAllRemainingBtn");
    btn.disabled = true;
    btn.innerHTML = `<i data-lucide="loader" class="w-4 h-4 animate-spin"></i> Sending all...`;
    lucide.createIcons();

    let sent = 0, failed = 0;
    for (const doc of [..._generatedDocs]) {
        try {
            const res = await fetch("/api/send-onboarding-email", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ candidate_id: parseInt(doc.id), document_text: doc.text })
            });
            const data = await res.json();
            if (data.error) { failed++; } else { sent++; }
        } catch(e) { failed++; }
    }

    _generatedDocs = [];
    btn.disabled = false;

    if (sent > 0 && failed === 0) {
        showToast(`✅ Sent to all ${sent} candidates!`, "green");
    } else if (sent > 0) {
        showToast(`⚠️ Sent ${sent}, failed ${failed}.`, "yellow");
    } else {
        showToast("❌ All sends failed. Check email settings.", "red");
    }
    closeDocsModal();
    await loadOnboarding();
}

// ── File reader helper ────────────────────────────────────────
function readFileAsText(file) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload  = e => resolve(e.target.result);
        reader.onerror = () => reject(new Error("File read failed"));
        reader.readAsText(file);
    });
}

// ── Helpers ───────────────────────────────────────────────────
function escapeHtml(str) {
    return (str || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
                      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function escapeStr(str) {
    return (str || "").replace(/'/g, "\\'").replace(/"/g, "&quot;");
}

function formatDate(dateStr) {
    if (!dateStr) return "—";
    try {
        return new Date(dateStr).toLocaleDateString("en-PK", { day: "numeric", month: "short", year: "numeric" });
    } catch { return dateStr; }
}

function showToast(message, color = "green") {
    const colors = { green: "bg-green-600", red: "bg-red-500", yellow: "bg-yellow-500" };
    const toast  = document.createElement("div");
    toast.className = `fixed bottom-5 right-5 z-50 text-white text-sm font-medium px-5 py-3 rounded-xl shadow-lg ${colors[color] || colors.green}`;
    toast.textContent = message;
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 3500);
}