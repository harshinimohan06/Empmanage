/* EmpManage - Leave Balances AJAX Dashboard */

(() => {
    'use strict';

    const root = document.getElementById(
        'leaveBalancesWorkspace'
    );

    if (!root || root.dataset.ajaxReady === '1') return;

    if (
        !window.fetch ||
        !window.AbortController ||
        !window.DOMParser
    ) return;

    root.dataset.ajaxReady = '1';

    let timer;
    let controller;
    let revision = 0;


    // =====================================
    // GET DASHBOARD ELEMENTS
    // =====================================

    const getForm = () =>
        root.querySelector('#leaveBalanceFilters');

    const getResults = () =>
        root.querySelector('.lb-results');


    // =====================================
    // CANCEL PREVIOUS REQUEST
    // =====================================

    function cancelPending() {

        clearTimeout(timer);

        if (controller) {
            controller.abort();
        }

        revision += 1;

    }


    // =====================================
    // BUILD FILTER URL
    // =====================================

    function filterURL(reset = false) {

        const form = getForm();

        const url = new URL(
            form.action,
            location.href
        );

        url.search = '';

        if (reset) {

            url.searchParams.set(
                'year',
                form.elements.namedItem('year').value
            );

        } else {

            for (
                const [key, value] of new FormData(form)
            ) {

                if (
                    typeof value === 'string' &&
                    value.trim() !== ''
                ) {

                    url.searchParams.set(
                        key,
                        value.trim()
                    );

                }

            }

        }

        return url;

    }


    // =====================================
    // AJAX DASHBOARD REFRESH
    // =====================================

    async function refresh(
        url,
        historyMode = 'push'
    ) {

        cancelPending();

        const requestRevision = revision;

        controller = new AbortController();

        const signal = controller.signal;

        root.setAttribute('aria-busy', 'true');


        if (getResults()) {

            getResults().textContent =
                'Updating leave balances...';

        }


        try {

            const response = await fetch(
                url.href,
                {
                    method: 'GET',
                    credentials: 'same-origin',
                    cache: 'no-store',
                    signal
                }
            );


            if (requestRevision !== revision) {
                return;
            }


            // Handle login redirects

            if (response.redirected) {

                const destination = new URL(
                    response.url
                );

                if (
                    destination.origin === location.origin
                ) {

                    location.assign(destination.href);

                    return;

                }

                throw new Error('Unexpected redirect');

            }


            if (!response.ok) {

                throw new Error(
                    `HTTP ${response.status}`
                );

            }


            // Parse returned HTML

            const page = new DOMParser()
                .parseFromString(
                    await response.text(),
                    'text/html'
                );


            if (requestRevision !== revision) {
                return;
            }


            const next = page.getElementById(
                'leaveBalancesWorkspace'
            );


            if (
                !next ||
                !next.querySelector(
                    '#leaveBalanceFilters'
                ) ||
                !next.querySelector(
                    '#leaveBalanceDashboardTable'
                )
            ) {

                throw new Error(
                    'Leave balance dashboard not found'
                );

            }


            // =====================================
            // PRESERVE KEYBOARD FOCUS
            // =====================================

            const active = document.activeElement;

            const focused = root.contains(active)
                ? active
                : null;

            const focusId = focused && focused.id;


            const focusApply = focused &&
                focused.matches(
                    '#leaveBalanceFilters button[type="submit"]'
                );


            const focusReset = focused &&
                focused.matches(
                    '#leaveBalanceFilters .lb-filter-actions a'
                );


            const searchFocused =
                focusId === 'lbSearch';


            const caret = searchFocused
                ? focused.selectionStart
                : null;


            const selectionEnd = searchFocused
                ? focused.selectionEnd
                : null;


            const scrollLeft = root.querySelector(
                '.lb-table-wrap'
            )?.scrollLeft || 0;


            // =====================================
            // REPLACE DASHBOARD CONTENT
            // =====================================

            root.replaceChildren(

                ...Array.from(

                    next.childNodes,

                    node => document.importNode(
                        node,
                        true
                    )

                )

            );

delete root.dataset.ajaxError;
            // Restore table scroll position

            const tableWrap = root.querySelector(
                '.lb-table-wrap'
            );

            if (tableWrap) {

                tableWrap.scrollLeft = scrollLeft;

            }


            // Restore keyboard focus

            let replacement = focusId

                ? document.getElementById(focusId)

                : null;


            if (focusApply) {

                replacement = root.querySelector(
                    '#leaveBalanceFilters button[type="submit"]'
                );

            }


            if (focusReset) {

                replacement = root.querySelector(
                    '#leaveBalanceFilters .lb-filter-actions a'
                );

            }


            if (
                replacement &&
                root.contains(replacement)
            ) {

                replacement.focus({
                    preventScroll: true
                });


                if (
                    searchFocused &&
                    caret !== null &&
                    typeof replacement.setSelectionRange
                        === 'function'
                ) {

                    replacement.setSelectionRange(
                        caret,
                        selectionEnd
                    );

                }

            }


            // =====================================
            // UPDATE BROWSER URL
            // =====================================

            if (url.href !== location.href) {

                if (historyMode === 'push') {

                    history.pushState(
                        null,
                        '',
                        url.href
                    );

                }


                if (historyMode === 'replace') {

                    history.replaceState(
                        null,
                        '',
                        url.href
                    );

                }

            }


        } catch (error) {


            if (
                error.name === 'AbortError' ||
                requestRevision !== revision
            ) {

                return;

            }


            if (historyMode === 'none') {

                location.reload();

                return;

            }


            console.error(
                'Leave balances refresh failed:',
                error
            );
            root.dataset.ajaxError = '1';


            if (getResults()) {

                getResults().textContent =
                    'Could not refresh balances. ' +
                    'Previous results are shown. ' +
                    'Click Apply to retry.';

            }


        } finally {


            if (requestRevision === revision) {

                root.removeAttribute('aria-busy');

                controller = null;

            }

        }

    }


    // =====================================
    // APPLY FILTERS
    // =====================================

    root.addEventListener('submit', event => {

        if (
            event.defaultPrevented ||
            event.target.id !== 'leaveBalanceFilters'
        ) {

            return;

        }

        event.preventDefault();

        refresh(filterURL());

    });


    // =====================================
    // LIVE EMPLOYEE SEARCH
    // =====================================

    root.addEventListener('input', event => {

        if (event.target.id !== 'lbSearch') {
            return;
        }

        cancelPending();

        timer = setTimeout(() => {

            refresh(
                filterURL(),
                'replace'
            );

        }, 400);

    });


    // =====================================
    // AUTOMATIC DROPDOWN FILTERING
    // =====================================

    root.addEventListener('change', event => {

        if (
            !event.target.matches(
                '#leaveBalanceFilters select'
            )
        ) {

            return;

        }

        refresh(filterURL());

    });


    // =====================================
    // RESET FILTERS
    // =====================================

    root.addEventListener('click', event => {

        const link = event.target.closest(
            '#leaveBalanceFilters .lb-filter-actions a'
        );


        if (
            !link ||
            event.defaultPrevented ||
            event.button !== 0 ||
            event.ctrlKey ||
            event.metaKey ||
            event.shiftKey ||
            event.altKey
        ) {

            return;

        }


        event.preventDefault();

        refresh(filterURL(true));

    });


    // =====================================
    // BROWSER BACK AND FORWARD NAVIGATION
    // =====================================

    window.addEventListener('popstate', () => {

        const form = getForm();

        if (
            !form ||
            location.pathname !==
                new URL(form.action).pathname
        ) {

            return;

        }

        refresh(
            new URL(location.href),
            'none'
        );

    });

})();