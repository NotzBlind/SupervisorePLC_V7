/* ============================================================
   LOG (Audit + Preventiva)
   ============================================================ */
let logMode = "audit"; // audit | prev
let logOffset = 0;
let prevLogOffset = 0;
const logLimit = 200;

function fmtLogTs(ts) {
	if (!ts) return "";
	const s = String(ts).trim();
	// SQLite datetime('now') returns UTC like "YYYY-MM-DD HH:MM:SS"
	// Interpret it as UTC and render in browser local time (Europe/Rome, etc.)
	let d = null;
	if (s.includes("T")) {
		d = new Date(s);
	} else if (s.includes(" ")) {
		d = new Date(s.replace(" ", "T") + "Z");
	} else {
		d = new Date(s);
	}
	if (!d || isNaN(d.getTime())) return s;
	return d.toLocaleString();
}

function logStatus(msg, ok = true) {
	const el = document.getElementById("log_status");
	el.textContent = msg;
	el.style.color = ok ? "var(--ok)" : "var(--ko)";
}

function renderLogs(items) {
	const tb = document.getElementById("log_tbody");
	tb.innerHTML = "";

	items.forEach((it) => {
		const tr = document.createElement("tr");

		const tdTs = document.createElement("td");
		tdTs.textContent = fmtLogTs(it.ts);
		const tdU = document.createElement("td");
		tdU.textContent = it.username || "-";
		const tdA = document.createElement("td");
		tdA.textContent = it.action || "";
		const tdE = document.createElement("td");
		tdE.textContent = it.entity || "";
		const tdD = document.createElement("td");
		tdD.textContent = it.detail || "";

		tr.appendChild(tdTs);
		tr.appendChild(tdU);
		tr.appendChild(tdA);
		tr.appendChild(tdE);
		tr.appendChild(tdD);

		tb.appendChild(tr);
	});
}

function renderPrevLogs(items) {
	const tb = document.getElementById("prevlog_tbody");
	if (!tb) return;
	tb.innerHTML = "";

	items.forEach((it) => {
		const tr = document.createElement("tr");

		const tdTs = document.createElement("td");
		tdTs.textContent = fmtLogTs(it.ts);
		const tdU = document.createElement("td");
		tdU.textContent = it.username || "-";
		const tdI = document.createElement("td");
		tdI.textContent = it.alarm_id || "";
		const tdP = document.createElement("td");
		tdP.textContent = it.plc_id || "";
		const tdTg = document.createElement("td");
		tdTg.textContent = it.tag || "";
		const tdTx = document.createElement("td");
		tdTx.textContent = it.text || "";

		tr.appendChild(tdTs);
		tr.appendChild(tdU);
		tr.appendChild(tdI);
		tr.appendChild(tdP);
		tr.appendChild(tdTg);
		tr.appendChild(tdTx);

		tb.appendChild(tr);
	});
}

async function loadLogs(reset = false) {
	try {
		if (logMode === "prev") {
			return loadPrevLogs(reset);
		}

		if (reset) logOffset = 0;

		const q = document.getElementById("log_q").value.trim();
		const since = (
			document.getElementById("log_since")?.value || ""
		).trim();
		const until = (
			document.getElementById("log_until")?.value || ""
		).trim();
		const qs = new URLSearchParams({
			limit: String(logLimit),
			offset: String(logOffset),
			q: q || "",
			since: since || "",
			until: until || "",
		});

		const res = await fetch("/api/logs?" + qs.toString(), {
			headers: { ...authHeaders() },
		});
		const data = await res.json();
		if (!res.ok) throw new Error(data.detail || "Errore lettura log");

		const items = data.items || [];
		renderLogs(items);

		const total = Number(data.total || 0);
		const from = total ? logOffset + 1 : 0;
		const to = Math.min(logOffset + logLimit, total);

		document.getElementById("log_meta").textContent =
			`Mostro ${from}-${to} di ${total}`;
		document.getElementById("btn_log_prev").disabled = logOffset <= 0;
		document.getElementById("btn_log_next").disabled =
			logOffset + logLimit >= total;

		logStatus("Log caricati", true);
	} catch (e) {
		logStatus("Errore: " + (e.message || e), false);
	}
}

async function loadPrevLogs(reset = false) {
	try {
		if (reset) prevLogOffset = 0;

		const q = document.getElementById("log_q").value.trim();
		const since = (
			document.getElementById("log_since")?.value || ""
		).trim();
		const until = (
			document.getElementById("log_until")?.value || ""
		).trim();
		const qs = new URLSearchParams({
			limit: String(logLimit),
			offset: String(prevLogOffset),
			q: q || "",
			since: since || "",
			until: until || "",
		});

		const res = await fetch("/api/preventive/logs?" + qs.toString(), {
			headers: { ...authHeaders() },
		});
		const data = await res.json();
		if (!res.ok)
			throw new Error(data.detail || "Errore lettura log preventiva");

		const items = data.items || [];
		renderPrevLogs(items);

		const total = Number(data.total || 0);
		const from = total ? prevLogOffset + 1 : 0;
		const to = Math.min(prevLogOffset + logLimit, total);

		document.getElementById("log_meta").textContent =
			`Mostro ${from}-${to} di ${total}`;
		document.getElementById("btn_log_prev").disabled = prevLogOffset <= 0;
		document.getElementById("btn_log_next").disabled =
			prevLogOffset + logLimit >= total;

		logStatus("Log preventiva caricati", true);
	} catch (e) {
		logStatus("Errore: " + (e.message || e), false);
	}
}

async function downloadCurrentLogs(fmt) {
	try {
		const q = document.getElementById("log_q").value.trim();
		const since = (
			document.getElementById("log_since")?.value || ""
		).trim();
		const until = (
			document.getElementById("log_until")?.value || ""
		).trim();

		const base =
			logMode === "prev"
				? "/api/preventive/logs/export"
				: "/api/logs/export";
		const qs = new URLSearchParams({
			fmt: fmt,
			q: q || "",
			since: since || "",
			until: until || "",
		});

		const res = await fetch(base + "?" + qs.toString(), {
			headers: { ...authHeaders() },
		});
		if (!res.ok) {
			const data = await res.json().catch(() => ({}));
			throw new Error(data.detail || "Download fallito");
		}
		const blob = await res.blob();

		const now = new Date();
		const stamp = now.toISOString().slice(0, 19).replaceAll(":", "-");
		const filename =
			(logMode === "prev" ? "preventive_alarm_logs_" : "audit_logs_") +
			stamp +
			"." +
			(fmt === "csv" ? "csv" : "xlsx");

		const url = URL.createObjectURL(blob);
		const a = document.createElement("a");
		a.href = url;
		a.download = filename;
		document.body.appendChild(a);
		a.click();
		a.remove();
		URL.revokeObjectURL(url);

		logStatus("Download avviato", true);
	} catch (e) {
		logStatus("Errore download: " + (e.message || e), false);
	}
}

function initLogUI() {
	// mode switch
	const btnAudit = document.getElementById("btn_log_mode_audit");
	const btnPrev = document.getElementById("btn_log_mode_prev");
	const wrapAudit = document.getElementById("wrap_audit");
	const wrapPrev = document.getElementById("wrap_prev");
	const hint = document.getElementById("log_mode_hint");

	function setMode(m, doLoad = true) {
		logMode = m;
		if (btnAudit) btnAudit.classList.toggle("btn-active", m === "audit");
		if (btnPrev) btnPrev.classList.toggle("btn-active", m === "prev");
		if (wrapAudit)
			wrapAudit.style.display = m === "audit" ? "block" : "none";
		if (wrapPrev) wrapPrev.style.display = m === "prev" ? "block" : "none";
		if (hint)
			hint.textContent =
				m === "audit"
					? "Audit (config/login/reset)"
					: "Reset allarmi preventiva";
		if (doLoad) loadLogs(true);
	}

	// reset singoli log (solo superadmin)
	const btnClearAudit = document.getElementById("btn_clear_audit_logs");
	const btnClearPrev = document.getElementById("btn_clear_prev_logs");

	if (btnClearAudit) {
		btnClearAudit.onclick = async () => {
			if (
				!confirm(
					"Confermi azzeramento del LOG AUDIT?\nVerrà aggiunto un messaggio di reset in testa al log.",
				)
			)
				return;
			try {
				const res = await fetch("/api/logs/audit/clear", {
					method: "POST",
					headers: { ...authHeaders() },
				});
				const data = await res.json();
				if (!res.ok)
					throw new Error(
						data.detail || "Errore azzeramento log audit",
					);
				await loadLogs(true);
				alert("Log audit resettati.");
			} catch (e) {
				alert("Errore: " + (e?.message || e));
			}
		};
	}

	if (btnClearPrev) {
		btnClearPrev.onclick = async () => {
			if (
				!confirm(
					"Confermi azzeramento del LOG ALLARMI PREVENTIVA?\nVerrà aggiunto un messaggio di reset in testa al log.",
				)
			)
				return;
			try {
				const res = await fetch("/api/preventive/logs/clear", {
					method: "POST",
					headers: { ...authHeaders() },
				});
				const data = await res.json();
				if (!res.ok)
					throw new Error(
						data.detail || "Errore azzeramento log preventiva",
					);
				await loadLogs(true);
				alert("Log preventiva resettati.");
			} catch (e) {
				alert("Errore: " + (e?.message || e));
			}
		};
	}

	window.__logSetRole = function (role) {
		const isSA = normRole(role) === "superadmin";
		const b1 = document.getElementById("btn_clear_audit_logs");
		const b2 = document.getElementById("btn_clear_prev_logs");
		const h1 = document.getElementById("clear_audit_hint");
		const h2 = document.getElementById("clear_prev_hint");
		if (b1) b1.style.display = isSA ? "inline-block" : "none";
		if (b2) b2.style.display = isSA ? "inline-block" : "none";
		if (h1) h1.style.display = isSA ? "inline" : "none";
		if (h2) h2.style.display = isSA ? "inline" : "none";
	};

	// esponi per refreshMe()
	window.__setLogMode = setMode;

	if (btnAudit) btnAudit.onclick = () => setMode("audit", true);
	if (btnPrev) btnPrev.onclick = () => setMode("prev", true);

	// stato iniziale (senza caricare)
	setMode(logMode, false);

	document.getElementById("btn_reload_log").onclick = () => loadLogs(true);
	document.getElementById("btn_log_search").onclick = () => {
		clearLogQuickFilter(false);
		loadLogs(true);
	};

	// Evidenzia + toggle filtri rapidi (Oggi / Turni)
	const logFilterBtns = [
		"btn_log_today",
		"btn_log_s1",
		"btn_log_s2",
		"btn_log_s3",
	];
	let activeLogFilterBtn = null;

	function setActiveLogFilter(btnId) {
		activeLogFilterBtn = btnId || null;
		logFilterBtns.forEach((id) => {
			const b = document.getElementById(id);
			if (b) b.classList.toggle("btn-active", id === activeLogFilterBtn);
		});
	}

	function clearLogQuickFilter(doReload = true) {
		setActiveLogFilter(null);
		const s = document.getElementById("log_since");
		const u = document.getElementById("log_until");
		if (s) s.value = "";
		if (u) u.value = "";
		if (doReload) loadLogs(true);
	}

	function pad2(n) {
		return String(n).padStart(2, "0");
	}
	function toLocalDT(d) {
		return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}T${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
	}

	document.getElementById("btn_log_today").onclick = () => {
		if (activeLogFilterBtn === "btn_log_today") {
			clearLogQuickFilter(true);
			return;
		}
		setActiveLogFilter("btn_log_today");
		const now = new Date();
		const start = new Date(
			now.getFullYear(),
			now.getMonth(),
			now.getDate(),
			0,
			0,
			0,
		);
		const end = new Date(
			now.getFullYear(),
			now.getMonth(),
			now.getDate(),
			23,
			59,
			59,
		);
		document.getElementById("log_since").value = toLocalDT(start);
		document.getElementById("log_until").value = toLocalDT(end);
		loadLogs(true);
	};

	function setShift(which) {
		const now = new Date();
		let base = new Date(
			now.getFullYear(),
			now.getMonth(),
			now.getDate(),
			0,
			0,
			0,
		);
		if (which === 3 && now.getHours() < 6) {
			base = new Date(base.getTime() - 24 * 3600 * 1000);
		}

		let start, end;
		if (which === 1) {
			start = new Date(
				base.getFullYear(),
				base.getMonth(),
				base.getDate(),
				6,
				0,
				0,
			);
			end = new Date(
				base.getFullYear(),
				base.getMonth(),
				base.getDate(),
				14,
				0,
				0,
			);
		} else if (which === 2) {
			start = new Date(
				base.getFullYear(),
				base.getMonth(),
				base.getDate(),
				14,
				0,
				0,
			);
			end = new Date(
				base.getFullYear(),
				base.getMonth(),
				base.getDate(),
				22,
				0,
				0,
			);
		} else {
			start = new Date(
				base.getFullYear(),
				base.getMonth(),
				base.getDate(),
				22,
				0,
				0,
			);
			end = new Date(start.getTime() + 8 * 3600 * 1000);
		}

		document.getElementById("log_since").value = toLocalDT(start);
		document.getElementById("log_until").value = toLocalDT(end);
		loadLogs(true);
	}

	document.getElementById("btn_log_s1").onclick = () => {
		if (activeLogFilterBtn === "btn_log_s1") {
			clearLogQuickFilter(true);
			return;
		}
		setActiveLogFilter("btn_log_s1");
		setShift(1);
	};
	document.getElementById("btn_log_s2").onclick = () => {
		if (activeLogFilterBtn === "btn_log_s2") {
			clearLogQuickFilter(true);
			return;
		}
		setActiveLogFilter("btn_log_s2");
		setShift(2);
	};
	document.getElementById("btn_log_s3").onclick = () => {
		if (activeLogFilterBtn === "btn_log_s3") {
			clearLogQuickFilter(true);
			return;
		}
		setActiveLogFilter("btn_log_s3");
		setShift(3);
	};

	document.getElementById("btn_log_prev").onclick = () => {
		if (logMode === "prev") {
			prevLogOffset = Math.max(0, prevLogOffset - logLimit);
		} else {
			logOffset = Math.max(0, logOffset - logLimit);
		}
		loadLogs(false);
	};

	document.getElementById("btn_log_dl_csv").onclick = () =>
		downloadCurrentLogs("csv");
	document.getElementById("btn_log_dl_xlsx").onclick = () =>
		downloadCurrentLogs("xlsx");
	document.getElementById("btn_log_next").onclick = () => {
		if (logMode === "prev") {
			prevLogOffset = prevLogOffset + logLimit;
		} else {
			logOffset = logOffset + logLimit;
		}
		loadLogs(false);
	};

	document.getElementById("log_q").addEventListener("keydown", (e) => {
		if (e.key === "Enter") loadLogs(true);
	});

	["log_since", "log_until"].forEach((id) => {
		const el = document.getElementById(id);
		if (!el) return;
		el.addEventListener("keydown", (e) => {
			if (e.key === "Enter") loadLogs(true);
		});
	});
}
