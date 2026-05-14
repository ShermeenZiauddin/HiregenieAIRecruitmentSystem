document.addEventListener("DOMContentLoaded", function () {

    lucide.createIcons();

    const now = new Date();
    document.getElementById("greeting-time").textContent =
        `${now.getHours()}:${String(now.getMinutes()).padStart(2, "0")}`;

    const form     = document.getElementById("messageArea");
    const input    = document.getElementById("text");
    const chatBody = document.getElementById("chatBody");


    function nowTime() {
        const d = new Date();
        return `${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`;
    }

    function scrollBottom() {
        chatBody.scrollTop = chatBody.scrollHeight;
    }


    function createBotBubble() {
        const id   = `bot-${Date.now()}`;
        const time = nowTime();
        const html = `
        <div class="flex items-end gap-2 msg-animate" id="wrap-${id}">
            <div class="w-8 h-8 brand-gradient rounded-full flex items-center justify-center shrink-0">
                <i data-lucide="bot" class="w-4 h-4 text-white"></i>
            </div>
            <div class="max-w-lg">
                <div class="bg-white border border-gray-100 shadow-sm rounded-2xl
                            rounded-bl-sm px-4 py-3 text-sm text-gray-700 leading-relaxed
                            bot-text" id="${id}" data-time="${time}">
                    <div id="typing-${id}" class="flex items-center gap-1 py-0.5">
                        <span class="typing-dot"></span>
                        <span class="typing-dot"></span>
                        <span class="typing-dot"></span>
                    </div>
                </div>
                <p class="text-xs text-gray-400 mt-1 ml-1" id="time-${id}">${time}</p>
            </div>
        </div>`;
        chatBody.insertAdjacentHTML("beforeend", html);
        lucide.createIcons();
        scrollBottom();
        return { id, time };
    }


    function createUserBubble(text) {
        const time = nowTime();
        const html = `
        <div class="flex items-end justify-end gap-2 msg-animate">
            <div class="max-w-lg">
                <div class="brand-gradient rounded-2xl rounded-br-sm px-4 py-3
                            text-sm text-white leading-relaxed shadow-sm">
                    ${text}
                </div>
                <p class="text-xs text-gray-400 mt-1 text-right mr-1">${time}</p>
            </div>
            <div class="w-8 h-8 bg-gray-200 rounded-full flex items-center justify-center shrink-0">
                <i data-lucide="user" class="w-4 h-4 text-gray-500"></i>
            </div>
        </div>`;
        chatBody.insertAdjacentHTML("beforeend", html);
        lucide.createIcons();
        scrollBottom();
    }


    async function streamResponse(query, targetBubbleId = null) {

        const response = await fetch("/chat/stream", {
            method:  "POST",
            headers: { "Content-Type": "application/json" },
            body:    JSON.stringify({ query, token: CHAT_TOKEN }),
        });

        const reader  = response.body.getReader();
        const decoder = new TextDecoder();

        let botContainer      = targetBubbleId ? document.getElementById(targetBubbleId) : null;
        let typingDots        = targetBubbleId ? document.getElementById(`typing-${targetBubbleId}`) : null;
        let textSoFar         = "";
        let firstChunkArrived = false;

        while (true) {
            const { value, done } = await reader.read();
            if (done) break;

            const chunk = decoder.decode(value, { stream: true });
            const lines = chunk.split(/\n\n(?!\n)/g).filter(l => l.trim() !== "");

            for (const line of lines) {

                if (line.startsWith("event: hr_consent")) {
                    const msg = line.split("data: ")[1] || "";
                    showHRConsentBubble(msg);
                    return;
                }

                if (line.startsWith("data: ")) {
                    if (!botContainer) {
                        const bubble = createBotBubble();
                        botContainer = document.getElementById(bubble.id);
                        typingDots   = document.getElementById(`typing-${bubble.id}`);
                    }

                    const content = line.substring(6);
                    textSoFar += content;

                    if (!firstChunkArrived) {
                        typingDots?.remove();
                        firstChunkArrived = true;
                    }

                    botContainer.innerHTML = marked.parse(textSoFar);
                }
            }
            scrollBottom();
        }

        if (botContainer && botContainer.dataset.time) {
            const existingTime = document.getElementById(`time-${targetBubbleId}`);
            if (existingTime) existingTime.remove();

            const timeSpan       = document.createElement("p");
            timeSpan.className   = "text-xs text-gray-400 mt-1 ml-1";
            timeSpan.textContent = botContainer.dataset.time;
            botContainer.after(timeSpan);
        }
    }

    //HR Consent
    function showHRConsentBubble(message) {
        const dangling = document.querySelector(".typing-dot");
        if (dangling) dangling.closest(".msg-animate")?.remove();

        const time = nowTime();
        const html = `
        <div class="flex items-end gap-2 msg-animate">
            <div class="w-8 h-8 brand-gradient rounded-full flex items-center justify-center shrink-0">
                <i data-lucide="bot" class="w-4 h-4 text-white"></i>
            </div>
            <div class="max-w-lg">
                <div class="bg-white border border-indigo-100 shadow-sm rounded-2xl
                            rounded-bl-sm px-4 py-4 text-sm text-gray-700 leading-relaxed space-y-3">
                    <div class="flex items-center gap-2 text-indigo-700 font-semibold text-xs
                                uppercase tracking-wide">
                        <i data-lucide="mail" class="w-3.5 h-3.5"></i>
                        HR Assistance Required
                    </div>
                    <p class="text-gray-700">${message}</p>
                    <p class="text-gray-500 text-xs">Can I forward this question to HR on your behalf?</p>
                    <div>
                        <label class="block text-xs text-gray-500 mb-1">Your email (for HR to reply):</label>
                        <input type="email" id="hr-user-email"
                               class="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm
                                      focus:outline-none focus:ring-2 focus:ring-indigo-400 transition"
                               placeholder="your@email.com">
                    </div>
                    <div class="flex gap-2">
                        <button class="hr-btn flex-1 bg-indigo-600 hover:bg-indigo-700 text-white
                                       text-sm font-medium py-2 rounded-lg transition"
                                data-choice="yes">
                            Yes, send to HR
                        </button>
                        <button class="hr-btn flex-1 border border-gray-300 text-gray-600
                                       hover:bg-gray-50 text-sm font-medium py-2 rounded-lg transition"
                                data-choice="no">
                            No thanks
                        </button>
                    </div>
                </div>
                <p class="text-xs text-gray-400 mt-1 ml-1">${time}</p>
            </div>
        </div>`;

        chatBody.insertAdjacentHTML("beforeend", html);
        lucide.createIcons();
        scrollBottom();

        document.querySelectorAll(".hr-btn").forEach(btn => {
            btn.onclick = () => {
                const choice    = btn.dataset.choice;
                const userEmail = document.getElementById("hr-user-email")?.value.trim();

                if (!userEmail && choice === "yes") {
                    alert("Please enter your email before continuing.");
                    return;
                }

                btn.closest("div.flex").querySelectorAll(".hr-btn")
                   .forEach(b => b.disabled = true);

                fetch("/chat/hr-consent-reply", {
                    method:  "POST",
                    headers: { "Content-Type": "application/json" },
                    body:    JSON.stringify({
                        choice,
                        email: userEmail,
                        token: CHAT_TOKEN,
                        query: message,
                    }),
                })
                .then(res => res.json())
                .then(data => {
                    const bubble       = createBotBubble();
                    const botContainer = document.getElementById(bubble.id);
                    document.getElementById(`typing-${bubble.id}`)?.remove();
                    botContainer.innerHTML = marked.parse(data.reply);
                    const timeSpan       = document.createElement("p");
                    timeSpan.className   = "text-xs text-gray-400 mt-1 ml-1";
                    timeSpan.textContent = bubble.time;
                    botContainer.after(timeSpan);
                    scrollBottom();
                });
            };
        });
    }


    form.addEventListener("submit", (event) => {
        event.preventDefault();
        const userText = input.value.trim();
        if (!userText) return;

        createUserBubble(userText);
        input.value = "";

        const bubble = createBotBubble();
        streamResponse(userText, bubble.id);
    });

    input.addEventListener("keydown", e => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            form.dispatchEvent(new Event("submit"));
        }
    });

});