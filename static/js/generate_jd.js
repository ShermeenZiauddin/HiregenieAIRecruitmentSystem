document.addEventListener("DOMContentLoaded", () => {

    lucide.createIcons();

    // Set min date on deadline input to today
    const deadlineInput = document.getElementById("deadline");
    if (deadlineInput) {
        const today = new Date().toISOString().split("T")[0];
        deadlineInput.min = today;
        deadlineInput.addEventListener("change", function() {
            if (this.value && this.value < today) {
                this.value = today;
                showToast("Application deadline cannot be in the past.", "error");
            }
        });
    }

    const generateBtn     = document.getElementById("generateBtn");
    const clearBtn        = document.getElementById("clearBtn");
    const saveBtn         = document.getElementById("saveBtn");
    const previewBtn      = document.getElementById("previewBtn");
    const linkedinBtn     = document.getElementById("linkedinBtn");
    const confirmLinkedIn = document.getElementById("confirmLinkedIn");
    const closePreview    = document.getElementById("closePreview");
    const closePreviewBtn = document.getElementById("closePreviewBtn");
    const promptInput     = document.getElementById("jdPrompt");
    const jdFormContainer = document.getElementById("jdFormContainer");
    const loadingSpinner  = document.getElementById("loadingSpinner");
    const previewModal    = document.getElementById("previewModal");
    const previewContent  = document.getElementById("previewContent");

    const deleteModal      = document.getElementById("deleteModal");
    const deleteJdTitle    = document.getElementById("deleteJdTitle");
    const confirmDeleteBtn = document.getElementById("confirmDeleteBtn");
    const cancelDeleteBtn  = document.getElementById("cancelDeleteBtn");

    let skills   = [];
    let benefits = [];
    let keywords = [];

    let currentThreadID   = null;
    let isPosted          = false;
    let pendingDeleteAction = null;   // stores the form action URL when modal is open


    async function apiFetch(url, options = {}) {
        const res = await fetch(url, options);

        if (!res.ok) {
            throw new Error(`Request failed (${res.status} ${res.statusText})`);
        }

        const data = await res.json();

        if (data.error) {
            throw new Error(data.error);
        }

        return data;
    }

    const urlParams = new URLSearchParams(window.location.search);
    const threadId  = urlParams.get("thread_id");
    const isNewJD   = urlParams.get("new") === "1";

    if (isNewJD) {
        // Explicitly clear everything for a fresh JD
        PageMemory.clear("generate_jd");
        currentThreadID = null;
    } else if (threadId) {
        currentThreadID = threadId;
        loadSavedJD(threadId);
    } else {
        // No URL param — try restoring unsaved work from memory
        _restoreFromMemory();
    }


    function renderTags(list, container, hiddenInput) {
        container.innerHTML = "";
        list.forEach((item, index) => {
            const tag = document.createElement("div");
            tag.className = "flex items-center bg-indigo-100 text-indigo-700 text-xs px-2 py-1 rounded-full gap-1";

            const label = document.createElement("span");
            label.textContent = item;

            const removeBtn = document.createElement("button");
            removeBtn.type      = "button";
            removeBtn.innerHTML = "&times;";
            removeBtn.className = "text-indigo-400 hover:text-red-500 font-bold leading-none";
            removeBtn.addEventListener("click", () => {
                list.splice(index, 1);
                renderTags(list, container, hiddenInput);
            });

            tag.appendChild(label);
            tag.appendChild(removeBtn);
            container.appendChild(tag);
        });
        hiddenInput.value = list.join(",");
    }

    function setupTagInput(inputEl, addBtn, list, container, hiddenInput) {
        addBtn.addEventListener("click", () => {
            const value = inputEl.value.trim();
            if (value && !list.includes(value)) {
                list.push(value);
                inputEl.value = "";
                renderTags(list, container, hiddenInput);
            }
        });
        inputEl.addEventListener("keydown", e => {
            if (e.key === "Enter") { e.preventDefault(); addBtn.click(); }
        });
    }

    setupTagInput(
        document.getElementById("skillInput"), document.getElementById("addSkillBtn"),
        skills, document.getElementById("skillsTagList"), document.getElementById("skills")
    );
    setupTagInput(
        document.getElementById("benefitInput"), document.getElementById("addBenefitBtn"),
        benefits, document.getElementById("benefitsTagList"), document.getElementById("benefits")
    );
    setupTagInput(
        document.getElementById("keywordInput"), document.getElementById("addKeywordBtn"),
        keywords, document.getElementById("keywordsTagList"), document.getElementById("resumeKeywords")
    );

    function toISODate(dateStr) {
        if (!dateStr) return "";
        if (/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) return dateStr;
        const parsed = new Date(dateStr);
        if (isNaN(parsed.getTime())) return "";
        return parsed.toISOString().split("T")[0];
    }

    // Extracts first number from strings like "2000 rs", "$1,500", "80000 PKR",
    // "3 lac", "2.5 lakh", "3lac" etc. (1 lac = 100,000)
    // Used only for salary — NOT experience (we keep "3+" / "3-5 years" as-is)
    function extractSalaryNumber(val) {
        if (val === null || val === undefined || val === "") return "";
        if (!isNaN(val) && String(val).trim() !== "") return String(val).trim();
        const str = String(val).replace(/,/g, "").toLowerCase().trim();
        // Handle lac/lakh/lacs keywords (e.g. "3 lac", "2.5 lakh", "10lacs")
        const lacMatch = str.match(/(\d+(\.\d+)?)\s*(lac|lakh|lacs)/);
        if (lacMatch) return String(Math.round(parseFloat(lacMatch[1]) * 100000));
        const match = str.match(/\d+(\.\d+)?/);
        return match ? match[0] : "";
    }

    function setField(id, value) {
        const el = document.getElementById(id);
        if (!el) return;
        if (el.tagName === "SELECT") {
            // Try to match option value case-insensitively
            const val = (value || "").toString().toLowerCase();
            for (const opt of el.options) {
                if (opt.value.toLowerCase() === val) {
                    el.value = opt.value;
                    return;
                }
            }
            el.value = "";
        } else {
            el.value = value || "";
        }
        // Sync jobType buttons if setting jobType hidden field
        if (id === "jobType") _syncJobTypeButtons(value || "");
    }

    function getField(id) {
        const el = document.getElementById(id);
        return el ? el.value.trim() : "";
    }

    // ── Job Type button logic ─────────────────────────────────────────────────
    let _selectedJobType = "";

    function _syncJobTypeButtons(val) {
        _selectedJobType = val;
        document.querySelectorAll(".job-type-btn").forEach(btn => {
            const active = btn.dataset.value === val;
            btn.className = active
                ? "job-type-btn px-3 py-1.5 text-sm rounded-lg border border-indigo-600 bg-indigo-50 text-indigo-700 font-medium transition"
                : "job-type-btn px-3 py-1.5 text-sm rounded-lg border border-gray-300 text-gray-600 hover:border-indigo-500 hover:text-indigo-600 transition";
        });
        document.getElementById("jobType").value = val;
    }

    document.querySelectorAll(".job-type-btn").forEach(btn => {
        btn.addEventListener("click", () => _syncJobTypeButtons(btn.dataset.value));
    });

    const customJobTypeBtn   = document.getElementById("customJobTypeBtn");
    const customJobTypeInput = document.getElementById("customJobTypeInput");

    customJobTypeBtn.addEventListener("click", () => {
        customJobTypeInput.classList.remove("hidden");
        customJobTypeInput.focus();
    });

    customJobTypeInput.addEventListener("keydown", e => {
        if (e.key === "Enter") {
            e.preventDefault();
            const val = customJobTypeInput.value.trim();
            if (!val) return;
            // Add as a new button if not already there
            const existing = [...document.querySelectorAll(".job-type-btn")]
                .find(b => b.dataset.value.toLowerCase() === val.toLowerCase());
            if (!existing) {
                const newBtn = document.createElement("button");
                newBtn.type = "button";
                newBtn.dataset.value = val;
                newBtn.className = "job-type-btn px-3 py-1.5 text-sm rounded-lg border border-gray-300 text-gray-600 hover:border-indigo-500 hover:text-indigo-600 transition";
                newBtn.textContent = val;
                newBtn.addEventListener("click", () => _syncJobTypeButtons(newBtn.dataset.value));
                document.getElementById("jobTypeOptions").insertBefore(newBtn, customJobTypeBtn);
            }
            _syncJobTypeButtons(val);
            customJobTypeInput.value = "";
            customJobTypeInput.classList.add("hidden");
        }
        if (e.key === "Escape") {
            customJobTypeInput.classList.add("hidden");
        }
    });

    // ── Location: no external validation needed ───────────────────────────────
    const addressInput   = document.getElementById("address");
    const locationStatus = document.getElementById("locationStatus");
    const locationSugg   = document.getElementById("locationSuggestions");

    // Hide any leftover UI elements
    if (locationStatus) locationStatus.classList.add("hidden");
    if (locationSugg)   locationSugg.classList.add("hidden");

    // Hide suggestions when clicking outside
    document.addEventListener("click", e => {
        if (locationSugg && !addressInput.contains(e.target) && !locationSugg.contains(e.target)) {
            locationSugg.classList.add("hidden");
        }
    });

    // ── Experience: allow "3+", "3-5 years" — only block if starts with negative
    document.getElementById("experience").addEventListener("input", function () {
        const firstNum = this.value.match(/^-?\d+/);
        if (firstNum && parseInt(firstNum[0]) < 0) {
            document.getElementById("experienceError").classList.remove("hidden");
        } else {
            document.getElementById("experienceError").classList.add("hidden");
        }
    });

    // ── Salary: block negative + min > max check ─────────────────────────────
    ["salaryMin", "salaryMax"].forEach(id => {
        document.getElementById(id).addEventListener("input", function () {
            const val = parseFloat(this.value);
            const errEl = document.getElementById("salaryError");
            if (this.value !== "" && val < 0) {
                this.value = 0;
                errEl.textContent = "Salary values cannot be negative.";
                errEl.classList.remove("hidden");
            } else {
                const minVal = parseFloat(document.getElementById("salaryMin").value || 0);
                const maxVal = parseFloat(document.getElementById("salaryMax").value || 0);
                const minFilled = document.getElementById("salaryMin").value !== "";
                const maxFilled = document.getElementById("salaryMax").value !== "";
                if (minFilled && maxFilled && minVal > maxVal) {
                    errEl.textContent = "Minimum salary cannot be greater than maximum.";
                    errEl.classList.remove("hidden");
                } else {
                    errEl.classList.add("hidden");
                }
            }
        });
    });

    function setPostedState(posted) {
        isPosted = posted;
        [saveBtn, linkedinBtn, confirmLinkedIn].forEach(btn => {
            btn.disabled = posted;
            btn.classList.toggle("opacity-50", posted);
            btn.classList.toggle("cursor-not-allowed", posted);
        });
    }

    function setGenerateLoading(loading) {
        loadingSpinner.classList.toggle("hidden", !loading);
        generateBtn.disabled = loading;
    }

    function showForm() {
        jdFormContainer.classList.remove("hidden");
        lucide.createIcons();
    }

    function fillFormFromJD(jd) {
        setField("jobTitle",     jd.role             || jd.jobTitle     || "");
        setField("department",   jd.department       || "");
        const addr = jd.Address || jd.address || "";
        setField("address", addr);

        setField("jobType",      jd.JobType          || jd.jobType      || "");
        setField("jobMode",      jd.JobMode          || jd.jobMode      || "");
        setField("experience",   jd.experience != null ? String(jd.experience) : "");
        // Salary range - handle both old single value and new min/max format
        const salaryRaw = jd.Salary || jd.salary || "";
        if (jd.salaryMin !== undefined || jd.salaryMax !== undefined) {
            setField("salaryMin", extractSalaryNumber(jd.salaryMin));
            setField("salaryMax", extractSalaryNumber(jd.salaryMax));
        } else if (salaryRaw) {
            // Legacy: parse "50000-80000", "50000 rs", "$1500" into min/max
            const parts = String(salaryRaw).split(/[-–to]+/).map(s => s.trim());
            setField("salaryMin", extractSalaryNumber(parts[0] || salaryRaw));
            setField("salaryMax", extractSalaryNumber(parts[1] || ""));
        }
        setField("summary",      jd.summary          || "");
        setField("requirements", jd.MinimumEducation || jd.requirements || "");
        const rawDate = jd.LastDateToApply || jd.deadline || "";
        setField("deadline", toISODate(rawDate))


        // Mutate arrays in-place so setupTagInput closures stay valid.
        // Reassigning (skills = [...]) breaks the closure references captured
        // at startup, causing added tags to push into a stale array and wipe the list.
        skills.splice(0, skills.length,     ...(jd.skills                               || []));
        benefits.splice(0, benefits.length,  ...(jd.BenefitsOffered || jd.benefits       || []));
        keywords.splice(0, keywords.length,  ...(jd.ResumeKeywords  || jd.resumeKeywords || []));

        renderTags(skills,   document.getElementById("skillsTagList"),   document.getElementById("skills"));
        renderTags(benefits, document.getElementById("benefitsTagList"), document.getElementById("benefits"));
        renderTags(keywords, document.getElementById("keywordsTagList"), document.getElementById("resumeKeywords"));
    }

    async function loadSavedJD(id) {
        try {
            const data = await apiFetch(`/api/get_jd/${id}`);
            fillFormFromJD(data.jd);
            showForm();
            setPostedState(data.posted);
        } catch (e) {
            console.error("Load JD error:", e);
            // If JD not found (deleted/expired), clear stale thread ID so
            // a newly generated JD gets a fresh ID on save
            if (e.message.includes("404") || e.message.includes("not found")) {
                currentThreadID = null;
            } else {
                showToast(`Could not load saved JD: ${e.message}`, "error");
            }
        }
    }

    // ── Full page memory: save every field change ────────────────
    function _saveToMemory() {
        PageMemory.save("generate_jd", "thread_id",    currentThreadID);
        PageMemory.save("generate_jd", "prompt",       promptInput.value);
        PageMemory.save("generate_jd", "form_visible", !jdFormContainer.classList.contains("hidden"));
        PageMemory.save("generate_jd", "fields", JSON.stringify({
            jobTitle:     getField("jobTitle"),
            department:   getField("department"),
            address:      getField("address"),
            jobType:      getField("jobType"),
            jobMode:      getField("jobMode"),
            experience:   getField("experience"),
            salaryMin:    getField("salaryMin"),
            salaryMax:    getField("salaryMax"),
            summary:      getField("summary"),
            requirements: getField("requirements"),
            deadline:     getField("deadline"),
        }));
        PageMemory.save("generate_jd", "skills",   JSON.stringify(skills));
        PageMemory.save("generate_jd", "benefits",  JSON.stringify(benefits));
        PageMemory.save("generate_jd", "keywords",  JSON.stringify(keywords));
    }

    function _restoreFromMemory() {
        const savedThreadId = PageMemory.load("generate_jd", "thread_id");
        const savedPrompt   = PageMemory.load("generate_jd", "prompt");
        const formVisible   = PageMemory.load("generate_jd", "form_visible");
        const savedFields   = PageMemory.load("generate_jd", "fields");
        const savedSkills   = PageMemory.load("generate_jd", "skills");
        const savedBenefits = PageMemory.load("generate_jd", "benefits");
        const savedKeywords = PageMemory.load("generate_jd", "keywords");

        if (!savedPrompt && !savedFields) return; // nothing saved

        if (savedPrompt)   promptInput.value = savedPrompt;
        if (savedThreadId) currentThreadID   = savedThreadId;

        if (savedFields) {
            try {
                const f = JSON.parse(savedFields);
                Object.entries(f).forEach(([key, val]) => val && setField(key, val));

            } catch(e) {}
        }
        if (savedSkills)   { try { skills.push(...JSON.parse(savedSkills));   renderTags(skills,   document.getElementById("skillsTagList"),   document.getElementById("skills"));   } catch(e){} }
        if (savedBenefits) { try { benefits.push(...JSON.parse(savedBenefits)); renderTags(benefits, document.getElementById("benefitsTagList"), document.getElementById("benefits")); } catch(e){} }
        if (savedKeywords) { try { keywords.push(...JSON.parse(savedKeywords)); renderTags(keywords, document.getElementById("keywordsTagList"), document.getElementById("resumeKeywords")); } catch(e){} }

        if (formVisible) {
            showForm();
            showToast("Restored your unsaved JD draft ✏️", "info");
        }
    }

    // Auto-save on any input change
    jdFormContainer.addEventListener("input",  () => _saveToMemory());
    jdFormContainer.addEventListener("change", () => _saveToMemory());
    promptInput.addEventListener("input",      () => _saveToMemory());

    generateBtn.addEventListener("click", async () => {
        const prompt = promptInput.value.trim();
        if (!prompt) {
            showToast("Please enter a prompt first.", "info");
            return;
        }

        setGenerateLoading(true);
        try {
            const data = await apiFetch("/api/generate_jd", {
                method:  "POST",
                headers: { "Content-Type": "application/json" },
                body:    JSON.stringify({ prompt }),
            });
            fillFormFromJD(data.jd);
            showForm();
            _saveToMemory();
            showToast("Job description generated!", "success");
        } catch (e) {
            console.error("Generate error:", e);
            showToast(`Generation failed: ${e.message}`, "error");
        } finally {
            setGenerateLoading(false);
        }
    });

    clearBtn.addEventListener("click", () => {
        promptInput.value = "";
        // Clear all form fields
        ["jobTitle","department","address","jobType","jobMode","experience",
         "salaryMin","salaryMax","summary","requirements","deadline"].forEach(id => setField(id, ""));
        // Clear tags (mutate in-place to keep closure references valid)
        skills.splice(0); benefits.splice(0); keywords.splice(0);
        renderTags(skills,   document.getElementById("skillsTagList"),   document.getElementById("skills"));
        renderTags(benefits, document.getElementById("benefitsTagList"), document.getElementById("benefits"));
        renderTags(keywords, document.getElementById("keywordsTagList"), document.getElementById("resumeKeywords"));
        jdFormContainer.classList.add("hidden");
        currentThreadID = null;
        isPosted = false;
        PageMemory.clear("generate_jd");  // clear saved draft
    });


    saveBtn.addEventListener("click", async () => {
        const requiredFields = [
            { id: "jobTitle",     label: "Job Title" },
            { id: "address",      label: "Location" },
            { id: "jobType",      label: "Employment Type" },
            { id: "jobMode",      label: "Job Mode" },
            { id: "experience",   label: "Experience" },
            { id: "deadline",     label: "Application Deadline" },
            { id: "requirements", label: "Education" },
        ];

        for (const field of requiredFields) {
            if (!getField(field.id)) {
                showToast(`Please fill in: ${field.label}`, "error");
                document.getElementById(field.id)?.focus();
                return;
            }
        }
        if (!skills.length) {
            showToast("Please add at least one skill.", "error");
            return;
        }

        // Validate deadline: must not be in the past
        const deadlineVal = getField("deadline");
        if (deadlineVal) {
            const todayStr = new Date().toISOString().split("T")[0];
            if (deadlineVal < todayStr) {
                showToast("Application deadline cannot be in the past.", "error");
                document.getElementById("deadline")?.focus();
                return;
            }
        }

        // Validate experience: must be present and not start with a negative number
        const expRaw = getField("experience");
        const expFirstNum = expRaw.match(/^-?\d+/);
        if (!expRaw) {
            showToast("Please enter an Experience value.", "error");
            document.getElementById("experience")?.focus();
            return;
        }
        if (expFirstNum && parseInt(expFirstNum[0]) < 0) {
            showToast("Experience cannot be negative.", "error");
            document.getElementById("experience")?.focus();
            return;
        }

        // Validate salary: non-negative AND min must not exceed max
        const salMin = getField("salaryMin");
        const salMax = getField("salaryMax");
        const salErrEl = document.getElementById("salaryError");
        if ((salMin && parseFloat(salMin) < 0) || (salMax && parseFloat(salMax) < 0)) {
            showToast("Salary values cannot be negative.", "error");
            salErrEl.textContent = "Salary values cannot be negative.";
            salErrEl.classList.remove("hidden");
            document.getElementById("salaryMin")?.focus();
            return;
        }
        if (salMin && salMax && parseFloat(salMin) > parseFloat(salMax)) {
            showToast("Minimum salary cannot be greater than maximum salary.", "error");
            salErrEl.textContent = "Minimum salary cannot be greater than maximum.";
            salErrEl.classList.remove("hidden");
            document.getElementById("salaryMin")?.focus();
            return;
        }
        if (salErrEl) salErrEl.classList.add("hidden");

        const payload = {
            thread_id:      currentThreadID,
            jobTitle:       getField("jobTitle"),
            address:        getField("address"),
            salaryMin:      getField("salaryMin"),
            salaryMax:      getField("salaryMax"),
            skills,
            benefits,
            resumeKeywords: keywords,
            department:     getField("department"),
            experience:     getField("experience"),
            jobMode:        getField("jobMode"),
            jobType:        getField("jobType"),
            requirements:   getField("requirements"),
            deadline:       getField("deadline"),
            summary:        getField("summary"),
        };

        try {
            const data = await apiFetch("/save-jd", {
                method:  "POST",
                headers: { "Content-Type": "application/json" },
                body:    JSON.stringify(payload),
            });
            showToast("Job Description saved successfully!", "success");
            if (data.thread_id) {
                currentThreadID = data.thread_id;
                _saveToMemory();  // persist latest saved state
            }
        } catch (e) {
            console.error("Save error:", e);
            showToast(`Save failed: ${e.message}`, "error");
        }
    });

    document.querySelectorAll(".delete-jd-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            pendingDeleteAction = btn.dataset.action;   // e.g. /delete_thread/<id>
            deleteJdTitle.textContent = btn.dataset.title;
            deleteModal.classList.remove("hidden");
            lucide.createIcons();
        });
    });

    function closeDeleteModal() {
        deleteModal.classList.add("hidden");
        pendingDeleteAction = null;
    }

    cancelDeleteBtn.addEventListener("click", closeDeleteModal);
    deleteModal.addEventListener("click", e => {
        if (e.target === deleteModal) closeDeleteModal();
    });

    confirmDeleteBtn.addEventListener("click", async () => {
        if (!pendingDeleteAction) return;

        confirmDeleteBtn.disabled = true;
        confirmDeleteBtn.innerHTML = `
            <i data-lucide="loader" class="w-4 h-4 animate-spin"></i> Deleting...`;
        lucide.createIcons();

        try {
            const res = await fetch(pendingDeleteAction, { method: "POST" });

            if (res.ok || res.redirected) {
                closeDeleteModal();
                showToast("Job Description deleted successfully.", "success");
                // Reload after short delay so user sees the toast
                setTimeout(() => window.location.reload(), 1500);
            } else {
                throw new Error(`Server responded with ${res.status}`);
            }
        } catch (e) {
            console.error("Delete error:", e);
            showToast("Failed to delete JD. Please try again.", "error");
            closeDeleteModal();
        }
    });


    async function markAsPosted() {
        const id = currentThreadID;
        if (!id) {
            showToast("Please save the JD before posting to LinkedIn.", "info");
            return;
        }

        linkedinBtn.disabled     = true;
        confirmLinkedIn.disabled = true;
        linkedinBtn.textContent  = "Posting...";

        try {
            const result = await apiFetch(`/jd/${id}/mark-posted`, { method: "POST" });
            if (result.linkedin) {
                showToast("✅ JD posted to LinkedIn successfully!", "success");
            } else {
                showToast("JD marked as posted. LinkedIn sharing skipped (not connected).", "info");
            }
            setTimeout(() => window.location.reload(), 1500);
        } catch (e) {
            console.error("Mark posted error:", e);
            showToast(`Could not post: ${e.message}`, "error");
            linkedinBtn.disabled     = false;
            confirmLinkedIn.disabled = false;
            linkedinBtn.textContent  = "Post to LinkedIn";
        }
    }

    linkedinBtn.addEventListener("click", markAsPosted);
    confirmLinkedIn.addEventListener("click", markAsPosted);

    // ── Preview Modal ─────────────────────────────────────────────

    previewBtn.addEventListener("click", () => {
        const savedId   = currentThreadID || threadId;
        const applyLink = savedId ? `${window.location.origin}/apply/${savedId}` : null;

        const pill = (text, color = "indigo") =>
            `<span class="inline-block px-2.5 py-0.5 rounded-full text-xs font-medium
                          bg-${color}-100 text-${color}-700 border border-${color}-200">
                ${text}
             </span>`;

        const infoRow = (icon, label, value) => value ? `
            <div class="flex items-start gap-2.5">
                <i data-lucide="${icon}" class="w-4 h-4 text-gray-400 mt-0.5 shrink-0"></i>
                <div>
                    <span class="text-xs text-gray-400 block leading-none mb-0.5">${label}</span>
                    <span class="text-sm text-gray-800 font-medium">${value}</span>
                </div>
            </div>` : "";

        const tagList = (items, color = "gray") => items.length
            ? items.map(t => pill(t, color)).join(" ")
            : `<span class="text-xs text-gray-400">—</span>`;

        const title      = getField("jobTitle");
        const dept       = getField("department");
        const mode       = getField("jobMode");
        const type       = getField("jobType");
        const location   = getField("address");
        const experience = getField("experience");
        const salaryMin  = getField("salaryMin");
        const salaryMax  = getField("salaryMax");
        const salary     = salaryMin && salaryMax ? `${salaryMin} – ${salaryMax}`
                         : salaryMin || salaryMax || "";
        const education  = getField("requirements");
        const deadline   = getField("deadline");
        const summary    = getField("summary");

        const modeColor  = { "Remote": "green", "Hybrid": "yellow", "On-site": "blue" }[mode] || "gray";
        const typeColor  = type?.toLowerCase().includes("full") ? "indigo" : "purple";

        let html = `

        <!-- ── Company / title banner ────────────────────────── -->
        <div class="mb-5">
            <div class="flex flex-wrap items-start justify-between gap-3">
                <div>
                    <h2 class="text-xl font-bold text-gray-900 leading-tight">
                        ${title || "Job Title"}
                    </h2>
                    ${dept ? `<p class="text-sm text-gray-500 mt-0.5">${dept}</p>` : ""}
                </div>
                <div class="flex flex-wrap gap-2 mt-1">
                    ${mode ? pill(mode, modeColor) : ""}
                    ${type ? pill(type, typeColor) : ""}
                </div>
            </div>
        </div>

        <!-- ── Key details grid ──────────────────────────────── -->
        <div class="grid grid-cols-2 sm:grid-cols-3 gap-4 p-4
                    bg-gray-50 border border-gray-100 rounded-xl mb-5">
            ${infoRow("map-pin",     "Location",    location)}
            ${infoRow("briefcase",   "Experience",  experience)}
            ${infoRow("banknote",    "Salary",      salary)}
            ${infoRow("graduation-cap", "Education", education)}
            ${infoRow("calendar",    "Apply By",    deadline)}
        </div>

        <!-- ── Summary ───────────────────────────────────────── -->
        ${summary ? `
        <div class="mb-5">
            <h3 class="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">
                About the Role
            </h3>
            <p class="text-sm text-gray-700 leading-relaxed">${summary}</p>
        </div>` : ""}

        <!-- ── Required Skills ───────────────────────────────── -->
        ${skills.length ? `
        <div class="mb-5">
            <h3 class="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">
                Required Skills
            </h3>
            <div class="flex flex-wrap gap-2">
                ${tagList(skills, "indigo")}
            </div>
        </div>` : ""}

        <!-- ── Benefits ──────────────────────────────────────── -->
        ${benefits.length ? `
        <div class="mb-5">
            <h3 class="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">
                Benefits & Perks
            </h3>
            <div class="flex flex-wrap gap-2">
                ${tagList(benefits, "green")}
            </div>
        </div>` : ""}

        <!-- ── Resume Keywords ───────────────────────────────── -->
        ${keywords.length ? `
        <div class="mb-5">
            <h3 class="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-2">
                Resume Keywords
            </h3>
            <div class="flex flex-wrap gap-2">
                ${tagList(keywords, "gray")}
            </div>
        </div>` : ""}

        <!-- ── Apply CTA ─────────────────────────────────────── -->
        ${applyLink ? `
        <div class="mt-6 p-4 bg-indigo-50 border border-indigo-100 rounded-xl
                    flex flex-col sm:flex-row items-start sm:items-center
                    justify-between gap-3">
            <div>
                <p class="text-xs font-semibold text-indigo-700 mb-0.5">Application Link</p>
                <a href="${applyLink}" target="_blank"
                   class="text-xs text-indigo-600 hover:underline break-all font-mono">
                    ${applyLink}
                </a>
            </div>
            <a href="${applyLink}" target="_blank"
               class="shrink-0 inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600
                      hover:bg-indigo-700 text-white text-xs font-semibold rounded-lg transition">
                <i data-lucide="send" class="w-3.5 h-3.5"></i> Apply Now
            </a>
        </div>` : `
        <div class="mt-6 p-4 bg-amber-50 border border-amber-200 rounded-xl
                    flex items-start gap-3">
            <i data-lucide="alert-triangle" class="w-4 h-4 text-amber-500 shrink-0 mt-0.5"></i>
            <div>
                <p class="text-xs font-semibold text-amber-700 mb-0.5">JD Not Saved Yet</p>
                <p class="text-xs text-amber-600">
                    Save this Job Description first to generate a shareable application link.
                    Candidates cannot apply until the JD is saved.
                </p>
            </div>
        </div>`}`;

        previewContent.innerHTML = html;
        previewModal.classList.remove("hidden");
        lucide.createIcons();
    });

    function closePreviewModal() { previewModal.classList.add("hidden"); }

    closePreview.addEventListener("click", closePreviewModal);
    closePreviewBtn.addEventListener("click", closePreviewModal);
    previewModal.addEventListener("click", e => {
        if (e.target === previewModal) closePreviewModal();
    });

});