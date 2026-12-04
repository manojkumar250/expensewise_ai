document.querySelectorAll("form").forEach((form) => {
    form.addEventListener("submit", (event) => {
        if (event.defaultPrevented || form.dataset.submitting === "true") {
            event.preventDefault();
            return;
        }

        const submitButton = event.submitter || form.querySelector('button[type="submit"]');
        if (!submitButton || submitButton.disabled) {
            return;
        }

        form.dataset.submitting = "true";
        submitButton.textContent = form.dataset.loadingText || "Working...";
        submitButton.disabled = true;
        submitButton.setAttribute("aria-busy", "true");
    });
});
