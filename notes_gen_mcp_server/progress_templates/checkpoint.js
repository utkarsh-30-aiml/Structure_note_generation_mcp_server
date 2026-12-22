/**
 * Learning Progress Checkpoints Client Script.
 * 
 * Manages UI interactions, optimistic updates, and communication with the
 * authenticated GATE Tutor Progress API.
 * 
 * Standalone Behavior:
 * - Detects if running independently or if backend is unreachable.
 * - Disables persistent backend sync and alerts the user gracefully.
 */

(function () {
    const API_BASE = window.PROGRESS_API_BASE || "/api/progress";
    const PROGRESS_TOKEN = window.PROGRESS_TOKEN || "";
    let isStandalone = false;

    // Detect if we are running in standalone mode (e.g. file:/// protocol or no backend configured)
    if (window.location.protocol === "file:" || !PROGRESS_TOKEN) {
        isStandalone = true;
        const banner = document.getElementById("standalone-banner");
        if (banner) banner.style.display = "block";
    }
    function recalculateSummary() {
        const checkpoints = document.querySelectorAll(".learning-checkpoint-container");
        let total = checkpoints.length;
        let complete = 0;
        let partial = 0;
        let zero = 0;

        checkpoints.forEach(cp => {
            const activeBtn = cp.querySelector(".btn-status.active");
            const status = activeBtn ? activeBtn.getAttribute("data-status") : "zero";
            if (status === "complete") complete++;
            else if (status === "partial") partial++;
            else zero++;
        });

        const percentage = total > 0 ? ((complete / total) * 100).toFixed(1) : "0.0";

        const totalEl = document.getElementById("summary-total-subtopics");
        const completeEl = document.getElementById("summary-complete-subtopics");
        const partialEl = document.getElementById("summary-partial-subtopics");
        const zeroEl = document.getElementById("summary-zero-subtopics");
        const percentTextEl = document.getElementById("summary-percentage-text");
        const progressBarEl = document.getElementById("summary-progress-bar");

        if (totalEl) totalEl.textContent = total;
        if (completeEl) completeEl.textContent = complete;
        if (partialEl) partialEl.textContent = partial;
        if (zeroEl) zeroEl.textContent = zero;
        if (percentTextEl) percentTextEl.textContent = `${percentage}%`;
        if (progressBarEl) progressBarEl.style.width = `${percentage}%`;
    }

    async function syncProgressWithBackend(docId, subtopicId, status, revisionNote) {
        if (isStandalone) {
            console.info("[GATE Progress] Standalone mode: persistent backend update skipped.");
            return;
        }

        try {
            const response = await fetch(`${API_BASE}/documents/${encodeURIComponent(docId)}/checkpoints/${encodeURIComponent(subtopicId)}`, {
                method: "PUT",
                headers: {
                    "Content-Type": "application/json",
                    "Authorization": `Bearer ${PROGRESS_TOKEN}`,
                },
                body: JSON.stringify({
                    status: status,
                    revision_note: revisionNote || "",
                }),
            });

            if (!response.ok) {
                throw new Error(`HTTP error ${response.status}: ${response.statusText}`);
            }

            const data = await response.json();
            return data;
        } catch (err) {
            console.warn("[GATE Progress] Could not reach progress backend API:", err);
            // Show standalone banner if backend cannot be reached
            const banner = document.getElementById("standalone-banner");
            if (banner) banner.style.display = "block";
        }
    }

    function initCheckpoints() {
        const containers = document.querySelectorAll(".learning-checkpoint-container");

        containers.forEach(container => {
            const docId = container.getAttribute("data-document-id");
            const subtopicId = container.getAttribute("data-subtopic-id");
            const badge = container.querySelector(".checkpoint-badge");
            const timeEl = container.querySelector(".updated-time");
            const noteInput = container.querySelector(".revision-note-input");
            const saveNoteBtn = container.querySelector(".btn-save-note");
            const buttons = container.querySelectorAll(".btn-status");

            buttons.forEach(btn => {
                btn.addEventListener("click", async function () {
                    const newStatus = this.getAttribute("data-status");

                    // Optimistic UI update
                    buttons.forEach(b => b.classList.remove("active"));
                    this.classList.add("active");

                    if (badge) {
                        badge.className = `checkpoint-badge status-${newStatus}`;
                        badge.textContent = newStatus.toUpperCase();
                    }

                    if (timeEl) {
                        timeEl.textContent = "Just now";
                    }

                    recalculateSummary();

                    // Backend sync
                    const note = noteInput ? noteInput.value.trim() : "";
                    const result = await syncProgressWithBackend(docId, subtopicId, newStatus, note);
                    if (result && result.checkpoint && result.checkpoint.updated_at) {
                        if (timeEl) timeEl.textContent = new Date(result.checkpoint.updated_at).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
                    }
                });
            });

            if (saveNoteBtn && noteInput) {
                saveNoteBtn.addEventListener("click", async function () {
                    const activeBtn = container.querySelector(".btn-status.active");
                    const status = activeBtn ? activeBtn.getAttribute("data-status") : "zero";
                    const note = noteInput.value.trim();

                    saveNoteBtn.textContent = "Saving...";
                    const result = await syncProgressWithBackend(docId, subtopicId, status, note);
                    const saved = result && result.status === "success" && result.checkpoint;
                    saveNoteBtn.textContent = saved ? "Saved" : "Save failed";
                    setTimeout(() => { saveNoteBtn.textContent = "Save"; }, 2500);
                });
            }
        });

        recalculateSummary();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initCheckpoints);
    } else {
        initCheckpoints();
    }
})();

