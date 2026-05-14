document.addEventListener("DOMContentLoaded", () => {
    // Restore filter state
    const savedFilter = PageMemory.load("interviews", "filter");
    if (savedFilter) {
        const filterBtn = document.querySelector(`[data-filter="${savedFilter}"]`);
        if (filterBtn) setTimeout(() => filterBtn.click(), 200);
    }
    const savedSearch = PageMemory.load("interviews", "search");
    if (savedSearch) {
        const searchEl = document.getElementById("searchInput") || document.querySelector("input[type=search]");
        if (searchEl) { searchEl.value = savedSearch; }
    } lucide.createIcons(); loadAll(); });

let approvedCandidates = [];

async function loadAll() {
    try {
        const [intRes, appRes] = await Promise.all([fetch("/api/interviews"), fetch("/api/approved-candidates")]);
        const intData = await intRes.json();
        const appData = await appRes.json();
        const s = intData.summary || {};
        document.getElementById("statToday").textContent     = s.today      ?? 0;
        document.getElementById("statWeek").textContent      = s.this_week  ?? 0;
        document.getElementById("statPending").textContent   = s.pending    ?? 0;
        document.getElementById("statConducted").textContent = s.conducted  ?? 0;
        document.getElementById("statDelayed").textContent   = s.delayed    ?? 0;

        if (intData.today && intData.today.length > 0) {
            const count = intData.today.length;
            const parts = intData.today.map(i => {
                let txt = `${i.candidate_name} @ ${formatTime(i.interview_time)}`;
                if (i.meeting_link) txt += ` <a href="${i.meeting_link}" target="_blank" class="underline font-semibold">Join</a>`;
                return txt;
            });
            document.getElementById("bannerText").innerHTML =
                `📅 You have ${count} interview${count>1?"s":""} today: ${parts.join(" • ")}`;
            document.getElementById("todayBanner").classList.remove("hidden");
        }

        renderInterviews(intData.interviews || []);
        approvedCandidates = appData;
        renderApprovedCandidates(appData);
        populateCandidateDropdown(appData);
        lucide.createIcons();
    } catch (e) { console.error("Load error:", e); }
}

const STATUS_CONFIG = {
    scheduled:   { cls: "badge-scheduled",  label: "Scheduled"   },
    rescheduled: { cls: "badge-rescheduled", label: "Rescheduled" },
    conducted:   { cls: "badge-conducted",   label: "Conducted ✓" },
    delayed:     { cls: "badge-delayed",     label: "Delayed ⚠"   },
    cancelled:   { cls: "badge-cancelled",   label: "Cancelled"   },
};

function statusBadge(status) {
    const cfg = STATUS_CONFIG[status] || STATUS_CONFIG.scheduled;
    return `<span class="text-xs font-semibold px-2 py-0.5 rounded-full ${cfg.cls}">${cfg.label}</span>`;
}

function renderInterviews(interviews) {
    const el = document.getElementById("interviewList");
    if (!interviews.length) {
        el.innerHTML = `<div class="text-center py-12"><i data-lucide="calendar-x" class="w-10 h-10 text-gray-300 mx-auto mb-3"></i><p class="text-gray-400 text-sm">No interviews scheduled yet.</p><button onclick="openScheduleModal()" class="mt-3 text-indigo-600 text-sm hover:underline">Schedule your first interview →</button></div>`;
        lucide.createIcons(); return;
    }

    el.innerHTML = interviews.map(i => {
        const initials    = i.candidate_name.split(" ").map(n=>n[0]).join("").toUpperCase().slice(0,2);
        const meetingIcon = {"video":"💻","in-person":"🏢","phone":"📞"}[i.meeting_type]||"📅";
        const isConducted = i.status === "conducted";
        const isDelayed   = i.status === "delayed";

        // Meeting link chip — only for interviews not yet conducted
        const linkChip = (i.meeting_link && i.meeting_type === "video" && !isConducted)
            ? `<a href="${i.meeting_link}" target="_blank" class="inline-flex items-center gap-1 text-xs text-indigo-600 border border-indigo-200 px-2 py-0.5 rounded-full hover:bg-indigo-50 transition" title="Join Google Meet"><svg xmlns="http://www.w3.org/2000/svg" class="w-3 h-3" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22.54 6.42a2.78 2.78 0 0 0-1.94-1.95C18.88 4 12 4 12 4s-6.88 0-8.6.47A2.78 2.78 0 0 0 1.46 6.42 29 29 0 0 0 1 12a29 29 0 0 0 .46 5.58 2.78 2.78 0 0 0 1.94 1.95C5.12 20 12 20 12 20s6.88 0 8.6-.47a2.78 2.78 0 0 0 1.94-1.95A29 29 0 0 0 23 12a29 29 0 0 0-.46-5.58z"/><polygon points="9.75 15.02 15.5 12 9.75 8.98 9.75 15.02"/></svg> Join Meet</a>`
            : "";

        // ── Buttons ──
        // Questions button — hidden once interview is conducted (approve/reject takes over)
        const questionsBtn = !isConducted
            ? `<button onclick="openQuestionsModalForInterview(${i.candidate_id},'${escapeStr(i.job_title)}')" class="flex items-center gap-1 text-xs border border-purple-400 text-purple-600 px-3 py-1.5 rounded-lg hover:bg-purple-50 transition whitespace-nowrap"><i data-lucide="sparkles" class="w-3 h-3"></i> Questions</button>`
            : "";

        const conductedBtn = !isConducted
            ? `<button onclick="openConfirmDialog('conducted',${i.id})" class="flex items-center gap-1 text-xs border border-green-500 text-green-700 px-3 py-1.5 rounded-lg hover:bg-green-50 transition font-medium whitespace-nowrap"><i data-lucide="check-circle" class="w-3 h-3"></i> Mark Conducted</button>`
            : "";

        // Approve / Reject — shown only when conducted and no result yet
        const hasResult = i.interview_result && i.interview_result !== "cancelled_onboarding";
        const approveBtn = (isConducted && !hasResult)
            ? `<button onclick="setInterviewResult(${i.id},'approved')" class="flex items-center gap-1 text-xs border border-green-500 text-green-700 bg-green-50 px-3 py-1.5 rounded-lg hover:bg-green-100 transition font-semibold whitespace-nowrap"><i data-lucide="user-check" class="w-3 h-3"></i> Approve</button>`
            : "";
        const rejectBtn = (isConducted && !hasResult)
            ? `<button onclick="setInterviewResult(${i.id},'rejected')" class="flex items-center gap-1 text-xs border border-rose-400 text-rose-600 bg-rose-50 px-3 py-1.5 rounded-lg hover:bg-rose-100 transition font-semibold whitespace-nowrap"><i data-lucide="user-x" class="w-3 h-3"></i> Reject</button>`
            : "";

        // Result badge — shown after decision made
        const resultBadge = (isConducted && i.interview_result === "approved")
            ? `<span class="text-xs font-semibold px-2 py-0.5 rounded-full bg-green-100 text-green-700">✓ Approved → Onboarding</span>`
            : (isConducted && i.interview_result === "rejected")
            ? `<span class="text-xs font-semibold px-2 py-0.5 rounded-full bg-rose-100 text-rose-600">✗ Rejected</span>`
            : "";

        const reschedBtn = !isConducted
            ? `<button onclick="openRescheduleModal(${i.id})" class="flex items-center gap-1 text-xs border ${isDelayed ? "border-orange-400 text-orange-600 hover:bg-orange-50 font-semibold" : "border-gray-300 text-gray-700 hover:bg-gray-100"} px-3 py-1.5 rounded-lg transition whitespace-nowrap"><i data-lucide="calendar-check" class="w-3 h-3"></i> Reschedule</button>`
            : "";

        const cancelBtn = !isConducted
            ? `<button onclick="openConfirmDialog('cancel',${i.id})" class="flex items-center gap-1 text-xs border border-red-300 text-red-500 px-3 py-1.5 rounded-lg hover:bg-red-50 transition whitespace-nowrap">Cancel</button>`
            : "";

        const cardBg = (isConducted && i.interview_result === "approved") ? "bg-green-50"
                     : (isConducted && i.interview_result === "rejected")  ? "bg-rose-50/40"
                     : isConducted ? "bg-green-50/40"
                     : isDelayed   ? "bg-red-50/40"
                     : "hover:bg-gray-50";

        const avatarBg = (isConducted && i.interview_result === "approved") ? "bg-green-500"
                       : (isConducted && i.interview_result === "rejected")  ? "bg-rose-400"
                       : isConducted ? "bg-green-500"
                       : isDelayed   ? "bg-red-400"
                       : "bg-indigo-500";

        return `<div class="flex flex-col sm:flex-row sm:items-start justify-between gap-4 border-t border-gray-100 py-4 px-2 rounded-lg ${cardBg} transition">
            <div class="flex items-start gap-4 min-w-0">
                <div class="w-11 h-11 rounded-full ${avatarBg} text-white flex items-center justify-center font-bold text-sm shrink-0">${initials}</div>
                <div class="min-w-0">
                    <div class="flex items-center gap-2 flex-wrap">
                        <h3 class="font-semibold text-gray-800 text-sm">${i.candidate_name}</h3>
                        ${statusBadge(i.status)}
                        ${resultBadge}
                        ${i.email_sent ? `<span class="text-xs text-green-600">✉ Invited</span>` : ""}
                        ${linkChip}
                    </div>
                    <p class="text-xs text-gray-500">${i.job_title||"—"}</p>
                    <div class="flex flex-wrap items-center gap-3 text-xs text-gray-500 mt-1">
                        <span>📅 ${i.interview_date}</span>
                        <span>🕐 ${formatTime(i.interview_time)}</span>
                        <span>${meetingIcon} ${capitalize(i.meeting_type)}</span>
                    </div>
                    <p class="text-xs text-gray-400 mt-0.5">Interviewer: <span class="text-indigo-600 font-medium">${i.interviewer_name||"—"}</span></p>
                    ${isDelayed ? `<p class="text-xs text-red-500 font-medium mt-0.5">⚠ Interview date has passed — please reschedule</p>` : ""}
                    ${(isConducted && !hasResult) ? `<p class="text-xs text-amber-600 font-medium mt-1">👆 Please approve or reject this candidate</p>` : ""}
                </div>
            </div>
            <div class="flex flex-wrap items-center gap-2 shrink-0">
                ${questionsBtn}${conductedBtn}${approveBtn}${rejectBtn}${reschedBtn}${cancelBtn}
            </div>
        </div>`;
    }).join("");
    lucide.createIcons();
}

function renderApprovedCandidates(candidates) {
    const el = document.getElementById("approvedList");
    if (!candidates.length) { el.innerHTML=`<p class="text-xs text-gray-400 text-center py-6">No candidates awaiting scheduling.<br>Approve candidates from the Parse Resume page.</p>`; return; }
    el.innerHTML = candidates.map(c => {
        const initials = c.candidate_name.split(" ").map(n=>n[0]).join("").toUpperCase().slice(0,2);
        const statusColor = c.interview_status==="cancelled"?"text-red-600 bg-red-50":"text-gray-500 bg-gray-100";
        const statusLabel = c.interview_status==="cancelled"?"Cancelled":"Not scheduled";
        return `<div class="flex items-center justify-between p-3 rounded-lg border border-gray-100 hover:border-indigo-200 hover:bg-indigo-50 transition cursor-pointer" onclick="openScheduleModalForCandidate(${c.id})">
            <div class="flex items-center gap-2">
                <div class="w-8 h-8 rounded-full bg-indigo-500 text-white flex items-center justify-center font-bold text-xs shrink-0 select-none">${initials}</div>
                <div>
                    <p class="text-sm font-medium text-gray-800 leading-tight">${c.candidate_name}</p>
                    <p class="text-xs text-gray-500">${c.job_title||"—"}</p>
                    <span class="text-xs px-1.5 py-0.5 rounded-full font-medium ${statusColor}">${statusLabel}</span>
                </div>
            </div>
            <i data-lucide="chevron-right" class="w-4 h-4 text-gray-400 shrink-0"></i>
        </div>`;
    }).join("");
    lucide.createIcons();
}

function populateCandidateDropdown(candidates) {
    const sel = document.getElementById("schedCandidateId");
    sel.innerHTML = `<option value="">— Select a candidate —</option>`;
    const eligible = candidates.filter(c =>
        c.interview_status === "not_scheduled" || c.interview_status === "cancelled"
    );
    eligible.forEach(c => {
        const opt = document.createElement("option");
        opt.value = c.id; opt.dataset.jdId = c.jd_id;
        opt.textContent = `${c.candidate_name} — ${c.job_title||"N/A"}`;
        sel.appendChild(opt);
    });
}

let _pendingAction = null;

function openConfirmDialog(type, interviewId) {
    _pendingAction = { type, interviewId };
    const cfg = {
        conducted: {
            icon: "check-circle-2",
            iconColor: "text-green-500",
            iconBg: "bg-green-50",
            title: "Mark as Conducted?",
            body: "This will mark the interview as successfully completed. This action cannot be undone.",
            confirmText: "Yes, Mark Conducted",
            confirmClass: "bg-green-600 hover:bg-green-700 text-white",
        },
        cancel: {
            icon: "x-circle",
            iconColor: "text-red-500",
            iconBg: "bg-red-50",
            title: "Cancel Interview?",
            body: "Are you sure you want to cancel this interview? This action cannot be undone.",
            confirmText: "Yes, Cancel Interview",
            confirmClass: "bg-red-600 hover:bg-red-700 text-white",
        },
    }[type];

    document.getElementById("confirmIcon").className      = `w-6 h-6 ${cfg.iconColor}`;
    document.getElementById("confirmIcon").setAttribute("data-lucide", cfg.icon);
    document.getElementById("confirmIconWrap").className  = `w-12 h-12 rounded-full flex items-center justify-center ${cfg.iconBg}`;
    document.getElementById("confirmTitle").textContent   = cfg.title;
    document.getElementById("confirmBody").textContent    = cfg.body;
    document.getElementById("confirmOkBtn").textContent   = cfg.confirmText;
    document.getElementById("confirmOkBtn").className     = `flex-1 px-4 py-2 text-sm font-medium rounded-lg transition ${cfg.confirmClass}`;
    document.getElementById("confirmDialog").classList.remove("hidden");
    lucide.createIcons();
}

function closeConfirmDialog() {
    document.getElementById("confirmDialog").classList.add("hidden");
    _pendingAction = null;
}

async function confirmDialogOk() {
    if (!_pendingAction) return;
    const { type, interviewId } = _pendingAction;
    const action = _pendingAction;
    closeConfirmDialog();
    if (type === "conducted") {
        await _doMarkConducted(interviewId);
    } else if (type === "cancel") {
        await _doCancelInterview(interviewId);
    } else if (type === "result") {
        await _doSetInterviewResult(action.interviewId, action.result);
    }
}

function showFieldError(inputId, errorId) {
    document.getElementById(inputId)?.classList.add("input-error");
    const e = document.getElementById(errorId); if(e){e.classList.add("show"); lucide.createIcons();}
}
function clearFieldError(inputId, errorId) {
    document.getElementById(inputId)?.classList.remove("input-error");
    document.getElementById(errorId)?.classList.remove("show");
}
function clearAllScheduleErrors() {
    clearFieldError("schedCandidateId","err-candidate");
    clearFieldError("schedDate","err-date");
    clearFieldError("schedTime","err-time");
    document.getElementById("conflictWarning").classList.add("hidden");
}
function clearAllReschedErrors() {
    clearFieldError("reschedDate","err-resched-date");
    clearFieldError("reschedTime","err-resched-time");
    document.getElementById("reschedConflict").classList.add("hidden");
}

["schedCandidateId","schedDate","schedTime"].forEach((id,i)=>{
    const errIds=["err-candidate","err-date","err-time"];
    document.getElementById(id)?.addEventListener("change",()=>clearFieldError(id,errIds[i]));
});
["reschedDate","reschedTime"].forEach((id,i)=>{
    const errIds=["err-resched-date","err-resched-time"];
    document.getElementById(id)?.addEventListener("change",()=>clearFieldError(id,errIds[i]));
});

// ── Schedule modal ────────────────────────────────────────────
function openScheduleModal() {
    clearAllScheduleErrors();
    document.getElementById("scheduleModal").classList.remove("hidden");
    document.getElementById("schedDate").min = new Date().toISOString().split("T")[0];
    lucide.createIcons();
}
function openScheduleModalForCandidate(candidateId) { openScheduleModal(); document.getElementById("schedCandidateId").value=candidateId; }
function closeScheduleModal() {
    document.getElementById("scheduleModal").classList.add("hidden");
    ["schedCandidateId","schedDate","schedTime","schedNotes"].forEach(id=>{ const el=document.getElementById(id); if(el)el.value=""; });
    clearAllScheduleErrors();
}

async function submitSchedule() {
    const candidateId = document.getElementById("schedCandidateId").value;
    const date        = document.getElementById("schedDate").value;
    const time        = document.getElementById("schedTime").value;
    const type        = document.getElementById("schedType").value;
    const notes       = document.getElementById("schedNotes").value;
    let hasError = false;
    if(!candidateId){showFieldError("schedCandidateId","err-candidate");hasError=true;}
    if(!date){showFieldError("schedDate","err-date");hasError=true;}
    if(!time){showFieldError("schedTime","err-time");hasError=true;}
    if(hasError)return;
    const sel  = document.getElementById("schedCandidateId");
    const jdId = sel.options[sel.selectedIndex]?.dataset?.jdId||"";
    const btn  = document.getElementById("schedSubmitBtn");
    btn.disabled=true; btn.innerHTML=`<i data-lucide="loader" class="w-4 h-4 animate-spin"></i> Scheduling...`; lucide.createIcons();
    document.getElementById("conflictWarning").classList.add("hidden");
    try {
        const res  = await fetch("/api/schedule-interview",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({candidate_id:parseInt(candidateId),jd_id:jdId,interview_date:date,interview_time:time,meeting_type:type,notes})});
        const data = await res.json();
        if(res.status===409){
            const w=document.getElementById("conflictWarning");
            document.getElementById("conflictText").textContent=data.error;
            w.classList.remove("hidden"); w.classList.add("flex"); lucide.createIcons(); return;
        }
        if(data.error){showToast("Error: "+data.error,"red");return;}
        closeScheduleModal();
        let msg = data.email_status==="sent" ? "✅ Interview scheduled & invite sent!" : "✅ Interview scheduled! (Email failed)";
        if (data.meeting_link && type === "video") msg += " 📹 Meet link created.";
        showToast(msg, data.email_status==="sent"?"green":"yellow");
        loadAll();
    } catch(e){showToast("Error: "+e.message,"red");}
    finally{btn.disabled=false;btn.innerHTML=`<i data-lucide="send" class="w-4 h-4"></i> Schedule & Send Invite`;lucide.createIcons();}
}

// ── Reschedule modal ──────────────────────────────────────────
function openRescheduleModal(interviewId) {
    clearAllReschedErrors();
    document.getElementById("reschedInterviewId").value=interviewId;
    document.getElementById("rescheduleModal").classList.remove("hidden");
    document.getElementById("reschedDate").min=new Date().toISOString().split("T")[0];
    lucide.createIcons();
}
function closeRescheduleModal() {
    document.getElementById("rescheduleModal").classList.add("hidden");
    document.getElementById("reschedDate").value="";
    document.getElementById("reschedTime").value="";
    clearAllReschedErrors();
}

async function submitReschedule() {
    const id   = document.getElementById("reschedInterviewId").value;
    const date = document.getElementById("reschedDate").value;
    const time = document.getElementById("reschedTime").value;
    const type = document.getElementById("reschedType").value;
    let hasError=false;
    if(!date){showFieldError("reschedDate","err-resched-date");hasError=true;}
    if(!time){showFieldError("reschedTime","err-resched-time");hasError=true;}
    if(hasError)return;
    clearAllReschedErrors();
    const btn = document.getElementById("reschedSubmitBtn");
    btn.disabled=true; btn.innerHTML=`<i data-lucide="loader" class="w-4 h-4 animate-spin"></i> Saving...`; lucide.createIcons();
    const res  = await fetch(`/api/reschedule-interview/${id}`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({interview_date:date,interview_time:time,meeting_type:type})});
    const data = await res.json();
    btn.disabled=false; btn.innerHTML=`<i data-lucide="calendar-check" class="w-4 h-4"></i> Save & Resend Invite`; lucide.createIcons();
    if(res.status===409){
        const w=document.getElementById("reschedConflict");
        document.getElementById("reschedConflictText").textContent=data.error;
        w.classList.remove("hidden"); w.classList.add("flex"); lucide.createIcons(); return;
    }
    if(data.error){showToast("Error: "+data.error,"red");return;}
    closeRescheduleModal();
    let msg = "✅ Interview rescheduled!";
    if (data.email_status === "sent") msg += " Updated invite sent to candidate.";
    if (data.meeting_link && type === "video") msg += " 📹 New Meet link created.";
    showToast(msg,"green");
    loadAll();
}

async function _doMarkConducted(interviewId) {
    const res  = await fetch(`/api/mark-conducted/${interviewId}`,{method:"POST"});
    const data = await res.json();
    if(data.error){showToast("Error: "+data.error,"red");return;}
    showToast("✅ Interview marked as conducted!","green");
    loadAll();
}

async function _doCancelInterview(interviewId) {
    const res  = await fetch(`/api/cancel-interview/${interviewId}`,{method:"POST"});
    const data = await res.json();
    if(data.error){showToast("Error: "+data.error,"red");return;}
    showToast("Interview cancelled.","red"); loadAll();
}

function openQuestionsModalForInterview(candidateId,jobTitle){openQuestionsModal(jobTitle);}
function openQuestionsModal(defaultTitle=""){
    document.getElementById("questionsModal").classList.remove("hidden");
    document.getElementById("questionsList").innerHTML=`<p class="text-sm text-gray-400 text-center py-8">Select a position above to generate questions.</p>`;
    const positions=[defaultTitle||"Software Engineer","Frontend Developer","Backend Developer","Full Stack Developer","Data Scientist","Product Manager"].filter((v,i,a)=>v&&a.indexOf(v)===i).slice(0,6);
    document.getElementById("positionBtns").innerHTML=positions.map(p=>`<button onclick="generateQuestions('${escapeStr(p)}')" class="px-3 py-1.5 text-xs font-medium border border-indigo-300 text-indigo-600 rounded-full hover:bg-indigo-50 transition">${p}</button>`).join("");
    document.getElementById("customPosition").value=defaultTitle;
    lucide.createIcons();
}
function closeQuestionsModal(){document.getElementById("questionsModal").classList.add("hidden");}

async function generateQuestions(position){
    if(!position||!position.trim()){showToast("Please enter a position.","red");return;}
    const el=document.getElementById("questionsList");
    el.innerHTML=`<div class="flex items-center justify-center gap-3 py-10 text-indigo-600"><i data-lucide="loader" class="w-5 h-5 animate-spin"></i><span class="text-sm">Generating for <strong>${position}</strong>...</span></div>`;
    lucide.createIcons();
    try {
        const res  = await fetch("/api/interview-questions",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({job_title:position})});
        const data = await res.json();
        if(data.error){el.innerHTML=`<p class="text-red-500 text-sm p-4">${data.error}</p>`;return;}
        el.innerHTML=`<p class="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">${data.questions.length} Questions — ${data.job_title}</p>`+
            data.questions.map((q,i)=>`<div class="question-card flex gap-3 p-3 border border-gray-200 rounded-lg mb-2"><span class="shrink-0 w-6 h-6 bg-indigo-100 text-indigo-600 rounded-full flex items-center justify-center text-xs font-bold">${i+1}</span><p class="text-sm text-gray-700 leading-relaxed">${q}</p></div>`).join("");
    } catch(e){el.innerHTML=`<p class="text-red-500 text-sm p-4">Error: ${e.message}</p>`;}
}

async function setInterviewResult(interviewId, result) {
    const cfg = result === "approved" ? {
        icon: "user-check", iconColor: "text-green-500", iconBg: "bg-green-50",
        title: "Approve Candidate?",
        body: "This candidate will be moved to the Onboarding page. You can undo this from the Onboarding section.",
        confirmText: "Yes, Approve & Send to Onboarding",
        confirmClass: "flex-1 px-4 py-2 text-sm font-medium rounded-lg transition bg-green-600 hover:bg-green-700 text-white",
    } : {
        icon: "user-x", iconColor: "text-rose-500", iconBg: "bg-rose-50",
        title: "Reject Candidate?",
        body: "This candidate will be marked as rejected. This action can be revisited by HR.",
        confirmText: "Yes, Reject Candidate",
        confirmClass: "flex-1 px-4 py-2 text-sm font-medium rounded-lg transition bg-red-600 hover:bg-red-700 text-white",
    };

    _pendingAction = { type: "result", interviewId, result };
    document.getElementById("confirmIcon").className = `w-6 h-6 ${cfg.iconColor}`;
    document.getElementById("confirmIcon").setAttribute("data-lucide", cfg.icon);
    document.getElementById("confirmIconWrap").className = `w-12 h-12 rounded-full flex items-center justify-center ${cfg.iconBg}`;
    document.getElementById("confirmTitle").textContent = cfg.title;
    document.getElementById("confirmBody").textContent = cfg.body;
    document.getElementById("confirmOkBtn").textContent = cfg.confirmText;
    document.getElementById("confirmOkBtn").className = cfg.confirmClass;
    document.getElementById("confirmDialog").classList.remove("hidden");
    lucide.createIcons();
}

async function _doSetInterviewResult(interviewId, result) {
    const res  = await fetch(`/api/interview-result/${interviewId}`, {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({ result })
    });
    const data = await res.json();
    if (data.error) { showToast("Error: " + data.error, "red"); return; }
    if (result === "approved") {
        showToast("✅ Candidate approved and moved to Onboarding!", "green");
    } else {
        showToast("Candidate marked as rejected.", "red");
    }
    loadAll();
}

function capitalize(str){return str?str.charAt(0).toUpperCase()+str.slice(1):"";}
function escapeStr(str){return(str||"").replace(/'/g,"\\'").replace(/"/g,"&quot;");}
function formatTime(t){if(!t)return"—";const[h,m]=t.split(":");const hr=parseInt(h);return`${hr%12||12}:${m} ${hr>=12?"PM":"AM"}`;}
function showToast(message,color="green"){
    const colors={green:"bg-green-600",red:"bg-red-500",yellow:"bg-yellow-500"};
    const toast=document.createElement("div");
    toast.className=`fixed bottom-5 right-5 z-50 text-white text-sm font-medium px-5 py-3 rounded-xl shadow-lg ${colors[color]||colors.green}`;
    toast.textContent=message; document.body.appendChild(toast); setTimeout(()=>toast.remove(),3500);
}