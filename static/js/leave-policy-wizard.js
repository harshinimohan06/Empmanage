/* =========================================
   EMPMANAGE - LEAVE POLICY WIZARD
========================================= */

(function boot() {

    'use strict';

    if (document.readyState === 'loading') {
        document.addEventListener(
            'DOMContentLoaded',
            boot,
            { once: true }
        );
        return;
    }

    const workspaceId = 'leaveTypesWorkspace';
    const path = location.pathname;

    const byId = id => document.getElementById(id);
    const workspace = () => byId(workspaceId);
    const form = () => byId('leaveTypeForm');
    const field = name => byId('policy_' + name);
    const val = name => field(name)?.value || '';
    const checked = name => Boolean(field(name)?.checked);

    const group = name => Array.from(
        form().querySelectorAll(
            'input[name="' + name + '"]'
        )
    );

    let step = 0;
    let busy = false;
    let asking = false;
    let baseline = '';
    let forcedDirty = false;
    let allowUnload = false;

    if (
        !workspace() ||
        !form() ||
        window.__empLeaveWizardReady
    ) return;


    // =====================================
    // VERIFY REQUIRED HTML ELEMENTS
    // =====================================

    const requiredIds = [
        'leaveWizardSteps',
        'leaveWizardPrevious',
        'leaveWizardNext',
        'saveLeaveType',
        'leaveWizardError',
        'policyDepartmentChoices',
        'policyDesignationChoices',
        'addLeaveException',
        'leaveExceptionTemplate',
        'leaveEmployeeExceptions',
        'leavePolicySummary',
        'policyAccrualHint',
        'policyCarryForwardFields',
        'leavePolicySearch',
        'leavePolicyStatus',
        'leaveNoMatchingPolicies'
    ];

    const missing = requiredIds.filter(
        id => !byId(id)
    );

    if (missing.length) {

        console.error(
            'Leave wizard: missing HTML elements:',
            missing
        );

        return;
    }

    window.__empLeaveWizardReady = true;


    // =====================================
    // PREPARE SEARCHABLE DROPDOWNS
    // =====================================

    function preparePickers() {

        for (const id of [
            'policyDepartmentChoices',
            'policyDesignationChoices'
        ]) {

            const box = byId(id);

            const input = box.querySelector(
                '[data-search-target]'
            );

            const list = box.querySelector(
                '.leave-choice-list'
            );

            if (!input || !list) continue;

            // Support original and updated HTML.

            if (!input.closest('.leave-group-picker')) {

                const picker =
                    document.createElement('div');

                picker.className = 'leave-group-picker';

                const oldField = input.closest(
                    '.leave-field'
                );

                list.before(picker);

                picker.append(input, list);

                if (oldField) oldField.remove();
            }

            const picker = input.closest('.leave-group-picker');

if (picker && !picker.querySelector('.leave-dropdown-trigger')) {

    const trigger = document.createElement('button');

    trigger.type = 'button';

    trigger.className = 'leave-dropdown-trigger';

    trigger.textContent =
        id === 'policyDepartmentChoices'
            ? 'Select departments'
            : 'Select designations';

    trigger.setAttribute('aria-expanded', 'false');

    picker.prepend(trigger);

    trigger.addEventListener('click', () => {

        const isOpen = picker.classList.toggle(
            'dropdown-open'
        );

        trigger.setAttribute(
            'aria-expanded',
            String(isOpen)
        );

        if (isOpen) {
            input.value = '';
            filterChoices();
            input.focus();
        }

    });

}

            if (!box.querySelector(
                '.leave-selected-summary'
            )) {

                const summary =
                    document.createElement('div');

                summary.className =
                    'leave-selected-summary';

                box.append(summary);
            }
        }
    }


    // =====================================
    // UNSAVED DATA TRACKING
    // =====================================

    function snapshot() {

        if (!form()) return '';

        return JSON.stringify(

            Array.from(
                new FormData(form()).entries()
            ).filter(
                ([key]) => key !== 'csrf_token'
            )

        );
    }


    function dirty() {

        return !!form() && (

            forcedDirty ||

            snapshot() !== baseline

        );
    }


    // =====================================
    // DISPLAY VALIDATION ERRORS
    // =====================================

    function error(message = '') {

        const el = byId('leaveWizardError');

        el.textContent = message;

        el.hidden = !message;
    }


    // =====================================
    // WIZARD STEP NAVIGATION
    // =====================================

    function showStep(n) {

        step = Math.max(
            0,
            Math.min(3, n)
        );

        form().querySelectorAll(
            '[data-panel]'
        ).forEach(panel => {

            panel.hidden =
                Number(panel.dataset.panel) !== step;

        });

        form().querySelectorAll(
            '[data-step]'
        ).forEach(btn => {

            const i = Number(btn.dataset.step);

            btn.classList.toggle(
                'active',
                i === step
            );

            btn.classList.toggle(
                'completed',
                i < step
            );

            if (i === step) {

                btn.setAttribute(
                    'aria-current',
                    'step'
                );

            } else {

                btn.removeAttribute('aria-current');
            }

            btn.querySelector(
                '.leave-step-number'
            ).textContent =

                i < step
                    ? '✓'
                    : String(i + 1);

        });

        byId('leaveWizardPrevious').hidden =
            step === 0;

        byId('leaveWizardNext').hidden =
            step === 3;

        byId('saveLeaveType').hidden =
            step !== 3;

        if (step === 3) {

            updateSummary();
        }
    }


    // =====================================
    // CONDITIONAL FORM FIELDS
    // =====================================

    function toggleField(
        name,
        enabled,
        required = false
    ) {

        const el = field(name);

        el.disabled = !enabled;

        el.required = enabled && required;

        el.closest(
            '[data-policy-field]'
        ).hidden = !enabled;
    }


    // =====================================
    // ENTITLEMENT CONFIGURATION
    // =====================================

    function updateEntitlement() {

        const paid =
            val('is_paid') === '1';

        if (!paid) {

            field('entitlement_type').value =
                'fixed';
        }

        const grant =
            val('entitlement_type') === 'grant';

        if (!paid || grant) {

            field('credit_frequency').value =
                'annual';
        }

        field('entitlement_type').closest(
            '[data-policy-field]'
        ).hidden = !paid;

        field('credit_frequency').closest(
            '[data-policy-field]'
        ).hidden = !paid || grant;


        toggleField(
            'annual_allocation',
            paid && !grant,
            true
        );

        toggleField(
            'maximum_balance',
            paid
        );

        toggleField(
            'prorate_on_joining',
            paid && !grant
        );

        toggleField(
            'allow_carry_forward',
            paid
        );


        const carry =

            paid &&
            checked('allow_carry_forward');


        byId('policyCarryForwardFields').hidden =
            !carry;


        toggleField(
            'max_carry_forward',
            carry,
            true
        );

        field('max_carry_forward').min = '0.01';

        toggleField(
            'carry_forward_expiry_days',
            carry
        );


        // Credit frequency preview

        const periods = {

            annual: 1,

            half_yearly: 2,

            quarterly: 4,

            monthly: 12

        };

        const days = Number(
            val('annual_allocation')
        );

        const count =
            periods[val('credit_frequency')];


        let hint =
            'Unpaid leave has no paid entitlement.';


        if (paid && grant) {

            hint =
                'Grant-based leave requires an approved grant.';

        } else if (
            paid &&
            val('entitlement_type') !== 'fixed'
        ) {

            hint =
                'Entitlement depends on the selected calculation method.';

        } else if (
            paid &&
            count &&
            Number.isFinite(days) &&
            days >= 0
        ) {

            hint =
                `Illustrative credit: ${(days / count).toFixed(2)} days per period (${count} periods/year). Actual credits depend on rounding and eligibility.`;

        } else if (paid) {

            hint =
                'Enter a valid annual allocation and frequency.';
        }


        byId('policyAccrualHint').textContent =
            hint;
    }


    // =====================================
    // DEPARTMENT AND DESIGNATION SCOPES
    // =====================================

    function applyScopes() {

        const deptSelected =

            val('department_scope') ===
                'selected';

        const desigSelected =

            val('designation_scope') ===
                'selected';


        const configurations = [

            [
                'policyDepartmentChoices',
                deptSelected,
                'department_ids',
                'department'
            ],

            [
                'policyDesignationChoices',
                desigSelected,
                'designation_ids',
                'designation'
            ]

        ];


        for (const [
            id,
            active,
            name,
            star
        ] of configurations) {

            const box = byId(id);

            box.hidden = !active;

            box.disabled = !active;


            const mark = box.querySelector(

                '[data-group-star="' +
                star +
                '"]'

            );

            if (mark) {

                mark.hidden = !active;
            }


            group(name).forEach(el => {

                el.disabled =

                    el.dataset.active !== '1' &&
                    !el.checked;

            });

        }

        filterChoices();
    }


    // =====================================
    // GET SELECTED OPTIONS
    // =====================================

    function selected(name) {

        return group(name).filter(

            el =>

                el.checked &&

                !el.matches(':disabled')

        );
    }


    // =====================================
    // SEARCHABLE DROPDOWN FILTERS
    // =====================================

    function filterChoices() {

        const depts = new Set(

            selected('department_ids')
                .map(el => el.value)

        );


        for (const input of form().querySelectorAll(
            '[data-search-target]'
        )) {

            const search = input.value

                .trim()

                .toLowerCase();


            const box = byId(
                input.dataset.searchTarget
            );

            if (!box) continue;


            const labels = box.querySelectorAll(
                '.leave-choice-item'
            );


            const summary = box.querySelector(
                '.leave-selected-summary'
            );


            if (summary) {

                summary.replaceChildren();
            }


            labels.forEach(label => {

                const el = label.querySelector(
                    'input[type="checkbox"]'
                );

                if (!el) return;


                // Designations should belong to
                // the selected departments.

                const outside =

                    box.id ===
                        'policyDesignationChoices' &&

                    val('department_scope') ===
                        'selected' &&

                    !depts.has(
                        label.dataset.departmentId
                    );


                label.hidden =

                    !el.checked &&

                    (
                        outside ||

                        !label.textContent

                            .toLowerCase()

                            .includes(search)
                    );


                el.disabled =

                    !el.checked &&

                    (
                        outside ||

                        el.dataset.active !== '1'
                    );


                // Create selected-item chips.

                if (!summary || !el.checked) return;


                const chip =
                    document.createElement('span');

                chip.className =
                    'leave-selected-chip';


                const name =
                    document.createElement('span');

                name.textContent =

                    label.querySelector('span')
                        ?.textContent.trim()

                    ||

                    label.textContent.trim();


                const remove =
                    document.createElement('button');

                remove.type = 'button';

                remove.textContent = '×';


                remove.setAttribute(

                    'aria-label',

                    'Remove ' + name.textContent

                );


                remove.addEventListener(
                    'click',
                    () => {

                        if (busy || asking) return;

                        el.checked = false;

                        input.focus();

                        el.dispatchEvent(

                            new Event('change', {

                                bubbles: true

                            })

                        );
                    }
                );


                chip.append(name, remove);

                summary.append(chip);

            });

        }

    }


    // =====================================
    // EMPLOYEE EXCEPTIONS
    // =====================================

    function exceptionRows() {

        return Array.from(

            byId('leaveEmployeeExceptions')
                .querySelectorAll(
                    '.leave-exception-row'
                )

        );
    }


    let exceptionFieldCounter = 0;


    function labelExceptions() {

        for (const row of exceptionRows()) {

            for (const label of row.querySelectorAll(
                'label'
            )) {

                const input = label.querySelector(
                    'select, textarea'
                );

                if (!input) continue;


                input.id =

                    'policy_exception_' +

                    (++exceptionFieldCounter);


                label.htmlFor = input.id;


                // Keep the mandatory star
                // beside the field caption.

                label.after(input);

            }

        }

    }


    // =====================================
    // POLICY SUMMARY
    // =====================================

    function updateSummary() {

        const box = byId('leavePolicySummary');

        box.hidden = false;


        const paid =
            val('is_paid') === '1';

        const grant =
            val('entitlement_type') === 'grant';


        const textChoice = name =>

            field(name).selectedOptions[0]
                ?.textContent.trim()

            ||

            'Not selected';


        const lines = [

            `${val('leave_name') || 'Unnamed policy'} (${val('leave_code') || '—'}) — ${textChoice('is_paid')}`,

            `Entitlement: ${paid ? textChoice('entitlement_type') : 'Unpaid'}; ${paid && !grant ? val('annual_allocation') + ' days/year, ' + textChoice('credit_frequency') : 'No annual paid allocation'}`,

            `Departments: ${val('department_scope') === 'all' ? 'All' : selected('department_ids').length + ' selected'}`,

            `Designations: ${val('designation_scope') === 'all' ? 'All' : selected('designation_ids').length + ' selected'}`,

            `Employee exceptions: ${exceptionRows().length}`,

            `Minimum service: ${val('minimum_service_days')} days`,

            `Carry forward: ${paid && checked('allow_carry_forward') ? val('max_carry_forward') + ' days' : 'No'}`,

            `Minimum notice: ${val('minimum_notice_days')} days`

        ];


        box.replaceChildren();


        const heading =
            document.createElement('h4');

        heading.textContent = 'Policy Summary';

        box.append(heading);


        for (const line of lines) {

            const p = document.createElement('p');

            p.textContent = line;

            box.append(p);

        }

    }


    // =====================================
    // STEP VALIDATION
    // =====================================

    function validateStep(n) {

        const panel = form().querySelector(

            `[data-panel="${n}"]`

        );


        let invalid = null;

        let message = '';


        const fail = (el, msg) => {

            if (!invalid) {

                invalid = el;

                message = msg;

            }

        };


        // Validate mandatory and numeric fields.

        for (const el of panel.querySelectorAll(
            'input, select, textarea'
        )) {

            if (
                el.matches(':disabled') ||
                !el.willValidate
            ) continue;


            if (

                !el.validity.valid ||

                (
                    el.required &&

                    typeof el.value === 'string' &&

                    !el.value.trim()
                )

            ) {

                fail(

                    el,

                    el.validationMessage ||

                    'Complete all mandatory fields.'

                );

            }

        }


        // Basic details validation

        if (n === 0) {

            if (!/^[A-Z0-9][A-Z0-9_-]{0,19}$/.test(
                val('leave_code')
            )) {

                fail(

                    field('leave_code'),

                    'Enter a valid leave code.'

                );

            }


            if (

                val('effective_from') &&

                val('effective_until') &&

                val('effective_until') <
                    val('effective_from')

            ) {

                fail(

                    field('effective_until'),

                    'Effective end date cannot be before the start date.'

                );

            }

        }


        // Applicability validation

        if (n === 2) {

            const depts =
                selected('department_ids');

            const desigs =
                selected('designation_ids');


            if (

                val('department_scope') ===
                    'selected' &&

                !depts.length

            ) {

                fail(

                    field('department_scope'),

                    'Select at least one department.'

                );

            }


            if (

                val('designation_scope') ===
                    'selected' &&

                !desigs.length

            ) {

                fail(

                    field('designation_scope'),

                    'Select at least one designation.'

                );

            }


            if (depts.some(
                el => el.dataset.active !== '1'
            )) {

                fail(

                    field('department_scope'),

                    'Remove inactive departments from the selection.'

                );

            }


            if (desigs.some(
                el => el.dataset.active !== '1'
            )) {

                fail(

                    field('designation_scope'),

                    'Remove inactive designations from the selection.'

                );

            }


            const ids = new Set(
                depts.map(el => el.value)
            );


            if (

                val('department_scope') ===
                    'selected' &&

                desigs.some(

                    el => !ids.has(

                        el.closest('label')
                            .dataset.departmentId

                    )

                )

            ) {

                fail(

                    field('designation_scope'),

                    'Selected designations must belong to the selected departments.'

                );

            }


            // Prevent duplicate exceptions.

            const seen = new Set();


            for (const row of exceptionRows()) {

                const employee = row.querySelector(
                    '[name="exception_employee_id"]'
                );

                const mode = row.querySelector(
                    '[name="exception_applicability"]'
                );


                if (

                    employee.value &&

                    seen.has(employee.value)

                ) {

                    fail(

                        employee,

                        'An employee can have only one exception per policy.'

                    );

                }


                seen.add(employee.value);


                if (

                    mode.value === 'include' &&

                    employee.selectedOptions[0]
                        ?.dataset.employmentStatus !==
                            'active'

                ) {

                    fail(

                        employee,

                        'Only active employees can be explicitly included.'

                    );

                }

            }

        }


        // Restrictions validation

        if (

            n === 3 &&

            val('maximum_consecutive_days') &&

            Number(
                val('maximum_consecutive_days')
            ) <

            Number(
                val('minimum_leave_days')
            )

        ) {

            fail(

                field('maximum_consecutive_days'),

                'Maximum consecutive days cannot be less than minimum leave duration.'

            );

        }


        if (invalid) {

            showStep(n);

            error(message);

            invalid.focus();


            if (!invalid.validity.valid) {

                invalid.reportValidity();

            }

            return false;

        }

        return true;

    }


    // =====================================
    // NAVIGATE BETWEEN WIZARD STEPS
    // =====================================

    function navigate(n) {

        error();

        if (n > step) {

            for (let i = 0; i < n; i++) {

                if (!validateStep(i)) return;

            }

        }

        showStep(n);

    }


    // =====================================
    // CONFIGURED POLICY TABLE FILTERS
    // =====================================

    function filterPolicies() {

        const term = byId('leavePolicySearch')

            .value

            .trim()

            .toLowerCase();


        const status =
            byId('leavePolicyStatus').value;


        const rows = Array.from(

            workspace().querySelectorAll(
                '.leave-policy-row'
            )

        );


        let count = 0;


        rows.forEach(row => {

            const matchesSearch =

                `${row.dataset.policyName} ${row.dataset.policyCode}`

                    .toLowerCase()

                    .includes(term);


            const matchesStatus =

                !status ||

                status === row.dataset.status;


            row.hidden =

                !(matchesSearch && matchesStatus);


            if (!row.hidden) count++;

        });


        byId('leaveNoMatchingPolicies').hidden =

            !rows.length || count > 0;

    }


    // =====================================
    // INITIALIZE WIZARD
    // =====================================

    function init(hasErrors = false) {

        form().noValidate = true;


        byId('leaveWizardSteps').hidden = false;

        byId('addLeaveException').hidden = false;


        preparePickers();

        labelExceptions();

        updateEntitlement();

        applyScopes();

        showStep(0);

        filterPolicies();


        baseline = snapshot();

        forcedDirty = hasErrors;

    }


    // =====================================
    // RETAIN DATA POPUP
    // =====================================

    function confirmDiscard() {

        if (!dirty()) {

            return Promise.resolve(true);

        }


        if (asking) {

            return Promise.resolve(false);

        }


        asking = true;


        return new Promise(resolve => {

            const dialog =
                document.createElement('dialog');


            dialog.className =
                'leave-retain-dialog';


            dialog.innerHTML = `

                <div class="leave-retain-content">

                    <h3>Retain Data?</h3>

                    <p>
                        You have unsaved policy changes.
                        Retain them in this form or
                        discard them?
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


            workspace().append(dialog);


            const finish = discard => {

                if (dialog.open) dialog.close();

                dialog.remove();

                asking = false;

                resolve(discard);

            };


            dialog.querySelector(

                '[data-choice="discard"]'

            ).onclick = () => finish(true);


            dialog.querySelector(

                '[data-choice="retain"]'

            ).onclick = () => finish(false);


            dialog.addEventListener(
                'cancel',
                e => {

                    e.preventDefault();

                    finish(false);

                }
            );


            if (
                typeof dialog.showModal ===
                    'function'
            ) {

                dialog.showModal();

            } else {

                finish(

                    confirm(
                        'Discard unsaved policy changes?'
                    )

                );

            }

        });

    }


    // =====================================
    // AJAX STATUS MESSAGE
    // =====================================

    function status(message, success) {

        let el = byId('leavePolicyAjaxStatus');


        if (!el) {

            el = document.createElement('div');

            el.id = 'leavePolicyAjaxStatus';


            workspace().querySelector(
                '.leave-header'
            ).after(el);

        }


        el.className =

            'leave-ajax-status ' +

            (
                success

                    ? 'leave-ajax-success'

                    : 'leave-ajax-error'
            );


        el.setAttribute(

            'role',

            success ? 'status' : 'alert'

        );


        el.textContent = message;

    }


    // =====================================
    // AJAX SAVE AND PAGE REFRESH
    // =====================================

    async function refresh(

        url,

        method = 'GET',

        data = null,

        policySave = false

    ) {

        if (busy) return;


        const old = workspace();


        const filters = [

            byId('leavePolicySearch').value,

            byId('leavePolicyStatus').value

        ];


        const oldStep = step;


        busy = true;

        old.inert = true;

        old.classList.add('leave-loading');

        old.setAttribute('aria-busy', 'true');


        try {

            const target = new URL(
                url,
                location.href
            );


            if (

                target.origin !== location.origin ||

                target.pathname !== path

            ) {

                throw Error(
                    'Invalid request URL.'
                );

            }


            const options = {

                method,

                credentials: 'same-origin',

                cache: 'no-store',

                headers: {
                    Accept: 'text/html'
                }

            };


            if (method === 'POST') {

                options.body = data;

            }


            const response = await fetch(

                target.href,

                options

            );


            const responseUrl = new URL(
                response.url
            );


            if (

                responseUrl.origin !==
                    location.origin ||

                responseUrl.pathname !== path

            ) {

                throw Error(
                    'Session expired or access denied.'
                );

            }


            if (!response.ok) {

                throw Error(
                    'HTTP ' + response.status
                );

            }


            const doc = new DOMParser()

                .parseFromString(

                    await response.text(),

                    'text/html'

                );


            const fresh = doc.getElementById(
                workspaceId
            );


            if (

                !fresh ||

                !fresh.querySelector('#leaveTypeForm')

            ) {

                throw Error(
                    'Leave policy page was not returned.'
                );

            }


            const serverErrors =

                !!fresh.querySelector(

                    '.leave-errors:not(#leaveWizardError)'

                );


            const flashError = doc.querySelector(

                '.notification.error'

            );


            const flashSuccess = doc.querySelector(

                '.notification.success'

            );


            old.replaceWith(fresh);


            history.replaceState(

                null,

                '',

                responseUrl.pathname +
                responseUrl.search

            );


            init(

                policySave &&

                (serverErrors || !!flashError)

            );


            byId('leavePolicySearch').value =
                filters[0];

            byId('leavePolicyStatus').value =
                filters[1];


            filterPolicies();


            if (serverErrors || flashError) {

                status(

                    flashError?.textContent.trim()

                    ||

                    'Please review the displayed validation errors.',

                    false

                );


                if (policySave) {

                    showStep(oldStep);

                }


                fresh.querySelector(

                    '.leave-errors:not(#leaveWizardError)'

                )?.scrollIntoView({

                    block: 'center'

                });


            } else if (flashSuccess) {

                status(

                    flashSuccess.textContent.trim(),

                    true

                );

            } else if (method === 'POST') {

                status(

                    'Request completed. Verify the policy records below.',

                    true

                );

            }


            if (

                method === 'GET' &&

                target.hash === '#leavePolicyCard'

            ) {

                byId('leavePolicyCard')
                    ?.scrollIntoView({

                        block: 'start'

                    });

            }


        } catch (e) {

            status(

                'Unable to refresh policies. ' +

                'Check the records before retrying. ' +

                e.message,

                false

            );


        } finally {

            busy = false;

            old.inert = false;

            old.classList.remove('leave-loading');

            old.removeAttribute('aria-busy');

        }

    }


    // =====================================
    // INPUT EVENTS
    // =====================================

    document.addEventListener('input', e => {

        if (!workspace()?.contains(e.target)) return;


        if (e.target === field('leave_code')) {

            e.target.value =

                e.target.value.toUpperCase();

        }


        if (e.target.id === 'leavePolicySearch') {

            filterPolicies();

        }


        if (e.target.matches('[data-search-target]')) {

            filterChoices();

        }


        if (e.target === field('annual_allocation')) {

            updateEntitlement();

        }


        if (

            step === 3 &&

            form().contains(e.target)

        ) {

            updateSummary();

        }

    });


    // =====================================
    // CHANGE EVENTS
    // =====================================

    document.addEventListener('change', e => {

        if (!workspace()?.contains(e.target)) return;


        if ([

            'policy_is_paid',

            'policy_entitlement_type',

            'policy_credit_frequency',

            'policy_allow_carry_forward'

        ].includes(e.target.id)) {

            updateEntitlement();

        }


        if (

            [

                'policy_department_scope',

                'policy_designation_scope'

            ].includes(e.target.id)

            ||

            [

                'department_ids',

                'designation_ids'

            ].includes(e.target.name)

        ) {

            applyScopes();

        }


        if (e.target.id === 'leavePolicyStatus') {

            filterPolicies();

        }


        if (

            step === 3 &&

            form().contains(e.target)

        ) {

            updateSummary();

        }

    });


    // =====================================
    // BUTTON AND LINK EVENTS
    // =====================================

    document.addEventListener('click', async e => {

        const button = e.target.closest('button');


        if (button && form()?.contains(button)) {

            if (busy || asking) {

                e.preventDefault();

                return;

            }


            if (button.matches('[data-step]')) {

                navigate(
                    Number(button.dataset.step)
                );

            } else if (
                button.id === 'leaveWizardNext'
            ) {

                navigate(step + 1);

            } else if (
                button.id === 'leaveWizardPrevious'
            ) {

                navigate(step - 1);

            } else if (
                button.id === 'addLeaveException'
            ) {

                const fragment =

                    byId('leaveExceptionTemplate')

                        .content

                        .cloneNode(true);


                byId('leaveEmployeeExceptions')
                    .append(fragment);


                labelExceptions();


                exceptionRows()

                    .at(-1)

                    .querySelector('select')

                    .focus();


            } else if (

                button.matches(
                    '.leave-remove-exception'
                )

            ) {

                button.closest(

                    '.leave-exception-row'

                ).remove();

            }

        }


                const link = e.target.closest('a[href]');

        if (
            !link ||
            e.defaultPrevented ||
            e.button !== 0 ||
            e.ctrlKey ||
            e.shiftKey ||
            e.metaKey ||
            e.altKey ||
            link.hasAttribute('download') ||
            (link.target && link.target !== '_self')
        ) {
            return;
        }


        const target = new URL(
            link.href,
            location.href
        );


        if (!['http:', 'https:'].includes(
            target.protocol
        )) {

            return;

        }


        if (busy || asking) {

            e.preventDefault();

            return;

        }


        // Internal leave policy navigation

        if (

            target.origin === location.origin &&

            target.pathname === path

        ) {

            e.preventDefault();


            if (await confirmDiscard()) {

                await refresh(target.href);

            }

        } else if (dirty()) {

            e.preventDefault();


            if (await confirmDiscard()) {

                allowUnload = true;

                location.assign(target.href);

            }

        }

    });


    // =====================================
    // FORM SUBMISSION
    // =====================================

    document.addEventListener('submit', async e => {

        const f = e.target;


        if (!workspace()?.contains(f)) return;


        const saving = f === form();


        if (

            !saving &&

            !f.matches('.leave-status-form')

        ) {

            return;

        }


        e.preventDefault();


        if (busy || asking) return;


        if (saving) {

            error();


            // Prevent early submission.
            // Enter behaves like the Next button.

            if (step < 3) {

                navigate(step + 1);

                return;

            }


            // Validate all four wizard steps.

            for (let i = 0; i < 4; i++) {

                if (!validateStep(i)) {

                    return;

                }

            }

        } else {

            // Handle policy activation
            // and deactivation.

            if (!(await confirmDiscard())) {

                return;

            }


            const action = new FormData(f)
                .get('action');


            const confirmed = confirm(

                `${action === 'activate'
                    ? 'Activate'
                    : 'Deactivate'} this leave policy?`

            );


            if (!confirmed) return;

        }


        if (busy || !f.isConnected) return;


        // Submit through AJAX

        await refresh(

            f.getAttribute('action') || path,

            'POST',

            new FormData(f),

            saving

        );

    });


    // =====================================
    // SEARCH DROPDOWN KEYBOARD EVENTS
    // =====================================

    document.addEventListener('keydown', e => {

        if (!e.target.matches(

            '#leaveTypeForm [data-search-target]'

        )) {

            return;

        }


        // Prevent Enter from submitting
        // the policy while searching.

        if (e.key === 'Enter') {

            e.preventDefault();

        }


        // Close dropdown using Escape.

        if (e.key === 'Escape') {

            e.target.blur();

        }

    });


    // =====================================
    // UNSAVED CHANGES PROTECTION
    // =====================================

    window.addEventListener('beforeunload', e => {

        if (

            !allowUnload &&

            (busy || dirty())

        ) {

            e.preventDefault();

            e.returnValue = '';

        }

    });


    // =====================================
    // INITIALIZE THE WIZARD
    // =====================================

    init(

        !!workspace().querySelector(

            '.leave-errors:not(#leaveWizardError)'

        )

    );


    console.info(

        'EmpManage leave policy wizard initialized.'

    );
document.addEventListener('click', event => {

    document.querySelectorAll(
        '.leave-group-picker.dropdown-open'
    ).forEach(picker => {

        if (!picker.contains(event.target)) {

            picker.classList.remove('dropdown-open');

            picker.querySelector('.leave-dropdown-trigger')
                ?.setAttribute('aria-expanded', 'false');

        }

    });

});
})();

       