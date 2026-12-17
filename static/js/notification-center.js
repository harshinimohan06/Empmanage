(function () {

    let loading = false;

    const errorBox = document.getElementById(
        "notificationCenterError"
    );


    async function updateNotificationCenter(url, options = {}) {

        const section = document.getElementById(
            "notificationCenterSection"
        );

        if (!section || loading) return;

        loading = true;

        errorBox.hidden = true;

        section.classList.add("notification-center-loading");

        section.setAttribute("aria-busy", "true");


        try {

            const response = await fetch(url, {

                ...options,

                credentials: "same-origin",

                cache: "no-store"

            });


            if (
                response.status === 401 ||
                response.status === 403
            ) {

                throw new Error(
                    "Access denied or session expired. Please sign in again."
                );

            }


            if (!response.ok) {

                throw new Error(
                    "Unable to update notifications."
                );

            }


            const html = await response.text();

            const parser = new DOMParser();

            const newDocument = parser.parseFromString(
                html,
                "text/html"
            );


            const updatedSection = newDocument.getElementById(
                "notificationCenterSection"
            );


            if (!updatedSection) {

                // Handle redirects such as an expired session

                if (
                    response.redirected &&
                    new URL(response.url).origin === location.origin
                ) {

                    window.location.href = response.url;

                    return;

                }

                throw new Error(
                    "Unable to load the notification center."
                );

            }


            section.replaceWith(updatedSection);


            history.replaceState(
                null,
                "",
                response.url
            );


            // Refresh the notification bell

            document.dispatchEvent(
                new Event("empmanage:notifications-updated")
            );


        } catch (error) {

            errorBox.textContent = error.message;

            errorBox.hidden = false;

        } finally {

            loading = false;

            const currentSection = document.getElementById(
                "notificationCenterSection"
            );

            if (currentSection) {

                currentSection.classList.remove(
                    "notification-center-loading"
                );

                currentSection.removeAttribute("aria-busy");

            }

        }

    }


    // HANDLE PAGINATION AND RESET LINKS

    document.addEventListener("click", function (event) {

        const link = event.target.closest(
            "#notificationCenterSection .notification-page-link"
        );

        if (
            !link ||
            event.defaultPrevented ||
            event.ctrlKey ||
            event.metaKey ||
            event.shiftKey ||
            event.altKey
        ) return;

        event.preventDefault();

        updateNotificationCenter(link.href);

    });


    // HANDLE SEARCH AND MARK-AS-READ FORMS

    document.addEventListener("submit", function (event) {

        const form = event.target;

        if (!form.closest("#notificationCenterSection")) {

            return;

        }

        event.preventDefault();

        if (loading) return;


        const formData = new FormData(form);

        if (form.method.toUpperCase() === "GET") {

            const url = new URL(form.action);

            url.search = new URLSearchParams(
                formData
            ).toString();

            updateNotificationCenter(url.href);

        } else {

            updateNotificationCenter(form.action, {

                method: "POST",

                body: formData

            });

        }

    });


    // AUTOMATICALLY APPLY STATUS FILTER

    document.addEventListener("change", function (event) {

        if (
            event.target.matches(
                "#notificationFilterForm select"
            )
        ) {

            event.target.form.requestSubmit();

        }

    });

})();