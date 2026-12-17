(function () {

    "use strict";

    function markRequiredFields() {

        const requiredLabels = new Set();

        const fields = document.querySelectorAll(
            "input[required], select[required], textarea[required]"
        );

        fields.forEach(field => {

            // Ignore hidden and disabled fields

            if (
                field.type === "hidden" ||
                field.matches(":disabled")
            ) {
                return;
            }

            // Find the labels associated with the field

            Array.from(field.labels || []).forEach(label => {

                requiredLabels.add(label);

            });

        });


        // Remove outdated required indicators

        document.querySelectorAll(
            ".emp-required-label"
        ).forEach(label => {

            if (!requiredLabels.has(label)) {

                label.classList.remove(
                    "emp-required-label"
                );

            }

        });


        // Add indicators to mandatory fields

        requiredLabels.forEach(label => {

            const labelText = label.textContent.trim();

            // Avoid duplicate stars

            if (labelText.endsWith("*")) {

                label.classList.remove(
                    "emp-required-label"
                );

                return;

            }

            label.classList.add(
                "emp-required-label"
            );

        });

    }


    // Initial page load

    markRequiredFields();


    // Support AJAX content and dynamically required fields

    let scheduled = false;

    const observer = new MutationObserver(() => {

        if (scheduled) return;

        scheduled = true;

        requestAnimationFrame(() => {

            markRequiredFields();

            scheduled = false;

        });

    });


    observer.observe(document.body, {

        childList: true,

        subtree: true,

        attributes: true,

        attributeFilter: [
            "required",
            "disabled",
            "type",
            "for",
            "id"
        ]

    });

})();