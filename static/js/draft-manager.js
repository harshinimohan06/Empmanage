document.addEventListener("DOMContentLoaded", function () {

    const form = document.querySelector("form[data-draft-key]");
    const modal = document.getElementById("unsavedChangesModal");

    if (!form || !modal) return;

    const draftKey = form.dataset.draftKey;
    const draftMode = form.dataset.draftMode || "save";
    const canSave = draftMode === "save";

    const fields = (form.dataset.draftFields || "")
        .split(",")
        .map(name => name.trim())
        .filter(Boolean);

    const saveBtn = document.getElementById("saveDraftBtn");
    const discardBtn = document.getElementById("discardDraftBtn");
    const continueBtn = document.getElementById("continueEditingBtn");
    const message = document.getElementById("draftModalMessage");

    let pendingUrl = null;

    // Read current form values
    function getFormValues() {

        const values = {};

        fields.forEach(function (name) {

            const field = form.elements.namedItem(name);

            if (field) {
                values[name] = field.value;
            }

        });

        return values;
    }

    // Remember original form values
    const originalValues = getFormValues();

    const submittedForm =
        form.dataset.draftSubmitted === "true";

    // Detect unsaved changes
    function hasChanges() {

        const currentValues = getFormValues();

        return submittedForm ||
            JSON.stringify(currentValues) !==
            JSON.stringify(originalValues);
    }

    // Save draft
    function saveDraft() {

        if (!canSave) return false;

        try {

            if (!hasChanges()) {
                sessionStorage.removeItem(draftKey);
                return true;
            }

            sessionStorage.setItem(
                draftKey,
                JSON.stringify(getFormValues())
            );

            return true;

        } catch (error) {
            return false;
        }
    }

    // Restore draft
    function restoreDraft() {

        if (!canSave) return;

        try {

            const saved = sessionStorage.getItem(draftKey);

            if (!saved) return;

            const draft = JSON.parse(saved);

            fields.forEach(function (name) {

                const field = form.elements.namedItem(name);

                if (field && typeof draft[name] === "string") {
                    field.value = draft[name];
                }

            });

            // Refresh role-based staffing suggestions
            const role = form.elements.namedItem("role");

            if (role) {
                role.dispatchEvent(
                    new Event("change", { bubbles: true })
                );
            }

        } catch (error) {
            console.warn("Unable to restore draft.");
        }
    }

    // Clear saved draft
    function clearDraft() {

        if (!canSave) return true;

        try {
            sessionStorage.removeItem(draftKey);
            return true;
        } catch (error) {
            return false;
        }
    }

    // Configure warning-only mode
    if (!canSave) {

        saveBtn.hidden = true;
        saveBtn.style.display = "none";

        message.textContent =
            "You have unsaved changes. Leaving this page " +
            "will discard the information you entered.";
    }

    // Restore only when not returning from a failed submission
    if (canSave) {

        if (submittedForm) {
            saveDraft();
        } else {
            restoreDraft();
        }

        form.addEventListener("input", saveDraft);
        form.addEventListener("change", saveDraft);
        form.addEventListener("submit", saveDraft);
    }

    // Detect navigation through internal links
   document.addEventListener("click", function (event) {

    if (modal.open) return;

    const link = event.target.closest("a[href]");

        if (!link || event.defaultPrevented) return;

        if (event.button !== 0 ||
            event.ctrlKey || event.shiftKey ||
            event.altKey || event.metaKey ||
            link.target === "_blank" ||
            link.hasAttribute("download")) {
            return;
        }

        const destination = new URL(link.href);

        if (destination.origin !== window.location.origin ||
            link.getAttribute("href").startsWith("#")) {
            return;
        }

        if (!hasChanges()) return;

        event.preventDefault();
event.stopPropagation();

pendingUrl = destination.href;

console.log("Selected destination:", pendingUrl);
        if (canSave) {
            message.textContent =
                "You have unsaved changes. Would you like " +
                "to save your progress before leaving?";
        }

        if (!modal.open) {
            modal.showModal();
        }
    });

    // Save as Draft
    saveBtn.addEventListener("click", function () {

        if (!saveDraft()) {
            message.textContent =
                "Unable to save the draft. Please continue " +
                "editing or discard the changes.";
            return;
        }

        if (pendingUrl) {
            window.location.href = pendingUrl;
        }
    });

    // Discard Changes
    discardBtn.addEventListener("click", function () {
        alert("Destination: " + pendingUrl);

        if (!clearDraft()) {
            message.textContent = "Unable to clear the draft.";
            return;
        }

        if (pendingUrl) {
            window.location.href = pendingUrl;
        }
    });

    // Continue Editing
    continueBtn.addEventListener("click", function () {

        pendingUrl = null;
        modal.close();

    });

    // Handle Escape key
    modal.addEventListener("cancel", function () {
        pendingUrl = null;
    });

});