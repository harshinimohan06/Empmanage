(function () {

    const form = document.getElementById("shareFileForm");

    if (!form) return;

    const fileInput = document.getElementById("sharedFileInput");

    const filename = document.getElementById(
        "sharedSelectedFilename"
    );

    const fileError = document.getElementById("sharedFileError");

    const section = document.getElementById("fileRecipientSection");

    const search = document.getElementById("fileRecipientSearch");

    const countLabel = document.getElementById("fileRecipientCount");

    const selectAll = document.getElementById(
        "selectAllFileRecipients"
    );

    const options = Array.from(
        form.querySelectorAll(".group-member-option")
    );

    const checkboxes = Array.from(
        form.querySelectorAll('input[name="recipient_ids"]')
    );

    const scopes = form.querySelectorAll(
        'input[name="share_scope"]'
    );

    const shareButton = document.getElementById("shareFileButton");

    const MAX_SIZE = 5 * 1024 * 1024;

    const extensions = [
        "pdf", "docx", "xlsx",
        "png", "jpg", "jpeg"
    ];

    let submitting = false;


    function getScope() {

        return form.querySelector(
            'input[name="share_scope"]:checked'
        )?.value || "selected";

    }


    function getVisibleCheckboxes() {

        return options
            .filter(option => !option.hidden)
            .map(option =>
                option.querySelector('input[type="checkbox"]')
            );

    }


    // UPDATE SELECTION COUNT

    function updateCount() {

        const count = checkboxes.filter(
            item => item.checked
        ).length;

        countLabel.textContent = count + " selected";

        const visible = getVisibleCheckboxes();

        const checkedVisible = visible.filter(
            item => item.checked
        ).length;

        selectAll.checked =
            visible.length > 0 &&
            checkedVisible === visible.length;

        selectAll.indeterminate =
            checkedVisible > 0 &&
            checkedVisible < visible.length;

        selectAll.disabled = visible.length === 0;

        shareButton.disabled =
            submitting ||
            !fileInput.files.length ||
            (getScope() === "selected" && count === 0);

    }


    // FILE SELECTION

    fileInput.addEventListener("change", function () {

        const file = fileInput.files[0];

        fileError.hidden = true;

        filename.textContent = "Choose a file";

        if (!file) {

            updateCount();
            return;

        }

        const extension = file.name
            .split(".")
            .pop()
            .toLowerCase();

        if (!extensions.includes(extension)) {

            fileError.textContent = "Unsupported file type.";

        } else if (file.size === 0) {

            fileError.textContent = "Empty files are not allowed.";

        } else if (file.size > MAX_SIZE) {

            fileError.textContent = "File must not exceed 5 MB.";

        } else {

            filename.textContent =
                file.name + " (" +
                (file.size / 1024).toFixed(1) + " KB)";

            updateCount();
            return;

        }

        fileError.hidden = false;

        fileInput.value = "";

        updateCount();

    });


    // SEARCH RECIPIENTS

    search.addEventListener("input", function () {

        const query = search.value.toLowerCase().trim();

        options.forEach(function (option) {

            option.hidden = !option.textContent
                .toLowerCase()
                .includes(query);

        });

        updateCount();

    });


    // SELECT ALL VISIBLE RECIPIENTS

    selectAll.addEventListener("change", function () {

        getVisibleCheckboxes().forEach(function (checkbox) {

            checkbox.checked = selectAll.checked;

        });

        updateCount();

    });


    checkboxes.forEach(function (checkbox) {

        checkbox.addEventListener("change", updateCount);

    });


    // CHANGE SHARING SCOPE

    function updateScope() {

        const selected = getScope() === "selected";

        section.hidden = !selected;

        checkboxes.forEach(function (checkbox) {

            checkbox.disabled = !selected;

        });

        updateCount();

    }


    scopes.forEach(function (radio) {

        radio.addEventListener("change", updateScope);

    });


    // CONFIRM FILE SHARING

    form.addEventListener("submit", function (event) {

        if (submitting || shareButton.disabled) {

            event.preventDefault();
            return;

        }

        const scope = getScope();

        const count = checkboxes.filter(
            item => item.checked
        ).length;

        let message;

        if (scope === "all") {

            message = "Share this file with everyone eligible?";

        } else if (scope === "team") {

            message = "Share this file with your entire team?";

        } else {

            message = "Share this file with " +
                count + " selected recipient(s)?";

        }

        if (!confirm(message)) {

            event.preventDefault();
            return;

        }

        submitting = true;

        shareButton.disabled = true;

        shareButton.textContent = "Sharing File...";

    });


    // INITIAL STATE

    updateScope();

})();