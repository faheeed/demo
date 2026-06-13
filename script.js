const chatMessages = document.getElementById("chatMessages");
const chatForm = document.getElementById("chatForm");
const messageInput = document.getElementById("messageInput");
const historyList = document.getElementById("historyList");
const newChatButton = document.getElementById("newChat");
const clearHistoryButton = document.getElementById("clearHistory");
const featureTabs = document.querySelectorAll(".feature-tab");
const featurePanels = document.querySelectorAll(".feature-panel");
const districtSelect = document.getElementById("districtSelect");
const hospitalResults = document.getElementById("hospitalResults");
const medicineForm = document.getElementById("medicineForm");
const medicineInput = document.getElementById("medicineInput");
const medicineResults = document.getElementById("medicineResults");

let currentChat = {
    id: crypto.randomUUID(),
    title: "নতুন চ্যাট",
    messages: []
};
let pendingFollowUp = null;

function loadHistory() {
    return JSON.parse(localStorage.getItem("medical_ai_history") || "[]");
}

function saveHistoryItem() {
    const history = loadHistory().filter(item => item.id !== currentChat.id);
    if (currentChat.messages.length > 0) {
        history.unshift(currentChat);
    }
    localStorage.setItem("medical_ai_history", JSON.stringify(history.slice(0, 20)));
    renderHistory();
}

function renderHistory() {
    const history = loadHistory();
    historyList.innerHTML = "";

    if (history.length === 0) {
        const empty = document.createElement("div");
        empty.className = "empty-state";
        empty.textContent = "এখনও কোনো ইতিহাস নেই";
        historyList.appendChild(empty);
        return;
    }

    history.forEach(item => {
        const row = document.createElement("div");
        row.className = "history-row";

        const button = document.createElement("button");
        button.className = "history-item";
        button.textContent = item.title;
        button.addEventListener("click", () => openHistoryItem(item.id));

        const deleteButton = document.createElement("button");
        deleteButton.className = "history-delete";
        deleteButton.type = "button";
        deleteButton.setAttribute("aria-label", `Delete ${item.title}`);
        deleteButton.textContent = "×";
        deleteButton.addEventListener("click", event => {
            event.stopPropagation();
            deleteHistoryItem(item.id);
        });

        row.appendChild(button);
        row.appendChild(deleteButton);
        historyList.appendChild(row);
    });
}

function openHistoryItem(id) {
    const item = loadHistory().find(chat => chat.id === id);
    if (!item) return;
    currentChat = item;
    chatMessages.innerHTML = "";
    item.messages.forEach(message => appendMessage(message.role, message.html, true));
    scrollToBottom();
}

function deleteHistoryItem(id) {
    const history = loadHistory().filter(item => item.id !== id);
    localStorage.setItem("medical_ai_history", JSON.stringify(history));
    if (currentChat.id === id) {
        resetChat();
    }
    renderHistory();
}

function clearHistory() {
    const hasHistory = loadHistory().length > 0;
    if (!hasHistory) return;
    if (!confirm("সব চ্যাট ইতিহাস মুছে ফেলবেন?")) return;
    localStorage.removeItem("medical_ai_history");
    resetChat();
    renderHistory();
}

function resetChat() {
    pendingFollowUp = null;
    currentChat = {
        id: crypto.randomUUID(),
        title: "নতুন চ্যাট",
        messages: []
    };
    chatMessages.innerHTML = `
        <article class="message bot">
            <div class="avatar">AI</div>
            <div class="bubble">
                <p>স্বাগতম। আপনার লক্ষণ লিখুন, যেমন: “আমার জ্বর, কাশি ও গলা ব্যথা আছে” অথবা “fever, cough and headache”.</p>
            </div>
        </article>
    `;
}

function escapeHtml(text) {
    return String(text)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
}

function appendMessage(role, html, skipSave = false) {
    const article = document.createElement("article");
    article.className = `message ${role}`;
    article.innerHTML = `
        <div class="avatar">${role === "user" ? "আপনি" : "AI"}</div>
        <div class="bubble">${html}</div>
    `;
    chatMessages.appendChild(article);

    if (!skipSave) {
        currentChat.messages.push({ role, html });
        saveHistoryItem();
    }

    scrollToBottom();
    return article;
}

function showTyping() {
    return appendMessage(
        "bot",
        `<div class="typing" aria-label="Typing"><span></span><span></span><span></span></div>`,
        true
    );
}

function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function renderPrediction(data) {
    const extracted = data.extracted_symptoms_bn?.length
        ? data.extracted_symptoms_bn.map(symptom => `<span class="chip">${escapeHtml(symptom)}</span>`).join("")
        : `<span class="chip">কোনো পরিচিত লক্ষণ পাওয়া যায়নি</span>`;

    let html = `
        <p><strong>শনাক্ত লক্ষণ:</strong></p>
        <div class="chips">${extracted}</div>
    `;

    if (!data.results || data.results.length === 0) {
        html += `
            <div class="result-card warning">
                <p>দুঃখিত, আপনার লেখা থেকে dataset-এর পরিচিত লক্ষণের সাথে পর্যাপ্ত মিল পাওয়া যায়নি। আরও নির্দিষ্ট করে লিখুন, যেমন জ্বর, কাশি, পেট ব্যথা, বমি, শ্বাসকষ্ট।</p>
            </div>
            <p>${escapeHtml(data.disclaimer)}</p>
        `;
        return html;
    }

    data.results.forEach((result, index) => {
        const matched = result.matched_symptoms_bn
            .map(symptom => `<span class="chip">${escapeHtml(symptom)}</span>`)
            .join("");
        const steps = result.next_steps.map(step => `<li>${escapeHtml(step)}</li>`).join("");
        const firstAid = result.first_aid.map(step => `<li>${escapeHtml(step)}</li>`).join("");
        const warnings = result.emergency_warning_signs.map(sign => `<li>${escapeHtml(sign)}</li>`).join("");

        html += `
            <section class="result-card">
                <div class="result-header">
                    <h3>${index + 1}. ${escapeHtml(result.disease_bn)} <span class="muted">(${escapeHtml(result.disease_en)})</span></h3>
                    <span class="confidence">${result.confidence}%</span>
                </div>
                <p>${escapeHtml(result.description)}</p>
                <div class="meta-label">মিল পাওয়া লক্ষণ</div>
                <div class="chips">${matched}</div>
                <div class="meta-label">Recommended next steps</div>
                <ul>${steps}</ul>
                <div class="meta-label">First aid kit / এখন যা অনুসরণ করবেন</div>
                <ul>${firstAid}</ul>
            </section>
            <section class="result-card warning">
                <div class="meta-label">Emergency warning signs</div>
                <ul>${warnings}</ul>
            </section>
        `;
    });

    html += `<p>${escapeHtml(data.disclaimer)}</p>`;
    return html;
}

function renderFollowUp(data) {
    const extracted = data.extracted_symptoms_bn?.length
        ? data.extracted_symptoms_bn.map(symptom => `<span class="chip">${escapeHtml(symptom)}</span>`).join("")
        : `<span class="chip">আরও তথ্য প্রয়োজন</span>`;
    const questions = data.questions
        .map((question, index) => `
            <button type="button" class="question-chip" data-question="${escapeHtml(question)}">
                <span>${index + 1}</span>
                ${escapeHtml(question)}
            </button>
        `)
        .join("");
    const quickAnswers = (data.suggested_answers || [])
        .map(answer => `
            <button type="button" class="answer-chip" data-answer="${escapeHtml(answer)}">
                ${escapeHtml(answer)}
            </button>
        `)
        .join("");

    return `
        <p>${escapeHtml(data.message)}</p>
        <div class="meta-label">এখন পর্যন্ত শনাক্ত লক্ষণ</div>
        <div class="chips">${extracted}</div>
        <div class="result-card">
            <div class="meta-label">দয়া করে উত্তর দিন</div>
            <div class="follow-up-chips">${questions}</div>
            ${quickAnswers ? `
                <div class="meta-label">Quick answer chips</div>
                <div class="quick-answer-bar">${quickAnswers}</div>
            ` : ""}
        </div>
        <p>আপনি একসাথে উত্তর দিতে পারেন, যেমন: “৩ দিন ধরে জ্বর, র‍্যাশ নেই, কাশি আছে, শ্বাসকষ্ট নেই।”</p>
    `;
}

function resizeInput() {
    messageInput.style.height = "auto";
    messageInput.style.height = `${Math.min(messageInput.scrollHeight, 150)}px`;
}

function appendComposerText(text) {
    const current = messageInput.value.trim();
    messageInput.value = current ? `${current}\n${text}` : text;
    resizeInput();
    messageInput.focus();
}

function switchFeature(targetId) {
    featureTabs.forEach(tab => {
        tab.classList.toggle("active", tab.dataset.featureTarget === targetId);
    });
    featurePanels.forEach(panel => {
        panel.classList.toggle("is-active", panel.id === targetId);
    });
}

function renderHospitalCard(title, items) {
    const cards = items.map(item => `
        <div class="directory-section">
            <h3>${escapeHtml(item.name)}</h3>
            <p class="directory-meta"><strong>Type:</strong> ${escapeHtml(item.type || title)}</p>
            <p class="directory-meta"><strong>Location:</strong> ${escapeHtml(item.location || "")}</p>
            <p class="directory-meta"><strong>Phone:</strong> ${escapeHtml(item.phone || "999 / 16263")}</p>
            <p class="directory-meta">${escapeHtml(item.note || "")}</p>
            ${item.map_url ? `<a class="map-link" href="${escapeHtml(item.map_url)}" target="_blank" rel="noopener noreferrer">Open Google Maps</a>` : ""}
        </div>
    `).join("");

    return `
        <section>
            <div class="meta-label">${escapeHtml(title)}</div>
            ${cards}
        </section>
    `;
}

function renderSupportNumbers(numbers) {
    return numbers.map(item => `
        <span class="chip">${escapeHtml(item.label)}: ${escapeHtml(item.phone)}</span>
    `).join("");
}

async function loadDistricts() {
    if (!districtSelect) return;
    try {
        const response = await fetch("/api/hospitals");
        const data = await response.json();
        districtSelect.innerHTML = data.districts
            .map(district => `<option value="${escapeHtml(district.district)}">${escapeHtml(district.district)} - ${escapeHtml(district.division)}</option>`)
            .join("");
        await loadHospitalDistrict(districtSelect.value);
    } catch (error) {
        hospitalResults.innerHTML = `<div class="directory-section warning">Hospital data loading failed.</div>`;
    }
}

async function loadHospitalDistrict(district) {
    if (!district) return;
    const response = await fetch(`/api/hospitals?district=${encodeURIComponent(district)}`);
    const data = await response.json();
    if (!response.ok) {
        hospitalResults.innerHTML = `<div class="directory-section warning">${escapeHtml(data.error || "District not found.")}</div>`;
        return;
    }

    hospitalResults.innerHTML = `
        <div class="chips">${renderSupportNumbers(data.support_numbers || [])}</div>
        ${renderHospitalCard("Government medical", data.government || [])}
        ${renderHospitalCard("Private medical", data.private || [])}
        <p class="directory-meta">${escapeHtml(data.disclaimer || "")}</p>
    `;
}

function renderMedicineResults(data) {
    if (!data.results || data.results.length === 0) {
        medicineResults.innerHTML = `<div class="medicine-card warning">No medicine found. Try generic names like Paracetamol, Omeprazole, Metformin, Azithromycin.</div>`;
        return;
    }

    medicineResults.innerHTML = `
        <p class="directory-meta">${escapeHtml(data.disclaimer || "")}</p>
        ${data.results.map(item => `
            <article class="medicine-card">
                <h3>${escapeHtml(item.name)}</h3>
                <span class="badge ${item.prescription_required ? "rx" : "otc"}">${item.prescription_required ? "Prescription required" : "Common OTC / verify label"}</span>
                <p class="directory-meta"><strong>Category:</strong> ${escapeHtml(item.category)}</p>
                <p>${escapeHtml(item.description)}</p>
                ${item.aliases?.length ? `<p class="directory-meta"><strong>Known names:</strong> ${item.aliases.map(escapeHtml).join(", ")}</p>` : ""}
                <div class="meta-label">Common uses</div>
                <ul>${item.common_uses.map(use => `<li>${escapeHtml(use)}</li>`).join("")}</ul>
                <div class="meta-label">Safety notes</div>
                <ul>${item.safety_notes.map(note => `<li>${escapeHtml(note)}</li>`).join("")}</ul>
            </article>
        `).join("")}
    `;
}

async function searchMedicine(query = "") {
    try {
        const response = await fetch(`/api/medicines?q=${encodeURIComponent(query)}`);
        const data = await response.json();
        renderMedicineResults(data);
    } catch (error) {
        medicineResults.innerHTML = `<div class="medicine-card warning">Medicine guide loading failed.</div>`;
    }
}

chatMessages.addEventListener("click", event => {
    const questionChip = event.target.closest(".question-chip");
    if (questionChip) {
        appendComposerText(`${questionChip.dataset.question} `);
        return;
    }

    const answerChip = event.target.closest(".answer-chip");
    if (answerChip) {
        appendComposerText(answerChip.dataset.answer);
    }
});

async function sendMessage(message) {
    const userHtml = `<p>${escapeHtml(message)}</p>`;
    appendMessage("user", userHtml);

    if (currentChat.title === "নতুন চ্যাট") {
        currentChat.title = message.slice(0, 42);
    }

    const typing = showTyping();

    try {
        const response = await fetch("/api/predict", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                message,
                context: pendingFollowUp?.context || "",
                ready_for_prediction: Boolean(pendingFollowUp)
            })
        });

        const data = await response.json();
        typing.remove();

        if (!response.ok) {
            appendMessage("bot", `<p>${escapeHtml(data.error || "Something went wrong.")}</p>`);
            return;
        }

        if (data.needs_follow_up) {
            pendingFollowUp = { context: data.context_text };
            appendMessage("bot", renderFollowUp(data));
            return;
        }

        pendingFollowUp = null;
        appendMessage("bot", renderPrediction(data));
    } catch (error) {
        typing.remove();
        appendMessage("bot", "<p>Local server response পাওয়া যায়নি। Flask server চলছে কিনা দেখুন।</p>");
    }
}

chatForm.addEventListener("submit", event => {
    event.preventDefault();
    const message = messageInput.value.trim();
    if (!message) return;
    messageInput.value = "";
    messageInput.style.height = "auto";
    sendMessage(message);
});

messageInput.addEventListener("input", () => {
    resizeInput();
});

messageInput.addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        chatForm.requestSubmit();
    }
});

newChatButton.addEventListener("click", resetChat);
clearHistoryButton.addEventListener("click", clearHistory);

featureTabs.forEach(tab => {
    tab.addEventListener("click", () => switchFeature(tab.dataset.featureTarget));
});

districtSelect?.addEventListener("change", () => loadHospitalDistrict(districtSelect.value));

medicineForm?.addEventListener("submit", event => {
    event.preventDefault();
    searchMedicine(medicineInput.value.trim());
});

renderHistory();
loadDistricts();
searchMedicine();
