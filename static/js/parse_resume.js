document.addEventListener("DOMContentLoaded", function () {

    const jobList             = document.getElementById("jobList");
    const jobDetails          = document.getElementById("jobDetails");
    const jobTitleEl          = document.getElementById("jobTitle");
    const jobInfoEl           = document.getElementById("jobInfo");
    const candidateSection    = document.getElementById("candidateSection");
    const candidatesContainer = document.getElementById("candidatesContainer");
    const parseBtn            = document.getElementById("parseBtn");

    const jdDescriptionBox = document.getElementById("jdDescriptionBox");
    const jdSummary        = document.getElementById("jdSummary");
    const jdExtra          = document.getElementById("jdExtra");
    const jdExperience     = document.getElementById("jdExperience");
    const jdSkills         = document.getElementById("jdSkills");
    const jdRequirements   = document.getElementById("jdRequirements");
    const toggleJD         = document.getElementById("toggleJD");

    toggleJD.addEventListener("click", () => {
        const isHidden = jdExtra.classList.contains("hidden");
        jdExtra.classList.toggle("hidden", !isHidden);
        toggleJD.textContent = isHidden ? "See Less" : "See More";
    });

    let currentJdId = null;

    // ── Persist selected JD ──────────────────────────────────────
    function saveMemory() {
        PageMemory.save("parse_resume", "jd_id", currentJdId);
    }


    function renderJDDescription(jd) {
        jdSummary.textContent = jd.summary || "No summary available.";

        jdExperience.textContent = jd.experience || "—";

        jdSkills.innerHTML = (jd.skills || [])
            .map(s => `<span class="text-xs bg-indigo-100 text-indigo-700
                                   px-2 py-0.5 rounded-full">${s}</span>`)
            .join("");

        const reqs = [
            jd.minimumEducation  ? `Education: ${jd.minimumEducation}`  : null,
            jd.jobMode           ? `Work Mode: ${jd.jobMode}`           : null,
            jd.jobType           ? `Job Type: ${jd.jobType}`            : null,
            jd.salary            ? `Salary: ${jd.salary}`               : null,
            jd.address           ? `Location: ${jd.address}`            : null,
            jd.deadline          ? `Apply By: ${jd.deadline}`           : null,
        ].filter(Boolean);

        jdRequirements.innerHTML = reqs.length
            ? reqs.map(r => `<li>${r}</li>`).join("")
            : "<li class='text-gray-400'>No additional requirements listed.</li>";

        jdExtra.classList.add("hidden");
        toggleJD.textContent = "See More";

        jdDescriptionBox.classList.remove("hidden");
    }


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


    function setParseButtonLoading(loading) {
        parseBtn.innerHTML = loading
            ? `<i data-lucide="sparkles" class="w-4 h-4 sparkle-animate"></i> Parsing...`
            : `<i data-lucide="sparkles" class="w-4 h-4"></i> Parse Resumes`;
        parseBtn.disabled = loading;
        if (window.lucide) lucide.createIcons();
    }

    function showCandidateError(message) {
        candidatesContainer.innerHTML = `
            <div class="flex items-center gap-2 text-sm text-red-600 bg-red-50
                        border border-red-200 rounded-lg px-4 py-3">
                <i data-lucide="alert-circle" class="w-4 h-4 shrink-0"></i>
                ${message}
            </div>`;
        candidateSection.classList.remove("hidden");
        if (window.lucide) lucide.createIcons();
    }

    function getMatchStyle(score) {
        if (score >= 80) return "text-green-600 bg-green-100";
        if (score >= 60) return "text-yellow-600 bg-yellow-100";
        return "text-red-600 bg-red-100";
    }


    async function loadPostedJDs() {
        const restoredJdId = PageMemory.load("parse_resume", "jd_id");
        try {
            const res = await fetch("/posted-jds");
            if (!res.ok) { renderJDList([], null); return; }
            const data = await res.json();
            if (!Array.isArray(data)) { renderJDList([], null); return; }
            renderJDList(data, restoredJdId);
        } catch (e) {
            console.error("Error loading JDs:", e);
            renderJDList([], null);
        }
    }

    function renderJDList(jds, restoredJdId) {
        // Sort: active first, then inactive; within each group, most recent (by title date) first
        jds = [...jds].sort((a, b) => {
            // Primary: active > inactive
            if (a.is_active !== b.is_active) return a.is_active ? -1 : 1;
            // Secondary: parse date from title like "Senior Dev - 10-05-2026" or use deadline
            const parseDate = (jd) => {
                const fromTitle = (jd.title || "").match(/(\d{2}-\d{2}-\d{4})$/);
                if (fromTitle) return new Date(fromTitle[1].split("-").reverse().join("-"));
                if (jd.deadline) return new Date(jd.deadline);
                return new Date(0);
            };
            return parseDate(b) - parseDate(a); // most recent first
        });
        jobList.innerHTML = "";

        if (!jds.length) {
            jobList.innerHTML = `
                <div class="text-center py-8 px-4">
                    <div class="w-12 h-12 rounded-full bg-indigo-50 flex items-center
                                justify-center mx-auto mb-3">
                        <i data-lucide="briefcase" class="w-5 h-5 text-indigo-300"></i>
                    </div>
                    <p class="text-sm font-medium text-gray-500">No job posts yet</p>
                    <p class="text-xs text-gray-400 mt-1">
                        Generate and post a JD first, then come back to parse resumes.
                    </p>
                    <a href="/generate-jd"
                       class="inline-flex items-center gap-1.5 mt-3 text-xs text-indigo-600
                              font-medium hover:underline">
                        <i data-lucide="plus-circle" class="w-3.5 h-3.5"></i>
                        Create your first JD
                    </a>
                </div>`;
            if (window.lucide) lucide.createIcons();
            return;
        }

        let restoredCard = null;
        jds.forEach(jd => {
            const card = document.createElement("div");
            card.className = "job-card p-3 border border-gray-200 rounded-lg bg-gray-50 hover:shadow-md cursor-pointer transition";
            card.dataset.id = jd.jd_id;
            const activeBadge = jd.is_active
                ? `<span style="display:inline-flex;align-items:center;gap:3px;font-size:0.65rem;font-weight:600;
                              padding:1px 7px;border-radius:9999px;background:#dcfce7;color:#15803d;">
                       <span style="width:6px;height:6px;border-radius:50%;background:#16a34a;display:inline-block;"></span>
                       Active
                   </span>`
                : `<span style="display:inline-flex;align-items:center;gap:3px;font-size:0.65rem;font-weight:600;
                              padding:1px 7px;border-radius:9999px;background:#f3f4f6;color:#6b7280;">
                       <span style="width:6px;height:6px;border-radius:50%;background:#9ca3af;display:inline-block;"></span>
                       Closed
                   </span>`;
            const deadlineText = jd.deadline
                ? `<span class="text-xs text-gray-400">Deadline: ${jd.deadline}</span>`
                : "";
            card.innerHTML = `
                <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:4px;">
                    <p class="font-medium text-sm text-gray-800" style="flex:1;min-width:0;">${jd.title}</p>
                    ${activeBadge}
                </div>
                <div style="display:flex;align-items:center;gap:8px;margin-top:4px;">
                    <p class="text-xs text-gray-400">${jd.applications} application${jd.applications !== 1 ? "s" : ""}</p>
                    ${deadlineText}
                </div>`;

            card.addEventListener("click", async () => {
                document.querySelectorAll(".job-card").forEach(c =>
                    c.classList.remove("bg-indigo-50", "border-indigo-500", "shadow-md")
                );
                card.classList.add("bg-indigo-50", "border-indigo-500", "shadow-md");

                currentJdId            = jd.jd_id;
                jobTitleEl.textContent = jd.title;
                jobInfoEl.textContent  = `${jd.applications} application${jd.applications !== 1 ? "s" : ""}`;
                jobDetails.classList.remove("invisible");
                candidateSection.classList.add("hidden");
                jdDescriptionBox.classList.add("hidden");  // hide while loading

                try {
                    const jdData = await apiFetch(`/api/get_jd/${jd.jd_id}`);
                    renderJDDescription(jdData.jd);
                } catch (e) {
                    console.error("Failed to load JD details:", e);
                }
            });

            jobList.appendChild(card);
            if (restoredJdId && jd.jd_id === restoredJdId) restoredCard = card;
        });

        // Auto-restore previously selected JD
        if (restoredCard) {
            setTimeout(() => restoredCard.click(), 150);
        }
        if (window.lucide) lucide.createIcons();
    }

    loadPostedJDs();


    parseBtn.addEventListener("click", async () => {
        if (!currentJdId) {
            showToast("Please select a Job Description first.", "info");
            return;
        }

        setParseButtonLoading(true);
        candidateSection.classList.add("hidden");

        try {
            const data = await apiFetch(`/api/parse-resumes/${currentJdId}`);

            if (data.message && (!data.candidates || !data.candidates.length)) {
                candidatesContainer.innerHTML = `
                    <p class="text-sm text-gray-500">
                        No candidates found. Check if resumes have been submitted for this JD.
                    </p>`;
                candidateSection.classList.remove("hidden");
                showToast(data.message, "info");
                return;
            }

            renderCandidates(data.candidates);
            candidateSection.classList.remove("hidden");
            showToast(`Parsed ${data.candidates.length} candidate(s) successfully.`, "success");

        } catch (e) {
            console.error("Parse error:", e);
            showCandidateError(`Parsing failed: ${e.message}`);
            showToast(`Parsing failed: ${e.message}`, "error");
        } finally {
            setParseButtonLoading(false);
        }
    });


    function renderCandidates(candidates) {
        candidatesContainer.innerHTML = "";

        if (!candidates || !candidates.length) {
            candidatesContainer.innerHTML = `
                <p class="text-sm text-gray-500">
                    No candidates found. Check if resumes have been submitted for this JD.
                </p>`;
            return;
        }

        candidates.forEach(c => {
            const name       = c.name || (c.resume || "").replace(/\.(pdf|docx)$/i, "").replace(/_/g, " ");
            const matchScore = c.final_score ? Math.round(c.final_score) : 0;
            const matchStyle = getMatchStyle(matchScore);
            const skills     = Array.isArray(c.skills_found) ? c.skills_found : [];

            const contactIcons = [
                c.email        ? `<span class="flex items-center gap-1">📧 ${c.email}</span>`        : "",
                c.phone_number ? `<span class="flex items-center gap-1">📞 ${c.phone_number}</span>` : "",
                c.location     ? `<span class="flex items-center gap-1">📍 ${c.location}</span>`     : "",
            ].filter(Boolean).join("");

            const skillTags = skills.map(s =>
                `<span class="text-xs bg-indigo-100 text-indigo-700 px-2 py-0.5 rounded-md">${s}</span>`
            ).join("");

            const card = `
                <div class="candidate-card p-5 border border-gray-100 rounded-xl bg-white shadow-sm hover:shadow-md transition flex justify-between items-start gap-4">

                    <div class="flex-1 min-w-0">
                        <div class="flex items-center gap-2 flex-wrap">
                            <p class="font-semibold text-gray-900">${name}</p>
                            <span class="text-xs px-2 py-0.5 rounded-full font-medium ${matchStyle}">
                                ${matchScore}% Match
                            </span>
                        </div>

                        <p class="text-sm text-gray-600 mt-1">
                            ${c.job_title || "—"} · ${c.experience_years || 0} yrs experience
                        </p>

                        ${contactIcons
                            ? `<div class="flex flex-wrap gap-4 mt-2 text-sm text-gray-500">${contactIcons}</div>`
                            : ""}

                        ${skills.length
                            ? `<div class="mt-3">
                                   <p class="text-xs font-semibold text-gray-600 mb-1">Matched Skills</p>
                                   <div class="flex flex-wrap gap-1">${skillTags}</div>
                               </div>`
                            : ""}

                        <a href="${c.resume_url}" target="_blank"
                           class="inline-block mt-3 text-sm bg-indigo-600 hover:bg-indigo-700
                                  text-white px-3 py-1.5 rounded-md transition">
                            View Resume
                        </a>

                        <p class="mt-2 text-xs text-gray-400">
                            Semantic: ${c.semantic || 0}% ·
                            Skills: ${c.skills_score || 0}% ·
                            Experience: ${c.experience_score || 0}% ·
                            Relevance: ${c.keywords_score || 0}% ·
                            Education: ${c.education_score || 0}%
                        </p>
                    </div>

                    <div class="flex flex-col gap-2 shrink-0">
                        <button
                            class="approve-btn border border-green-500 text-green-600
                                   hover:bg-green-50 px-4 py-1.5 text-sm rounded-md transition"
                            data-name="${c.name || ''}"
                            data-email="${c.email || ''}"
                            data-jd-id="${currentJdId}"
                            data-jd-title="${jobTitleEl.textContent}"
                            data-final-score="${matchScore}"
                            data-job-title="${(c.job_title || '').replace(/"/g, '&quot;')}"
                            data-resume-file="${(c.resume || '').replace(/"/g, '&quot;')}">
                            Approve
                        </button>
                    </div>

                </div>`;

            candidatesContainer.insertAdjacentHTML("beforeend", card);
        });

        candidatesContainer.querySelectorAll(".approve-btn").forEach(btn => {
            btn.addEventListener("click", async () => {
                const name        = btn.dataset.name;
                const email       = btn.dataset.email;
                const jdId        = btn.dataset.jdId;
                const jdTitle     = btn.dataset.jdTitle;
                const finalScore  = parseFloat(btn.dataset.finalScore) || 0;
                const jobTitle    = btn.dataset.jobTitle || jdTitle;
                const resumeFile  = btn.dataset.resumeFile || "";

                if (!email) {
                    showToast("No email on file for this candidate.", "error");
                    return;
                }

                btn.disabled    = true;
                btn.textContent = "Sending...";

                try {
                    const res  = await fetch("/api/send-chat-invite", {
                        method:  "POST",
                        headers: { "Content-Type": "application/json" },
                        body:    JSON.stringify({
                            name, email,
                            jd_id:       jdId,
                            jd_title:    jdTitle,
                            final_score: finalScore,
                            job_title:   jobTitle,
                            resume_file: resumeFile,
                        }),
                    });

                    const data = await res.json();

                    if (res.status === 207) {
                        // Token created but email failed
                        btn.disabled    = false;
                        btn.textContent = "Approve";
                        showToast(`Invite created but email failed: ${data.email_error}`, "error");
                        console.error("Email error:", data.email_error);
                        return;
                    }

                    if (!res.ok || data.error) {
                        throw new Error(data.error || `Request failed (${res.status})`);
                    }

                    if (data.already_sent) {
                        btn.textContent = "Invite Sent ✓";
                        btn.className   = "px-4 py-1.5 text-sm rounded-md bg-gray-100 text-gray-400 cursor-default";
                        showToast("Invite was already sent to this candidate.", "info");
                    } else {
                        btn.textContent = "Approved ✓";
                        btn.className   = "px-4 py-1.5 text-sm rounded-md bg-green-100 text-green-700 cursor-default font-medium";
                        showToast(`Chat invite sent to ${email}`, "success");
                    }
                } catch (e) {
                    btn.disabled    = false;
                    btn.textContent = "Approve";
                    showToast(`Failed to send invite: ${e.message}`, "error");
                }
            });
        });
    }

});