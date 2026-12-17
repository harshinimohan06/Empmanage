(function () {

    "use strict";

    const workspaceId = "leaveTypesWorkspace";

    let busy = false;
    let asking = false;
    let baseline = "";
    let forcedDirty = false;
    let allowUnload = false;

    const pagePath = window.location.pathname;


    function getWorkspace() {

        return document.getElementById(workspaceId);

    }


    function getForm() {

        return document.getElementById("leaveTypeForm");

    }


    if (!getWorkspace()) return;


    // =====================================
    // PAID / UNPAID POLICY HANDLING
    // =====================================

    function updatePolicyFields() {

        const paid = document.getElementById("isPaid");

        const allocation = document.getElementById(
            "annualAllocation"
        );

        const carry = document.getElementById(
            "allowCarryForward"
        );

        const carryField = document.getElementById(
            "carryForwardField"
        );

        const carryLimit = document.getElementById(
            "maxCarryForward"
        );

        if (!paid || !allocation || !carry ||
            !carryField || !carryLimit) return;


        if (!paid.checked) {

            allocation.value = "0";

            allocation.readOnly = true;

            carry.checked = false;

            carry.disabled = true;

        } else {

            allocation.readOnly = false;

            carry.disabled = false;

        }


        // Show carry-forward limit only when enabled

        const allowCarry = paid.checked && carry.checked;

        carryField.hidden = !allowCarry;

        carryLimit.disabled = !allowCarry;

        carryLimit.required = allowCarry;

        if (!allowCarry) {

            carryLimit.value = "0";

        }

    }


    // =====================================
    // FORM CHANGE TRACKING
    // =====================================

    function snapshot() {

        const form = getForm();

        if (!form) return "";

        const fields = Array.from(
            new FormData(form).entries()
        ).filter(([name]) => name !== "csrf_token");

        return JSON.stringify(fields);

    }


    function setBaseline(hasErrors = false) {

        baseline = snapshot();

        forcedDirty = hasErrors;

    }


    function isDirty() {

        return Boolean(
            getForm() &&
            (
                forcedDirty ||
                snapshot() !== baseline
            )
        );

    }


    // =====================================
    // AJAX STATUS MESSAGE
    // =====================================

    function showStatus(message, success = true) {

        const workspace = getWorkspace();

        if (!workspace) return;

        let status = document.getElementById(
            "leaveAjaxStatus"
        );

        if (!status) {

            status = document.createElement("div");

            status.id = "leaveAjaxStatus";

            const header = workspace.querySelector(
                ".leave-header"
            );

            if (header) {

                header.insertAdjacentElement(
                    "afterend",
                    status
                );

            } else {

                workspace.prepend(status);

            }

        }

        status.className = success
            ? "leave-ajax-status leave-ajax-success"
            : "leave-ajax-status leave-ajax-error";

        status.setAttribute(
            "role",
            success ? "status" : "alert"
        );

        status.textContent = message;

    }


    // =====================================
    // RETAIN DATA POPUP
    // =====================================

    function confirmDiscard() {

        if (!isDirty()) {

            return Promise.resolve(true);

        }

        if (asking) {

            return Promise.resolve(false);

        }

        asking = true;

        return new Promise(resolve => {

            const dialog = document.createElement("dialog");

            dialog.className = "leave-retain-dialog";

            dialog.innerHTML = `
                <div class="leave-retain-content">

                    <div class="leave-retain-icon">
                        <i class="fa-solid
                                  fa-triangle-exclamation"></i>
                    </div>

                    <h3>Retain Data?</h3>

                    <p>
                        You have unsaved changes.
                        Do you want to retain your entered data
                        or discard the changes?
                    </p>

                    <div class="leave-retain-actions">

                        <button type="button"
                                class="leave-secondary-btn"
                                data-choice="discard">
                            Discard
                        </button>

                        <button type="button"
                                class="leave-primary-btn"
                                data-choice="retain"
                                autofocus>
                            Retain Data
                        </button>

                    </div>

                </div>
            `;

            getWorkspace().appendChild(dialog);

            function finish(discard) {

                dialog.close();

                dialog.remove();

                asking = false;

                resolve(discard);

            }

            dialog.querySelector(
                '[data-choice="retain"]'
            ).addEventListener("click", () => {

                finish(false);

            });

            dialog.querySelector(
                '[data-choice="discard"]'
            ).addEventListener("click", () => {

                finish(true);

            });

            dialog.addEventListener("cancel", event => {

                event.preventDefault();

                finish(false);

            });

            if (typeof dialog.showModal === "function") {

                dialog.showModal();

            } else {

                const discard = window.confirm(
                    "Discard unsaved changes?"
                );

                dialog.remove();

                asking = false;

                resolve(discard);

            }

        });

    }


    // =====================================
    // AJAX WORKSPACE REFRESH
    // =====================================

    async function refreshLeavePage(
        url,
        method = "GET",
        formData = null
    ) {

        if (busy) return;

        const oldWorkspace = getWorkspace();

        if (!oldWorkspace) return;

        busy = true;

        oldWorkspace.classList.add("leave-loading");

        oldWorkspace.setAttribute("aria-busy", "true");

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

            const response = await fetch(url, options);

            const responseUrl = new URL(response.url);
            console.log("Current page:", window.location.href);
console.log("Requested URL:", url);
console.log("Expected path:", pagePath);
console.log("Response URL:", response.url);
console.log("Response status:", response.status);
console.log("Redirected:", response.redirected);

            if (
                responseUrl.origin !== location.origin ||
                responseUrl.pathname !== pagePath
            ) {

                throw new Error(
                    "Session expired or access was denied. " +
                    "Please refresh and sign in again."
                );

            }

            if (!response.ok) {

                throw new Error(
                    "Request failed. HTTP " + response.status
                );

            }

            const html = await response.text();

            const parsed = new DOMParser().parseFromString(
                html,
                "text/html"
            );

            const newWorkspace = parsed.getElementById(
                workspaceId
            );

            if (!newWorkspace) {

                throw new Error(
                    "Leave Management page was not returned."
                );

            }


            // Check server-side messages

            const hasErrors = Boolean(
                newWorkspace.querySelector(".leave-errors")
            );

            const successMessage = parsed.querySelector(
                ".notification.success"
            );

            const errorMessage = parsed.querySelector(
                ".notification.error"
            );


            // Replace only Leave Management content

            oldWorkspace.replaceWith(newWorkspace);


            // Update browser URL without full reload

            const requestedUrl = new URL(
                url,
                window.location.href
            );

            if (
                method === "GET" &&
                requestedUrl.hash
            ) {

                responseUrl.hash = requestedUrl.hash;

            }

            history.replaceState(
                null,
                "",
                responseUrl.pathname +
                responseUrl.search +
                responseUrl.hash
            );


            updatePolicyFields();

            setBaseline(hasErrors);


            // Display server-side status

            if (errorMessage) {

                showStatus(
                    errorMessage.textContent.trim(),
                    false
                );

            } else if (hasErrors) {

                showStatus(
                    "Please correct the highlighted errors.",
                    false
                );

            } else if (successMessage) {

                showStatus(
                    successMessage.textContent.trim(),
                    true
                );

            } else if (method === "POST") {

                showStatus(
                    "Request completed. Verify the updated records."
                );

            }


            // Scroll to the edit form when requested

            if (
                requestedUrl.hash === "#leaveTypeForm" ||
                hasErrors
            ) {

                getForm()?.scrollIntoView({

                    behavior: "smooth",

                    block: "start"

                });

            }

        } catch (error) {

            console.error(error);

            showStatus(

                "Unable to refresh Leave Management. " +
                "Check the records before retrying. " +
                error.message,

                false

            );

        } finally {

            busy = false;

            oldWorkspace.inert = false;

            oldWorkspace.classList.remove("leave-loading");

            oldWorkspace.removeAttribute("aria-busy");

            updatePolicyFields();

        }

    }


    // =====================================
    // POLICY INPUT EVENTS
    // =====================================

    document.addEventListener("change", event => {

        if (!event.target.closest("#leaveTypeForm")) {

            return;

        }

        if (

            event.target.id === "isPaid" ||

            event.target.id === "allowCarryForward"

        ) {

            updatePolicyFields();

        }

    });


    // =====================================
    // AUTOMATIC UPPERCASE LEAVE CODE
    // =====================================

    document.addEventListener("input", event => {

        if (event.target.id === "leaveCode") {

            event.target.value =
                event.target.value.toUpperCase();

        }

    });


    // =====================================
    // FORM SUBMISSION
    // =====================================

    document.addEventListener("submit", async event => {

        const form = event.target;

        const isLeaveForm = form.id === "leaveTypeForm";

        const isStatusForm = form.matches(
            ".leave-status-form"
        );

        if (!isLeaveForm && !isStatusForm) return;

        event.preventDefault();

        if (busy || asking) return;


        // Activation / Deactivation confirmation

        if (isStatusForm) {

            const discard = await confirmDiscard();

            if (!discard) return;

            if (busy || !form.isConnected) return;

            const action = form.querySelector(
                '[name="action"]'
            ).value;

            const confirmed = window.confirm(

                action === "deactivate"

                    ? "Are you sure you want to deactivate " +
                      "this leave type?"

                    : "Are you sure you want to activate " +
                      "this leave type?"

            );

            if (!confirmed) return;

        }


        if (!form.reportValidity()) return;

        if (isLeaveForm) {

            updatePolicyFields();

        }

        const data = new FormData(form);

       await refreshLeavePage(

    form.getAttribute("action") || window.location.pathname,

    "POST",

    data

);
    });


    // =====================================
    // LINK NAVIGATION
    // =====================================

    document.addEventListener("click", async event => {

        if (
            event.defaultPrevented ||
            event.button !== 0 ||
            event.ctrlKey ||
            event.metaKey ||
            event.shiftKey ||
            event.altKey
        ) return;

        const link = event.target.closest("a[href]");

        if (!link) return;

        if (
            (link.target && link.target !== "_self") ||
            link.hasAttribute("download")
        ) return;

        const target = new URL(
            link.href,
            window.location.href
        );

        if (
            target.protocol !== "http:" &&
            target.protocol !== "https:"
        ) return;

        const samePage =

            target.origin === window.location.origin &&

            target.pathname === pagePath;


        if (busy || asking) {

            event.preventDefault();

            return;

        }


        // Edit, Cancel and Add Leave Type links

        if (samePage) {

            event.preventDefault();

            const discard = await confirmDiscard();

            if (!discard) return;

            await refreshLeavePage(target.href);

            return;

        }


        // Navigation to other pages

        if (isDirty()) {

            event.preventDefault();

            const discard = await confirmDiscard();

            if (!discard) return;

            allowUnload = true;

            window.location.assign(target.href);

        }

    });


    // =====================================
    // BROWSER REFRESH / TAB CLOSE PROTECTION
    // =====================================

    window.addEventListener("beforeunload", event => {

        if (allowUnload) return;

        if (isDirty() || busy) {

            event.preventDefault();

            event.returnValue = "";

        }

    });


    // =====================================
    // INITIALIZE
    // =====================================

    updatePolicyFields();

    setBaseline(

        Boolean(
            getWorkspace().querySelector(".leave-errors")
        )

    );

})();