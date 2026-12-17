(function () {

    const form = document.getElementById(
        "createGroupForm"
    );

    if (!form) return;

    const search = document.getElementById(
        "groupMemberSearch"
    );

    const selectedCount = document.getElementById(
        "groupSelectedCount"
    );

    const options = form.querySelectorAll(
        ".group-member-option"
    );

    const checkboxes = form.querySelectorAll(
        'input[name="member_ids"]'
    );

    const createButton = document.getElementById(
        "createGroupButton"
    );

    const groupName = document.getElementById(
        "groupName"
    );

    const noResults = document.getElementById(
        "groupNoResults"
    );

    let submitting = false;


    // UPDATE SELECTED MEMBER COUNT

    function updateSelectedCount() {

        const count = Array.from(checkboxes)
            .filter(item => item.checked)
            .length;

        selectedCount.textContent =
            count + " selected";

        createButton.disabled =
            submitting ||
            count === 0 ||
            count > 100 ||
            !groupName.value.trim();

    }


    checkboxes.forEach(function (checkbox) {

        checkbox.addEventListener(
            "change",
            updateSelectedCount
        );

    });

    groupName.addEventListener(
        "input",
        updateSelectedCount
    );


    // SEARCH MEMBERS

    search.addEventListener("input", function () {

        const query = search.value
            .toLowerCase()
            .trim();

        let visibleCount = 0;

        options.forEach(function (option) {

            const matches = option.textContent
                .toLowerCase()
                .includes(query);

            option.hidden = !matches;

            if (matches) visibleCount++;

        });

        noResults.hidden =
            options.length === 0 || visibleCount > 0;

    });


    // PREVENT DUPLICATE SUBMISSION

    form.addEventListener("submit", function (event) {

        if (submitting || createButton.disabled) {

            event.preventDefault();

            return;

        }

        submitting = true;

        createButton.disabled = true;

        createButton.textContent = "Creating Group...";

    });


    // INITIAL STATE

    updateSelectedCount();

})();