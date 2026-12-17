(function () {

    "use strict";

    const workspaceId = "leaveBalancesWorkspace";
    const pagePath = window.location.pathname;

    let busy = false;
    let asking = false;
    let baseline = "";
    let forcedDirty = false;
    let allowUnload = false;


    function getWorkspace() {

        return document.getElementById(workspaceId);

    }


    function getForm() {

        return document.getElementById(
            "individualLeaveAllocationForm"
        );

    }


    function byId(id) {

        return document.getElementById(id);

    }


    if (!getWorkspace()) return;


    // =====================================
    // AUTOMATIC ALLOCATION VALUE
    // =====================================

    function updateAllocation(fillValue = true) {

        const employee = byId("allocationEmployee");
        const leaveType = byId("allocationLeaveType");
        const year = byId("individualLeaveYear");
        const days = byId("allocatedLeaveDays");
        const hint = byId("allocationPolicyHint");
        const title = byId("allocationFormTitle");

        if (!employee || !leaveType || !year ||
            !days || !hint || !title) return;


        const option = leaveType.selectedOptions[0];

        if (!leaveType.value || !option) {

            hint.textContent =
                "Select a leave type to view its annual allocation.";

            title.textContent = "Individual Leave Allocation";

            if (fillValue) days.value = "";

            return;

        }


        // Check whether an existing balance is available

        const existing = Array.from(
            getWorkspace().querySelectorAll(".leave-adjust-btn")
        ).find(button =>

            button.dataset.employeeId === employee.value &&

            button.dataset.leaveType === leaveType.value &&

            button.dataset.year === year.value

        );


        if (existing) {

            if (fillValue) {

                days.value = existing.dataset.allocated;

            }

            title.textContent = "Adjust Leave Allocation";

            hint.textContent =
                "Existing allocation: " +
                existing.dataset.allocated +
                " days. Enter the revised total allocation.";

        } else {

            if (fillValue) {

                days.value = option.dataset.allocation || "0";

            }

            title.textContent = "Individual Leave Allocation";

            hint.textContent =
                "Configured annual allocation: " +
                option.dataset.allocation + " days.";

            if (year.value !== byId("selectedLeaveYear").value) {

                hint.textContent +=
                    " Existing balances for this year are not displayed. " +
                    "Saving may replace an existing allocation.";

            }

        }

    }


    // =====================================
    // EMPLOYEE SEARCH AND FILTERING
    // =====================================

    function filterBalances() {

        const search = (
            byId("leaveEmployeeSearch")?.value || ""
        ).trim().toLowerCase();

        const leaveType =
            byId("leaveBalanceTypeFilter")?.value || "";

        const rows = getWorkspace().querySelectorAll(
            ".leave-balance-row"
        );

        let visibleCount = 0;


        rows.forEach(row => {

            const employeeName =
                (row.dataset.employee || "").toLowerCase();

            const employeeId =
                row.dataset.employeeId || "";

            const matchesSearch =

                employeeName.includes(search) ||

                employeeId.includes(search);

            const matchesType =

                !leaveType ||

                row.dataset.leaveType === leaveType;


            const visible = matchesSearch && matchesType;

            row.hidden = !visible;

            if (visible) visibleCount++;

        });


        const noResults = byId(
            "leaveNoMatchingBalances"
        );

        if (noResults) {

            noResults.hidden =

                rows.length === 0 ||

                visibleCount > 0;

        }

    }


    // =====================================
    // UNSAVED DATA TRACKING
    // =====================================

    function snapshot() {

        const form = getForm();

        if (!form) return "";

        const values = Array.from(
            new FormData(form).entries()
        ).filter(([name]) => name !== "csrf_token");

        return JSON.stringify(values);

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
                        You have unsaved leave allocation changes.
                        Do you want to retain or discard them?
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

                if (dialog.open) dialog.close();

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

                finish(
                    window.confirm("Discard unsaved changes?")
                );

            }

        });

    }


    // =====================================
    // AJAX STATUS MESSAGE
    // =====================================

    function showStatus(message, success = true) {

        const workspace = getWorkspace();

        if (!workspace) return;

        let status = byId("leaveBalanceAjaxStatus");


        if (!status) {

            status = document.createElement("div");

            status.id = "leaveBalanceAjaxStatus";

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
    // AJAX PARTIAL PAGE REFRESH
    // =====================================

    async function refreshLeaveBalances(
        url,
        method = "GET",
        formData = null
    ) {

        if (busy) return;

        const oldWorkspace = getWorkspace();

        if (!oldWorkspace) return;


        const searchValue =
            byId("leaveEmployeeSearch")?.value || "";

        const filterValue =
            byId("leaveBalanceTypeFilter")?.value || "";


        busy = true;

        oldWorkspace.classList.add("leave-loading");

        oldWorkspace.setAttribute("aria-busy", "true");

        oldWorkspace.inert = true;


        try {

            const targetUrl = new URL(
                url,
                window.location.href
            );


            if (
                targetUrl.origin !== window.location.origin ||
                targetUrl.pathname !== pagePath
            ) {

                throw new Error("Invalid request URL.");

            }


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
                targetUrl.href,
                options
            );

            const responseUrl = new URL(response.url);


            if (

                responseUrl.origin !== location.origin ||

                responseUrl.pathname !== pagePath

            ) {

                throw new Error(

                    "Session expired or access was denied. " +
                    "Please sign in again."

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
                    "Leave Balance page was not returned."
                );

            }


            const hasErrors = Boolean(

                newWorkspace.querySelector(".leave-errors")

            );


            const successMessage = parsed.querySelector(

                ".notification.success"

            );


            const errorMessage = parsed.querySelector(

                ".notification.error"

            );


            // Replace only the Leave Balance workspace

            oldWorkspace.replaceWith(newWorkspace);


            history.replaceState(

                null,

                "",

                responseUrl.pathname + responseUrl.search

            );


            // Restore table filters

            const search = byId("leaveEmployeeSearch");

            const filter = byId("leaveBalanceTypeFilter");


            if (search) search.value = searchValue;


            if (filter) {

                filter.value = filterValue;

                if (filter.selectedIndex === -1) {

                    filter.value = "";

                }

            }


            updateAllocation(false);

            filterBalances();

            setBaseline(hasErrors);


            // Display server response

            if (errorMessage) {

                showStatus(
                    errorMessage.textContent.trim(),
                    false
                );

            } else if (hasErrors) {

                showStatus(

                    "Please correct the displayed errors.",

                    false

                );

            } else if (successMessage) {

                showStatus(
                    successMessage.textContent.trim()
                );

            } else if (method === "POST") {

                showStatus(

                    "Request completed. Verify the updated balances."

                );

            }


        } catch (error) {

            console.error(error);

            showStatus(

                "Unable to refresh Leave Balances. " +

                "Check the records before retrying. " +

                error.message,

                false

            );

        } finally {

            busy = false;

            oldWorkspace.inert = false;

            oldWorkspace.classList.remove("leave-loading");

            oldWorkspace.removeAttribute("aria-busy");

        }

    }


    // =====================================
    // HANDLE INPUT CHANGES
    // =====================================

    document.addEventListener("change", event => {

        const id = event.target.id;


        if ([

            "allocationEmployee",

            "allocationLeaveType",

            "individualLeaveYear"

        ].includes(id)) {

            updateAllocation();

        }


        if (id === "leaveBalanceTypeFilter") {

            filterBalances();

        }

    });


    document.addEventListener("input", event => {

        if (event.target.id === "leaveEmployeeSearch") {

            filterBalances();

        }

    });


    // =====================================
    // ADJUST EXISTING LEAVE ALLOCATION
    // =====================================

    document.addEventListener("click", async event => {

        const button = event.target.closest(
            ".leave-adjust-btn"
        );

        if (!button) return;

        if (busy || asking) return;


        const discard = await confirmDiscard();

        if (!discard || !button.isConnected) return;


        byId("allocationEmployee").value =
            button.dataset.employeeId;

        byId("allocationLeaveType").value =
            button.dataset.leaveType;

        byId("individualLeaveYear").value =
            button.dataset.year;


        updateAllocation(false);


        byId("allocatedLeaveDays").value =
            button.dataset.allocated;


        byId("allocationFormTitle").textContent =
            "Adjust Leave Allocation";


        setBaseline();


        byId("allocationFormTitle").scrollIntoView({

            behavior: "smooth",

            block: "start"

        });


        byId("allocatedLeaveDays").focus({

            preventScroll: true

        });

    });


    // =====================================
    // FORM SUBMISSION
    // =====================================

    document.addEventListener("submit", async event => {

        const form = event.target;

        const isIndividual =

            form.id === "individualLeaveAllocationForm";

        const isBulk =

            form.id === "bulkLeaveAllocationForm";

        const isYearFilter =

            form.id === "leaveYearForm";


        if (!isIndividual && !isBulk && !isYearFilter) {

            return;

        }


        event.preventDefault();

        if (busy || asking) return;


        if (!form.reportValidity()) return;


        // Protect unsaved individual allocation

        if (isBulk || isYearFilter) {

            const discard = await confirmDiscard();

            if (!discard) return;

        }


        if (busy || !form.isConnected) return;


        // Use getAttribute instead of form.action

        const actionUrl =

            form.getAttribute("action") ||

            window.location.pathname;


        // YEAR FILTER

        if (isYearFilter) {

            const url = new URL(

                actionUrl,

                window.location.href

            );

            const data = new FormData(form);


            data.forEach((value, key) => {

                url.searchParams.set(key, value);

            });


            await refreshLeaveBalances(url.href);

            return;

        }


        // BULK ALLOCATION CONFIRMATION

        if (isBulk) {

            const year = byId("bulkLeaveYear").value;


            const confirmed = window.confirm(

                "Allocate annual leave to all eligible " +

                "employees for " + year + "?\n\n" +

                "Existing balances will not be overwritten."

            );


            if (!confirmed) return;

        }


        // INDIVIDUAL ALLOCATION CONFIRMATION

        if (isIndividual) {

            const year = byId("individualLeaveYear").value;

            const days = byId("allocatedLeaveDays").value;


            const confirmed = window.confirm(

                "Save " + days + " days as the total annual " +

                "allocation for " + year + "?\n\n" +

                "This will replace the allocated days if " +

                "a balance already exists."

            );


            if (!confirmed) return;

        }


        const data = new FormData(form);


        await refreshLeaveBalances(

            actionUrl,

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


        // Cancel allocation or navigate within this page

        if (samePage) {

            event.preventDefault();


            const discard = await confirmDiscard();

            if (!discard) return;


            await refreshLeaveBalances(target.href);

            return;

        }


        // Navigate to another module

        if (isDirty()) {

            event.preventDefault();


            const discard = await confirmDiscard();

            if (!discard) return;


            allowUnload = true;

            window.location.assign(target.href);

        }

    });


    // =====================================
    // REFRESH / TAB CLOSE PROTECTION
    // =====================================

    window.addEventListener("beforeunload", event => {

        if (allowUnload) return;


        if (isDirty() || busy) {

            event.preventDefault();

            event.returnValue = "";

        }

    });


    // =====================================
    // INITIALIZE PAGE
    // =====================================

    updateAllocation(false);

    filterBalances();

    setBaseline(

        Boolean(

            getWorkspace().querySelector(".leave-errors")

        )

    );

})();