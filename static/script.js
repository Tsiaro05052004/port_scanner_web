const form = document.getElementById("scan-form");
const scanBtn = document.getElementById("scan-btn");
const stopBtn = document.getElementById("stop-btn");

const progressCard = document.getElementById("progress-card");
const progressFill = document.getElementById("progress-fill");
const progressLabel = document.getElementById("progress-label");
const progressCount = document.getElementById("progress-count");

const statusEl = document.getElementById("status");
const resultsEl = document.getElementById("results");
const resultsBody = document.getElementById("results-body");
const metaEl = document.getElementById("meta");
const noPortsEl = document.getElementById("no-ports");

const csvBtn = document.getElementById("csv-btn");
const pdfBtn = document.getElementById("pdf-btn");

let eventSource = null;
let lastScan = null;   // stocke le dernier résultat complet pour l'export

function setScanning(active) {
    scanBtn.disabled = active;
    stopBtn.classList.toggle("hidden", !active);
}

function stopScan() {
    if (eventSource) {
        eventSource.close();
        eventSource = null;
    }
    setScanning(false);
}

form.addEventListener("submit", (e) => {
    e.preventDefault();
    stopScan();

    // Construction de l'URL avec les paramètres (EventSource = requête GET)
    const params = new URLSearchParams({
        host: document.getElementById("host").value,
        port_start: document.getElementById("port_start").value,
        port_end: document.getElementById("port_end").value,
        threads: document.getElementById("threads").value,
        timeout: document.getElementById("timeout").value,
        grab: document.getElementById("grab").checked,
    });

    // Réinitialisation de l'affichage
    resultsEl.classList.add("hidden");
    noPortsEl.classList.add("hidden");
    resultsBody.innerHTML = "";
    statusEl.className = "status hidden";
    progressCard.classList.remove("hidden");
    progressFill.style.width = "0%";
    progressLabel.textContent = "Initialisation...";
    progressCount.textContent = "";
    setScanning(true);

    let openCount = 0;
    eventSource = new EventSource("/scan?" + params.toString());

    eventSource.addEventListener("start", (ev) => {
        const d = JSON.parse(ev.data);
        progressLabel.textContent = `Scan de ${d.host} (${d.ip})`;
        progressCount.textContent = `0 / ${d.total} ports`;
    });

    eventSource.addEventListener("progress", (ev) => {
        const d = JSON.parse(ev.data);
        progressFill.style.width = d.percent + "%";
        progressCount.textContent = `${d.done} / ${d.total} ports (${d.percent}%) — ${openCount} ouvert(s)`;
    });

    eventSource.addEventListener("open", (ev) => {
        const p = JSON.parse(ev.data);
        openCount++;
        // Affiche le tableau dès le premier port trouvé
        resultsEl.classList.remove("hidden");
        const row = document.createElement("tr");
        row.className = "new-row";
        row.innerHTML =
            `<td>${p.port}/TCP</td>` +
            `<td><span class="open">● OUVERT</span></td>` +
            `<td>${escapeHtml(p.service)}</td>` +
            `<td><span class="banner">${escapeHtml(p.banner) || "—"}</span></td>`;
        resultsBody.appendChild(row);
    });

    eventSource.addEventListener("done", (ev) => {
        const d = JSON.parse(ev.data);
        lastScan = d;
        progressFill.style.width = "100%";
        progressLabel.textContent = "Scan terminé ✅";
        progressCount.textContent = `${d.total} ports scannés en ${d.duration}s`;

        statusEl.className = "status";
        statusEl.textContent = `✅ ${d.open_ports.length} port(s) ouvert(s) trouvé(s) sur ${d.total} scannés en ${d.duration}s.`;

        metaEl.textContent = `${d.host} (${d.ip})`;
        if (d.open_ports.length === 0) {
            resultsEl.classList.remove("hidden");
            noPortsEl.classList.remove("hidden");
        }
        stopScan();
    });

    eventSource.addEventListener("error", (ev) => {
        // Erreur applicative (message du serveur) ou erreur de connexion SSE
        if (ev.data) {
            try {
                const d = JSON.parse(ev.data);
                statusEl.className = "status error";
                statusEl.textContent = "❌ " + d.message;
            } catch (_) {}
        } else if (eventSource && eventSource.readyState === EventSource.CLOSED) {
            // connexion fermée normalement après "done" : on ignore
        }
        progressCard.classList.add("hidden");
        stopScan();
    });
});

stopBtn.addEventListener("click", () => {
    stopScan();
    progressLabel.textContent = "Scan arrêté";
    statusEl.className = "status";
    statusEl.textContent = "⏹ Scan interrompu par l'utilisateur.";
});

// --- Export CSV / PDF ---
async function exportResults(kind) {
    if (!lastScan) return;
    try {
        const res = await fetch("/export/" + kind, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(lastScan),
        });
        if (!res.ok) throw new Error("Erreur serveur");
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        const disp = res.headers.get("Content-Disposition") || "";
        const match = disp.match(/filename="?([^"]+)"?/);
        a.download = match ? match[1] : "scan_resultats." + kind;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
    } catch (err) {
        alert("Échec de l'export " + kind.toUpperCase() + " : " + err.message);
    }
}
csvBtn.addEventListener("click", () => exportResults("csv"));
pdfBtn.addEventListener("click", () => exportResults("pdf"));

function escapeHtml(str) {
    if (!str) return "";
    return str.replace(/[&<>"']/g, (c) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[c]));
}
