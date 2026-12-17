(function () {

    const dropdown = document.getElementById("notificationDropdown");

    if (!dropdown) return;

    const count = document.getElementById("notificationCount");
    const unreadText = document.getElementById("notificationUnreadText");
    const list = document.getElementById("notificationList");
    const markAll = document.getElementById("markAllNotifications");

    const toastContainer = document.getElementById("liveToastContainer");

    const feedUrl = dropdown.dataset.feedUrl;
    const csrfToken = dropdown.dataset.csrfToken;

    let loading = false;
    let refreshPending = false;
    let stopped = false;
    let unreadCount = 0;
    let lastRenderedSignature = null;

    const MAX_VISIBLE_TOASTS = 3;


    // =====================================
    // PREVENT REPEATED NOTIFICATION POPUPS
    // =====================================

    const toastStorageKey = toastContainer?.dataset.userId

        ? "empmanage_seen_notifications_" +
          toastContainer.dataset.userId

        : null;

    let savedNotificationIds = [];

    try {

        if (toastStorageKey) {

            savedNotificationIds = JSON.parse(
                sessionStorage.getItem(toastStorageKey) || "[]"
            );

        }

        if (!Array.isArray(savedNotificationIds)) {

            savedNotificationIds = [];

        }

    } catch (error) {

        savedNotificationIds = [];

    }

    const seenNotificationIds = new Set(
        savedNotificationIds.map(String)
    );


    // =====================================
    // NOTIFICATION ICONS
    // =====================================

    const notificationIcons = {

        general: "fa-bell",
        welcome: "fa-handshake",
        project: "fa-folder-open",
        manager: "fa-users",
        leave: "fa-calendar-check",
        message: "fa-message",
        attendance: "fa-clock",
        payroll: "fa-wallet",
        orientation: "fa-graduation-cap",
        reminder: "fa-clock",
        announcement: "fa-bullhorn",

        file_shared: "fa-file",
        file_revoked: "fa-file-circle-xmark",

        group_added: "fa-users",
        group_removed: "fa-user-minus",
        group_message: "fa-comments",
        group_file: "fa-file",

        mention: "fa-at",
        system: "fa-server"

    };


    // =====================================
    // FORMAT NOTIFICATION TIME
    // =====================================

    function formatTime(value) {

        return new Date(value).toLocaleString("en-IN", {

            day: "numeric",
            month: "short",
            hour: "2-digit",
            minute: "2-digit",
            hour12: true

        });

    }


    // =====================================
    // NOTIFICATION ACTION LABEL
    // =====================================

    function getActionText(notification) {

        switch (notification.type) {

            case "message":
                return "Open Conversation";

            case "file_shared":
                return "View Shared File";

            case "group_added":
            case "group_message":
            case "group_file":
                return "View Groups";

            default:
                return "View Notifications";

        }

    }


    // =====================================
    // BUILD CLICKABLE NOTIFICATION ACTION
    // =====================================

    function buildNotificationAction(notification) {

        const actionText = getActionText(notification);


        // Use secure POST route if available

        if (
            toastContainer?.dataset.openUrl &&
            toastContainer?.dataset.csrfToken
        ) {

            const form = document.createElement("form");

            form.method = "POST";

            form.action = toastContainer.dataset.openUrl;

            form.className = "notification-action-form";


            const csrf = document.createElement("input");

            csrf.type = "hidden";
            csrf.name = "csrf_token";

            csrf.value =
                toastContainer.dataset.csrfToken;


            const notificationId =
                document.createElement("input");

            notificationId.type = "hidden";

            notificationId.name = "notification_id";

            notificationId.value = String(notification.id);


            const button = document.createElement("button");

            button.type = "submit";

            button.className = "live-toast-link";

            button.textContent = actionText;


            form.append(
                csrf,
                notificationId,
                button
            );

            return form;

        }


        // Fallback navigation

        const link = document.createElement("a");

        link.className = "live-toast-link";

        link.textContent = actionText;

        link.href =
            toastContainer?.dataset.notificationsUrl ||
            "/notifications";


        if (notification.type === "message") {

            const url = new URL(

                toastContainer?.dataset.messagesUrl ||
                "/messages",

                window.location.origin

            );

            if (notification.sender_id) {

                url.searchParams.set(
                    "contact_id",
                    notification.sender_id
                );

            }

            link.href = url.href;

        }


        if (notification.type === "file_shared") {

            const url = new URL(

                toastContainer?.dataset.filesUrl ||
                "/files",

                window.location.origin

            );

            if (notification.reference_id) {

                url.searchParams.set(
                    "file_id",
                    notification.reference_id
                );

            }

            link.href = url.href;

        }


        if (
            ["group_added", "group_message", "group_file"]
                .includes(notification.type)
        ) {

            link.href =
                toastContainer?.dataset.messagesUrl ||
                "/messages";

        }

        return link;

    }


    // =====================================
    // DISPLAY EMPTY STATE
    // =====================================

    function showEmpty(message) {

        list.replaceChildren();

        const empty = document.createElement("div");

        empty.className = "notification-empty";

        const icon = document.createElement("i");

        icon.className = "fa-solid fa-bell";

        const text = document.createElement("p");

        text.textContent = message;

        empty.append(icon, text);

        list.appendChild(empty);

    }


    // =====================================
    // DISPLAY LIVE NOTIFICATION POPUP
    // =====================================

    function showNotificationToast(notification) {

        if (!toastContainer) return;


        // Maximum three visible notifications

        while (
            toastContainer.children.length >= MAX_VISIBLE_TOASTS
        ) {

            toastContainer.firstElementChild.remove();

        }


        const toast = document.createElement("div");

        toast.className = "live-notification-toast";


        // Icon

        const iconBox = document.createElement("div");

        iconBox.className = "live-toast-icon";

        const icon = document.createElement("i");

        icon.className = "fa-solid " + (

            notificationIcons[notification.type] ||
            "fa-bell"

        );

        iconBox.appendChild(icon);


        // Notification content

        const content = document.createElement("div");

        content.className = "live-toast-content";


        const title = document.createElement("strong");

        title.textContent =
            notification.title || "New notification";


        const message = document.createElement("p");

        message.textContent =
            notification.message || "";


        const action =
            buildNotificationAction(notification);


        const time = document.createElement("small");

        time.textContent = notification.created_at

            ? formatTime(notification.created_at)

            : "Just now";


        content.append(
            title,
            message,
            action,
            time
        );


        // Close button

        const closeButton = document.createElement("button");

        closeButton.type = "button";

        closeButton.className = "live-toast-close";

        closeButton.textContent = "×";

        closeButton.setAttribute(
            "aria-label",
            "Dismiss notification"
        );


        let dismissTimer;


        function dismissToast() {

            clearTimeout(dismissTimer);

            toast.remove();

        }


        function restartTimer() {

            clearTimeout(dismissTimer);

            dismissTimer = setTimeout(
                dismissToast,
                8000
            );

        }


        closeButton.addEventListener(
            "click",
            dismissToast
        );


        toast.append(
            iconBox,
            content,
            closeButton
        );

        toastContainer.appendChild(toast);


        // Automatically disappear after 8 seconds

        restartTimer();


        // Pause when mouse is over popup

        toast.addEventListener(
            "mouseenter",
            function () {

                clearTimeout(dismissTimer);

            }
        );

        toast.addEventListener(
            "mouseleave",
            function () {

                if (!toast.contains(document.activeElement)) {

                    restartTimer();

                }

            }
        );


        // Pause during keyboard interaction

        toast.addEventListener(
            "focusin",
            function () {

                clearTimeout(dismissTimer);

            }
        );

        toast.addEventListener(
            "focusout",
            function (event) {

                if (
                    !toast.contains(event.relatedTarget) &&
                    !toast.matches(":hover")
                ) {

                    restartTimer();

                }

            }
        );

    }


    // =====================================
    // PROCESS ONLY NEW NOTIFICATIONS
    // =====================================

    function processLiveNotifications(data) {

        if (!toastContainer || document.hidden) return;

        const notifications = data.notifications || [];

        const newNotifications = [];


        notifications.forEach(function (notification) {

            if (notification.id == null) return;

            const id = String(notification.id);


            if (!seenNotificationIds.has(id)) {

                seenNotificationIds.add(id);

                if (!notification.is_read) {

                    newNotifications.push(notification);

                }

            }

        });


        // Save IDs across page navigation

        try {

            if (toastStorageKey) {

                sessionStorage.setItem(

                    toastStorageKey,

                    JSON.stringify(
                        Array.from(seenNotificationIds)
                    )

                );

            }

        } catch (error) {

            console.warn(
                "Unable to save notification history."
            );

        }


        // Display only new unread notifications

        newNotifications
            .slice(0, MAX_VISIBLE_TOASTS)
            .reverse()
            .forEach(showNotificationToast);

    }


    // =====================================
    // RENDER NOTIFICATIONS
    // =====================================

    function renderNotifications(data) {

        processLiveNotifications(data);


        // UPDATE MESSAGE UNREAD COUNT

        const messageCount = document.getElementById(
            "messageUnreadCount"
        );

        const messageLink = document.getElementById(
            "topbarMessagesLink"
        );

        const totalMessages =
            data.message_unread_count || 0;


        if (messageCount) {

            messageCount.hidden = totalMessages === 0;

            messageCount.textContent =
                totalMessages > 99 ? "99+" : totalMessages;

        }


        if (messageLink) {

            messageLink.setAttribute(

                "aria-label",

                "Messages, " +
                totalMessages +
                " unread"

            );

        }


        // UPDATE CONTACT UNREAD COUNTS

        document.dispatchEvent(

            new CustomEvent("empmanage:message-counts", {

                detail:
                    data.message_unread_by_contact || {}

            })

        );


        // UPDATE LATEST MESSAGE PREVIEWS

        document.dispatchEvent(

            new CustomEvent("empmanage:message-previews", {

                detail:
                    data.message_previews || {}

            })

        );


        // UPDATE NOTIFICATION BELL

        unreadCount = data.unread_count || 0;

        count.hidden = unreadCount === 0;

        count.textContent =
            unreadCount > 99 ? "99+" : unreadCount;


        unreadText.textContent = unreadCount === 0

            ? "You're all caught up"

            : unreadCount + " unread notifications";


        markAll.disabled = unreadCount === 0;


        dropdown.querySelector("summary").setAttribute(

            "aria-label",

            "Notifications, " +
            unreadCount +
            " unread"

        );


        const notifications = data.notifications || [];


        // Avoid rebuilding unchanged notifications

        const signature = JSON.stringify(notifications);

        if (
            signature === lastRenderedSignature &&
            list.childElementCount > 0
        ) {

            return;

        }

        lastRenderedSignature = signature;

        list.replaceChildren();


        if (!notifications.length) {

            showEmpty("No notifications yet.");

            return;

        }


        // RENDER INDIVIDUAL NOTIFICATIONS

        notifications.forEach(function (notification) {

            const item = document.createElement("div");

            item.className = "notification-item";


            if (!notification.is_read) {

                item.classList.add(
                    "notification-item-unread"
                );

            }


            // Notification icon

            const iconBox = document.createElement("div");

            iconBox.className = "notification-item-icon";


            const icon = document.createElement("i");

            icon.className = "fa-solid " + (

                notificationIcons[notification.type] ||
                "fa-bell"

            );

            iconBox.appendChild(icon);


            // Notification content

            const content = document.createElement("div");

            content.className =
                "notification-item-content";


            const title = document.createElement("h4");

            title.textContent = notification.title;


            const message = document.createElement("p");

            message.textContent = notification.message;


            const time = document.createElement("small");

            time.textContent = formatTime(
                notification.created_at
            );


            const action =
                buildNotificationAction(notification);


            content.append(
                title,
                message,
                action,
                time
            );


            item.append(iconBox, content);


            // Unread indicator

            if (!notification.is_read) {

                const dot = document.createElement("span");

                dot.className =
                    "notification-unread-dot";

                item.appendChild(dot);

            }

            list.appendChild(item);

        });

    }


    // =====================================
    // FETCH NOTIFICATIONS
    // =====================================

    async function loadNotifications(method = "GET") {

        if (stopped) return;


        if (loading) {

            refreshPending = true;

            return;

        }


        loading = true;

        markAll.disabled = true;


        try {

            const response = await fetch(feedUrl, {

                method: method,

                credentials: "same-origin",

                cache: "no-store",

                headers: {

                    "X-CSRFToken": csrfToken,

                    "Accept": "application/json"

                }

            });


            // STOP ON SESSION EXPIRY

            if (

                response.status === 401 ||

                response.status === 403 ||

                response.redirected

            ) {

                stopped = true;

                count.hidden = true;

                const messageCount =
                    document.getElementById(
                        "messageUnreadCount"
                    );

                if (messageCount) {

                    messageCount.hidden = true;

                }

                if (toastContainer) {

                    toastContainer.replaceChildren();

                }

                unreadText.textContent =
                    "Notifications unavailable";


                showEmpty(
                    "Please sign in again to view notifications."
                );

                return;

            }


            if (!response.ok) {

                throw new Error(
                    "Unable to retrieve notifications."
                );

            }


            const data = await response.json();

            renderNotifications(data);


        } catch (error) {

            console.error(error);

            unreadText.textContent =
                "Unable to refresh notifications";


        } finally {

            loading = false;

            markAll.disabled =
                stopped || unreadCount === 0;


            if (refreshPending && !stopped) {

                refreshPending = false;

                loadNotifications();

            }

        }

    }


    // =====================================
    // MARK ALL AS READ
    // =====================================

    markAll.addEventListener("click", function () {

        if (!loading && !stopped) {

            loadNotifications("POST");

        }

    });


    // =====================================
    // REFRESH WHEN BELL IS OPENED
    // =====================================

    dropdown.addEventListener("toggle", function () {

        if (dropdown.open) {

            loadNotifications();

        }

    });


    // =====================================
    // CLOSE WHEN CLICKING OUTSIDE
    // =====================================

    document.addEventListener("click", function (event) {

        if (!dropdown.contains(event.target)) {

            dropdown.open = false;

        }

    });


    // =====================================
    // CLOSE WHEN ESCAPE IS PRESSED
    // =====================================

    document.addEventListener("keydown", function (event) {

        if (event.key === "Escape") {

            dropdown.open = false;

        }

    });


    // =====================================
    // CONTINUOUS AUTOMATIC REFRESH
    // =====================================

    setInterval(function () {

        if (

            !document.hidden &&

            !stopped &&

            !loading

        ) {

            loadNotifications();

        }

    }, 3000);


    // =====================================
    // REFRESH WHEN RETURNING TO TAB
    // =====================================

    document.addEventListener(

        "visibilitychange",

        function () {

            if (!document.hidden && !stopped) {

                loadNotifications();

            }

        }

    );


    // =====================================
    // SYNCHRONIZE WITH OTHER MODULES
    // =====================================

    document.addEventListener(

        "empmanage:notifications-updated",

        function () {

            loadNotifications();

        }

    );


    // =====================================
    // INITIAL LOAD
    // =====================================

    loadNotifications();

})();