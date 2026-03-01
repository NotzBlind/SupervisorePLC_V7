/* ============================================================
   AUTH UI
   ============================================================ */
function showLoginUI(show) {
	const card = document.getElementById("login_card");
	const btnTop = document.getElementById("btn_top_login");
	if (show) {
		btnTop.style.display = "inline-block";
		card.classList.remove("open");
	} else {
		btnTop.style.display = "none";
		card.classList.remove("open");
	}
}

function initAuthUI() {
	const loginFunction = () => {
		if (typeof openLoginModal === "function") {
			openLoginModal(null);
		} else {
			const card = document.getElementById("login_card");
			card.classList.toggle("open");
		}
	};
	document.getElementById("btn_top_login").onclick = loginFunction;
	document.getElementById("user").onclick = loginFunction;
	document.getElementById("pass").addEventListener("keydown", event => {
		if(event.key == "Enter"){
			login();
		}
	});

	// modal close (usato dai reset)
	const bd = document.getElementById("modal_backdrop");
	if (bd) bd.onclick = closeLoginModal;
	const x = document.getElementById("btn_login_close");
	if (x) x.onclick = closeLoginModal;

	const btnLogin = document.getElementById("btn_login");
	if (btnLogin) btnLogin.onclick = login;
	const btnLogout = document.getElementById("btn_logout");
	if (btnLogout)
		btnLogout.onclick = async () => {
			try {
				window.__idleStop?.();
			} catch (e) {}
			try {
				await fetch("/api/logout?reason=manual", {
					method: "POST",
					headers: { ...authHeaders() },
				});
			} catch (e) {}
			setToken("");
			await refreshMe();
			forceLiveUiRefresh();
		};
}

/* ============================================================
   IDLE TIMEOUT (per utente) + BANNER 60s
   ============================================================ */
(function () {
	let idleLimitSec = 0; // 0 = disabilitato
	let lastActivityMs = Date.now();
	let ticker = null;
	let bannerShown = false;

	const BANNER_SECONDS = 60;

	function el(id) {
		return document.getElementById(id);
	}

	function hideBanner() {
		const b = el("idle_banner");
		if (!b) return;
		b.style.display = "none";
		bannerShown = false;
	}

	function showBanner(remSec) {
		const b = el("idle_banner");
		if (!b) return;
		const c = el("idle_countdown");
		if (c) c.textContent = String(Math.max(0, Math.floor(remSec)));
		b.style.display = "flex";
		bannerShown = true;
	}

	function hardLogout() {
		try {
			fetch("/api/logout?reason=idle", {
				method: "POST",
				headers: { ...authHeaders() },
			}).catch(() => {});
		} catch (e) {}
		try {
			setToken("");
		} catch (e) {}
		hideBanner();
		try {
			refreshMe().then(() => {
				try {
					forceLiveUiRefresh();
				} catch (e) {}
			});
		} catch (e) {}
	}

	function resetActivity() {
		lastActivityMs = Date.now();
		if (bannerShown) hideBanner();
	}

	function tick() {
		if (!idleLimitSec || idleLimitSec <= 0) return;

		const idleSec = (Date.now() - lastActivityMs) / 1000;
		const remSec = idleLimitSec - idleSec;

		if (remSec <= 0) {
			hardLogout();
			return;
		}

		if (remSec <= BANNER_SECONDS) {
			showBanner(remSec);
		} else if (bannerShown) {
			hideBanner();
		}
	}

	function stop() {
		if (ticker) {
			clearInterval(ticker);
			ticker = null;
		}
		idleLimitSec = 0;
		hideBanner();
	}

	function start(minutes) {
		const m = Number(minutes || 0);
		if (!m || m <= 0) {
			stop();
			return;
		}
		idleLimitSec = Math.max(1, Math.floor(m)) * 60;
		lastActivityMs = Date.now();
		hideBanner();

		if (!ticker) {
			ticker = setInterval(tick, 1000);
		}
	}

	function bindBannerButtons() {
		const stay = el("btn_idle_stay");
		const lo = el("btn_idle_logout");
		if (stay) stay.onclick = () => resetActivity();
		if (lo) lo.onclick = () => hardLogout();
	}

	function bindActivityEvents() {
		const events = [
			"mousemove",
			"mousedown",
			"keydown",
			"touchstart",
			"scroll",
			"click",
		];
		events.forEach((ev) => {
			window.addEventListener(ev, resetActivity, { passive: true });
		});
	}

	window.__idleSet = start;
	window.__idleStop = stop;

	window.__idleHide = hideBanner;
	document.addEventListener("DOMContentLoaded", () => {
		bindActivityEvents();
		bindBannerButtons();
	});
})();
