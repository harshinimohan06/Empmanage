(function () {

    let workspace = document.querySelector(".emp-timesheet");

    if (!workspace) return;

    let busy = false;
    let baseline = "";
    let forcedDirty = false;
    let allowUnload = false;

    const timesheetPath = window.location.pathname;


    // =====================================
    // FORM HELPERS
    // =====================================

    function getForm() {

        return document.getElementById(
            "timesheetEntryForm"
        );

    }


    function snapshot() {

        const form = getForm();

        if (!form) return "";

        const fields = [
            "entry_id",
            "work_date",
            "activity_type",
            "project_id",
            "task_description",
            "hours",
            "minutes"
        ];

        return JSON.stringify(
            fields.map(function (name) {

                const field = form.elements.namedItem(name);

                return field ? field.value : "";

            })
        );

    }


    function isDirty() {

        return !!getForm() && (
            forcedDirty ||
            snapshot() !== baseline
        );

    }


    function setBaseline(hasErrors = false) {

        baseline = snapshot();
        forcedDirty = hasErrors;

    }


    // =====================================
    // ACTIVITY AND DURATION VALIDATION
    // =====================================

    function updateForm() {

        const form = getForm();

        if (!form) return;

        const activity = document.getElementById(
            "activityType"
        );

        const project = document.getElementById(
            "timesheetProject"
        );

        const projectField = document.getElementById(
            "timesheetProjectField"
        );

        const hours = document.getElementById(
            "workHours"
        );

        const minutes = document.getElementById(
            "workMinutes"
        );

        const duration = document.getElementById(
            "timesheetDuration"
        );

        const saveButton = form.querySelector(
            'button[type="submit"]'
        );


        // Project visibility

        const projectWork =
            activity.value === "project";

        projectField.hidden = !projectWork;
        project.required = projectWork;
        project.disabled = !projectWork;


        // Duration calculation

        const h = Number(hours.value);
        const m = Number(minutes.value);

        const total = h * 60 + m;

        duration.textContent =
            "Duration: " + h + "h " + m + "m";

        const valid =
            hours.value !== "" &&
            minutes.value !== "" &&
            Number.isInteger(h) &&
            Number.isInteger(m) &&
            h >= 0 &&
            h <= 24 &&
            m >= 0 &&
            m <= 59 &&
            total > 0 &&
            total <= 1440;

        saveButton.disabled = !valid || busy;

    }


    // =====================================
    // STATUS MESSAGES
    // =====================================

    function showStatus(message, type = "success") {

        let status = document.getElementById(
            "timesheetAjaxStatus"
        );

        if (!status) {

            status = document.createElement("div");

            status.id = "timesheetAjaxStatus";

            const header = workspace.querySelector(
                ".ts-header"
            );

            header.after(status);

        }

        status.className =
            "ts-ajax-status ts-ajax-" + type;

        status.setAttribute(
            "role",
            type === "error" ? "alert" : "status"
        );

        status.textContent = message;

    }


    // =====================================
    // RETAIN DATA POPUP
    // =====================================

    const dialog = document.createElement("dialog");

    dialog.id = "timesheetRetainDialog";

    dialog.className = "ts-retain-dialog";

    dialog.setAttribute(
        "aria-labelledby",
        "tsRetainTitle"
    );

    dialog.innerHTML = `
        <div class="ts-retain-icon">
            <i class="fa-solid fa-triangle-exclamation"></i>
        </div>

        <h2 id="tsRetainTitle">Retain Data?</h2>

        <p>
            You have unsaved changes in your timesheet.
            Do you want to retain your data and continue editing?
        </p>

        <small>
            Previously saved entries will not be affected.
        </small>

        <div class="ts-retain-actions">

            <button type="button"
                    class="ts-retain-keep"
                    autofocus>
                Retain Data &amp; Continue Editing
            </button>

            <button type="button"
                    class="ts-retain-discard">
                Discard Unsaved Changes
            </button>

        </div>
    `;

    document.body.appendChild(dialog);


    dialog.querySelector(".ts-retain-keep")
        .addEventListener("click", function () {

            dialog.close("retain");

        });


    dialog.querySelector(".ts-retain-discard")
        .addEventListener("click", function () {

            dialog.close("discard");

        });


    function confirmDiscard() {

        if (!isDirty()) {

            return Promise.resolve(true);

        }

        if (dialog.open) {

            return Promise.resolve(false);

        }

        return new Promise(function (resolve) {

            dialog.returnValue = "";

            dialog.addEventListener(
                "close",
                function () {

                    resolve(
                        dialog.returnValue === "discard"
                    );

                },
                { once: true }
            );

            dialog.showModal();

        });

    }


    // =====================================
    // AJAX PARTIAL REFRESH
    // =====================================

    async function refreshTimesheet(
        url,
        method = "GET",
        formData = null
    ) {

        if (busy) return false;

        busy = true;

        const oldWorkspace = workspace;

        oldWorkspace.classList.add("ts-loading");

        oldWorkspace.setAttribute(
            "aria-busy",
            "true"
        );

        oldWorkspace.inert = true;


        try {

            const options = {

                method: method,

                credentials: "same-origin",

                cache: "no-store",

                headers: {
                    "Accept": "text/html"
                }

            };

            if (method === "POST") {

                options.body = formData;

            }


            const response = await fetch(
                url,
                options
            );


            const finalUrl = new URL(response.url);


            // Prevent loading an unexpected page

            if (
                finalUrl.origin !== window.location.origin ||
                finalUrl.pathname !== timesheetPath
            ) {

                throw new Error(
                    "Your session may have expired. " +
                    "Please verify your login before continuing."
                );

            }


            if (!response.ok) {

                throw new Error(
                    "Unable to complete the request. " +
                    "HTTP status: " + response.status
                );

            }


            const html = await response.text();

            const parser = new DOMParser();

            const documentData = parser.parseFromString(
                html,
                "text/html"
            );

            const newWorkspace =
                documentData.querySelector(".emp-timesheet");


            if (!newWorkspace) {

                throw new Error(
                    "Timesheet content could not be loaded."
                );

            }


            // Check server-side validation

            const hasErrors = !!newWorkspace.querySelector(
                ".ts-errors"
            );


            // Retrieve Flask flash messages

            const flashMessage =
                documentData.querySelector(
                    ".main-content > .notification.success"
                );


            // Replace ONLY timesheet workspace

            oldWorkspace.replaceWith(newWorkspace);

            workspace = newWorkspace;


            // Update URL without reloading the page

            window.history.replaceState(
                window.history.state,
                "",
                finalUrl.href
            );


            // Remove previous flash messages

            document.querySelectorAll(
                ".main-content > .notification"
            ).forEach(function (message) {

                message.remove();

            });


            updateForm();

            setBaseline(hasErrors);


            if (hasErrors) {

                showStatus(
                    "Please correct the highlighted errors.",
                    "error"
                );

            } else if (
                method === "POST" &&
                response.redirected
            ) {

                showStatus(
                    flashMessage
                        ? flashMessage.textContent.trim()
                        : "Timesheet updated successfully."
                );

            } else if (method === "POST") {

                forcedDirty = !!getForm();

                showStatus(
                    "Please verify your entries before retrying.",
                    "error"
                );

            }

            return !hasErrors;


        } catch (error) {

            console.error(
                "Timesheet request failed:",
                error
            );

            showStatus(
                error.message +
                " Check your saved entries before retrying.",
                "error"
            );

            return false;


        } finally {

            busy = false;

            oldWorkspace.inert = false;

            oldWorkspace.classList.remove(
                "ts-loading"
            );

            oldWorkspace.removeAttribute(
                "aria-busy"
            );

            updateForm();

        }

    }


    // =====================================
    // DYNAMIC FORM EVENTS
    // =====================================

    document.addEventListener(
        "input",
        function (event) {

            if (
                event.target.closest(
                    "#timesheetEntryForm"
                )
            ) {

                updateForm();

            }

        }
    );


    document.addEventListener(
        "change",
        function (event) {

            if (
                event.target.closest(
                    "#timesheetEntryForm"
                )
            ) {

                updateForm();

            }

        }
    );


    // =====================================
    // ADD, EDIT AND DELETE SUBMISSION
    // =====================================

    document.addEventListener(
        "submit",
        async function (event) {

            const form = event.target;

            const isEntryForm =
                form.id === "timesheetEntryForm";

            const isDeleteForm =
                form.classList.contains(
                    "ts-delete-form"
                );


            if (!isEntryForm && !isDeleteForm) {

                return;

            }

            event.preventDefault();

            if (busy) return;


            if (isDeleteForm) {

                const discard = await confirmDiscard();

                if (!discard) return;

                const confirmed = confirm(
                    "Delete this work entry? " +
                    "This action cannot be undone."
                );

                if (!confirmed) return;

            }


            if (!form.reportValidity()) return;


            const data = new FormData(form);

            await refreshTimesheet(
                window.location.href,
                "POST",
                data
            );

        }
    );


    // =====================================
    // EDIT WORK ENTRY
    // =====================================

    async function editEntry(button) {

        if (busy) return;

        const discard = await confirmDiscard();

        if (!discard) return;

        const form = getForm();

        if (!form) return;

        const totalMinutes = Number(
            button.dataset.minutes
        );


        document.getElementById(
            "timesheetEditId"
        ).value = button.dataset.entryId;


        document.getElementById(
            "workDate"
        ).value = button.dataset.workDate;


        document.getElementById(
            "activityType"
        ).value = button.dataset.activity;


        document.getElementById(
            "timesheetProject"
        ).value = button.dataset.project;


        document.getElementById(
            "taskDescription"
        ).value = button.dataset.description;


        document.getElementById(
            "workHours"
        ).value = Math.floor(
            totalMinutes / 60
        );


        document.getElementById(
            "workMinutes"
        ).value = totalMinutes % 60;


        const title = document.getElementById(
            "timesheetFormTitle"
        );

        title.textContent = "Edit Work Entry";


        document.getElementById(
            "saveTimesheetEntry"
        ).textContent = "Save Changes";


        document.getElementById(
            "cancelTimesheetEdit"
        ).hidden = false;


        updateForm();

        setBaseline();


        const errors = workspace.querySelector(
            ".ts-errors"
        );

        if (errors) errors.remove();


        title.scrollIntoView({

            behavior: "smooth",

            block: "center"

        });


        document.getElementById(
            "taskDescription"
        ).focus({
            preventScroll: true
        });

    }


    // =====================================
    // AJAX NAVIGATION AND EDIT BUTTONS
    // =====================================

    document.addEventListener(
        "click",
        async function (event) {

            const editButton = event.target.closest(
                ".ts-edit-btn"
            );

            if (editButton) {

                event.preventDefault();

                await editEntry(editButton);

                return;

            }


            const link = event.target.closest("a[href]");

            if (!link) return;


            // Allow new-tab and download links

            if (
                event.ctrlKey ||
                event.metaKey ||
                event.shiftKey ||
                event.altKey ||
                event.button !== 0 ||
                link.hasAttribute("download") ||
                (
                    link.target &&
                    link.target !== "_self"
                )
            ) {

                return;

            }


            const destination = new URL(
                link.href,
                window.location.href
            );

            if (
                destination.protocol !== "http:" &&
                destination.protocol !== "https:"
            ) {

                return;

            }


            const isTimesheetNavigation =
                destination.origin === window.location.origin &&
                destination.pathname === timesheetPath &&
                (
                    link.closest(".ts-week-navigation") ||
                    link.id === "cancelTimesheetEdit"
                );


            if (busy) {

                event.preventDefault();

                return;

            }


            // Week navigation and Cancel Edit

            if (isTimesheetNavigation) {

                event.preventDefault();

                const discard = await confirmDiscard();

                if (!discard) return;

                await refreshTimesheet(destination.href);

                return;

            }


            // Sidebar navigation with unsaved changes

            if (isDirty()) {

                event.preventDefault();

                const discard = await confirmDiscard();

                if (!discard) return;

                allowUnload = true;

                window.location.assign(
                    destination.href
                );

            }

        }
    );


    // =====================================
    // BROWSER REFRESH AND CLOSE PROTECTION
    // =====================================

    window.addEventListener(
        "beforeunload",
        function (event) {

            if (
                allowUnload ||
                (!isDirty() && !busy)
            ) {

                return;

            }

            event.preventDefault();

            event.returnValue = "";

        }
    );


    // =====================================
    // INITIALIZE
    // =====================================

    updateForm();

    setBaseline(
        !!workspace.querySelector(".ts-errors")
    );

})();