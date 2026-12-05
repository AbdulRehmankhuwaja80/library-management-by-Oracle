document.addEventListener("DOMContentLoaded", function () {
    // Confirmation prompts for destructive or sensitive forms
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
        form.addEventListener("submit", function (event) {
            const msg = form.getAttribute("data-confirm") || "Are you sure you want to proceed?";
            if (!window.confirm(msg)) {
                event.preventDefault();
            }
        });
    });

    // Auto-dismiss flash alerts after 6 seconds
    document.querySelectorAll(".alert.auto-dismiss").forEach(function (alertEl) {
        setTimeout(function () {
            if (window.bootstrap && window.bootstrap.Alert) {
                const bsAlert = window.bootstrap.Alert.getOrCreateInstance(alertEl);
                bsAlert.close();
            }
        }, 6000);
    });
});
