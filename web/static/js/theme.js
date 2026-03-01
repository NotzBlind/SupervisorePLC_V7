/* ============================================================
   THEME (Auto/Light/Dark)
   ============================================================ */
const mql =
	window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)");

function applyThemeFromSetting(setting) {
	if (setting === "dark") {
		document.documentElement.setAttribute("data-theme", "dark");
		return;
	}
	if (setting === "light") {
		document.documentElement.setAttribute("data-theme", "light");
		return;
	}
	const useDark = !!(mql && mql.matches);
	document.documentElement.setAttribute(
		"data-theme",
		useDark ? "dark" : "light",
	);
}

function setThemeSetting(setting) {
	localStorage.setItem("theme_setting", setting);
	document.getElementById("themeSel").value = setting;
	applyThemeFromSetting(setting);
}

function initTheme() {
	const saved = localStorage.getItem("theme_setting") || "auto";
	document.getElementById("themeSel").value = saved;
	applyThemeFromSetting(saved);
	if (mql) {
		mql.addEventListener?.("change", () => {
			const cur = localStorage.getItem("theme_setting") || "auto";
			if (cur === "auto") applyThemeFromSetting("auto");
		});
	}
	document
		.getElementById("themeSel")
		.addEventListener("change", (e) => setThemeSetting(e.target.value));
}
