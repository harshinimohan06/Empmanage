(function () {

    const form = document.getElementById(
        "sendNotificationForm"
    );

    const message = document.getElementById(
        "notificationMessage"
    );

    const title = document.getElementById(
        "notificationTitle"
    );

    const recipient = document.getElementById(
        "notificationRecipient"
    );

    const category = document.getElementById(
        "notificationType"
    );

    const counter = document.getElementById(
        "messageCharacterCount"
    );

    let submitting = false;


    // CHARACTER COUNTER

    function updateCounter() {

        counter.textContent = message.value.length;

    }

    message.addEventListener("input", updateCounter);

    updateCounter();


    // SEARCH SENT NOTIFICATIONS

    const search = document.getElementById(
        "sentNotificationSearch"
    );

    search.addEventListener("input", function () {

        const query = search.value.toLowerCase().trim();

        document.querySelectorAll(
            "#sentNotificationRows tr"
        ).forEach(function (row) {

            row.hidden = !row.textContent
                .toLowerCase()
                .includes(query);

        });

    });


    // PREVENT ACCIDENTAL LOSS OF UNSENT MESSAGE

    function hasUnsavedData() {

        return Boolean(

            recipient.value ||

            title.value.trim() ||

            message.value.trim() ||

            category.value !== "general"

        );

    }


    form.addEventListener("submit", function () {

        submitting = true;

    });


    window.addEventListener(
        "beforeunload",

        function (event) {

            if (!submitting && hasUnsavedData()) {

                event.preventDefault();

                event.returnValue = "";

            }

        }
    );

})();