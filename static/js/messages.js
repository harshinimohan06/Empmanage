(function () {
    "use strict";
    const byId = id => document.getElementById(id);
    const workspace = byId("messagingWorkspace");
    if (!workspace) return;
    const csrfToken = workspace.dataset.csrfToken;
    const contacts = Array.from(workspace.querySelectorAll(".chat-contact"));
    const contactList = workspace.querySelector(".chat-contact-list");
    const welcome = byId("chatWelcome"), conversation = byId("activeConversation");
    const messageList = byId("chatMessageList"), messageInput = byId("chatMessageInput");
    const messageForm = byId("chatMessageForm"), sendButton = byId("chatSendButton");
    const refreshButton = byId("refreshChat"), errorBox = byId("chatError");
    const fileInput = byId("chatFileInput"), attachButton = byId("chatAttachButton");
    const attachmentPreview = byId("selectedAttachmentPreview");
    const attachmentImage = byId("selectedAttachmentImage"), attachmentIcon = byId("selectedAttachmentIcon");
    const attachmentName = byId("selectedAttachmentName"), attachmentSize = byId("selectedAttachmentSize");
    const removeAttachmentButton = byId("removeSelectedAttachment");
    const MAX_FILE_SIZE = 5 * 1024 * 1024;
    const icons = {pdf:"fa-file-pdf",docx:"fa-file-word",xlsx:"fa-file-excel",png:"fa-file-image",jpg:"fa-file-image",jpeg:"fa-file-image"};
    const imageTypes = ["png", "jpg", "jpeg"];
    let selectedFile = null, previewObjectUrl = null, activeContact = null, pickerContact = null;
    let busy = false, polling = false, loadVersion = 0, lastSignature = "", lastActivity = Date.now(), autoRefreshBlocked = false;

    let historyMessages = [], hasOlder = false;
    let previousScrollTop = 0;

    function showError(message) { errorBox.textContent = message; errorBox.hidden = false; }
    function refreshBadges() { document.dispatchEvent(new Event("empmanage:notifications-updated")); }
    function setBusy(value) {
        busy = value;
        if (value) loadVersion++;
        contacts.forEach(c => { c.disabled = value; });
        [messageInput, sendButton, refreshButton, attachButton, fileInput, removeAttachmentButton].forEach(el => { el.disabled = value; });
    }
    function formatFileSize(bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
        return (bytes / 1048576).toFixed(2) + " MB";
    }
    function extensionOf(name) { return name.split(".").pop().toLowerCase(); }
    function formatTime(value) {
        return new Date(value).toLocaleString("en-IN", {day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",hour12:true});
    }
    function formatPreviewTime(value) {
        const date = new Date(value);
        return date.toDateString() === new Date().toDateString()
            ? date.toLocaleTimeString("en-IN", {hour:"2-digit",minute:"2-digit",hour12:true})
            : date.toLocaleDateString("en-IN", {day:"numeric",month:"short"});
    }
    function filterContacts() {
        const q = byId("chatContactSearch").value.trim().toLowerCase();
        contacts.forEach(c => { c.hidden = !c.textContent.toLowerCase().includes(q); });
    }
    contacts.forEach(c => {
        const time = c.querySelector(".chat-contact-time");
        if (time && time.dateTime) {
            time.textContent = formatPreviewTime(time.dateTime);
            c.dataset.lastTime = String(new Date(time.dateTime).getTime() / 1000);
        }
        const badge = c.querySelector(".chat-contact-unread");
        c.classList.toggle("chat-contact-has-unread", !!badge && !badge.hidden);
    });
    document.addEventListener("empmanage:message-counts", event => {
        const counts = event.detail || {};
        contacts.forEach(c => {
            const badge = c.querySelector(".chat-contact-unread");
            if (!badge) return;
            const count = Number(counts[c.dataset.id] || 0);
            badge.hidden = count === 0;
            badge.textContent = count > 99 ? "99+" : String(count);
            c.classList.toggle("chat-contact-has-unread", count > 0);
        });
    });
    document.addEventListener("empmanage:message-previews", event => {
        const previews = event.detail || {};
        contacts.forEach(c => {
            const preview = previews[c.dataset.id];
            const text = c.querySelector(".chat-contact-preview"), time = c.querySelector(".chat-contact-time");
            if (!text || !time) return;
            text.textContent = preview ? (preview.mine ? "You: " : "") + preview.message : "No messages yet";
            time.textContent = preview ? formatPreviewTime(preview.sent_at) : "";
            if (preview) time.dateTime = preview.sent_at; else time.removeAttribute("datetime");
            time.hidden = !preview;
            c.dataset.lastTime = preview ? String(preview.sort_time) : "0";
        });
        const sorted = [...contacts].sort((a,b) => Number(b.dataset.lastTime || 0) - Number(a.dataset.lastTime || 0));
        const current = Array.from(contactList.querySelectorAll(".chat-contact"));
        if (sorted.some((c,i) => c !== current[i])) sorted.forEach(c => contactList.appendChild(c));
        filterContacts();
    });

    async function apiRequest(url, payload = null) {
        if (!url) throw new Error("Missing request URL. Check the contact button attributes.");
        const options = {credentials:"same-origin",cache:"no-store",headers:{Accept:"application/json"}};
        if (payload !== null) {
            options.method = "POST";
            options.headers["X-CSRFToken"] = csrfToken;
            if (payload instanceof FormData) options.body = payload;
            else { options.headers["Content-Type"] = "application/json"; options.body = JSON.stringify(payload); }
        }
        const response = await fetch(url, options);
        const data = await response.json().catch(() => null);
        if (response.status === 401 || response.redirected) throw Object.assign(new Error("Session expired. Please sign in again."), {status:401});
        if (!response.ok || !data) {
            const fallback = response.status === 413 ? "File exceeds the upload limit." : response.status === 400 ? "Invalid request. Reload the page if your CSRF token expired." : "Unable to complete request (HTTP " + response.status + ").";
            throw Object.assign(new Error(data?.error || fallback), {status:response.status});
        }
        return data;
    }

    function clearSelectedAttachment() {
        selectedFile = null;
        fileInput.value = "";
        attachmentPreview.hidden = true;
        attachmentImage.hidden = true;
        attachmentImage.removeAttribute("src");
        if (previewObjectUrl) URL.revokeObjectURL(previewObjectUrl);
        previewObjectUrl = null;
        messageInput.placeholder = "Type a message...";
        messageInput.maxLength = 5000;
    }
    function showSelectedAttachment(file) {
        clearSelectedAttachment();
        selectedFile = file;
        attachmentName.textContent = file.name;
        attachmentSize.textContent = formatFileSize(file.size);
        attachmentPreview.hidden = false;
        attachmentIcon.hidden = false;
        const ext = extensionOf(file.name);
        attachmentIcon.className = "fa-solid selected-attachment-icon " + (icons[ext] || "fa-file");
        if (imageTypes.includes(ext)) {
            previewObjectUrl = URL.createObjectURL(file);
            attachmentImage.src = previewObjectUrl;
            attachmentImage.hidden = false;
            attachmentIcon.hidden = true;
        }
        messageInput.placeholder = "Add a caption...";
        messageInput.maxLength = 4800;
    }
    attachmentImage.addEventListener("error", () => { attachmentImage.hidden = true; attachmentIcon.hidden = false; });
    attachButton.addEventListener("click", () => {
        if (!activeContact || busy) return;
        pickerContact = activeContact;
        fileInput.value = "";
        fileInput.click();
    });
    fileInput.addEventListener("change", () => {
        const file = fileInput.files[0];
        if (!file || !activeContact || pickerContact !== activeContact || busy) { fileInput.value = ""; return; }
        const ext = extensionOf(file.name);
        if (!Object.prototype.hasOwnProperty.call(icons, ext)) { showError("Unsupported file type."); fileInput.value = ""; return; }
        if (!file.size || file.size > MAX_FILE_SIZE) { showError("Select a non-empty file no larger than 5 MB."); fileInput.value = ""; return; }
        errorBox.hidden = true;
        showSelectedAttachment(file);
    });
    removeAttachmentButton.addEventListener("click", () => { if (!busy) { clearSelectedAttachment(); messageInput.focus(); } });

    function formatChatDate(value) {
        const date = new Date(value), today = new Date(), yesterday = new Date();
        yesterday.setDate(yesterday.getDate() - 1);
        if (date.toDateString() === today.toDateString()) return "Today";
        if (date.toDateString() === yesterday.toDateString()) return "Yesterday";
        return date.toLocaleDateString("en-IN", {day:"numeric",month:"long",year:"numeric"});
    }
    function renderMessages(messages, preserve = false) {
        const signature = JSON.stringify([activeContact.dataset.id, messages, hasOlder, new Date().toDateString()]);
        const first = !messageList.childElementCount;
        if (!first && signature === lastSignature) return;
        lastSignature = signature;
        const oldTop = messageList.scrollTop;
        const nearBottom = messageList.scrollHeight - oldTop - messageList.clientHeight < 100;
        const listTop = messageList.getBoundingClientRect().top;
        const anchor = Array.from(messageList.querySelectorAll("[data-message-id]"))
            .find(row => row.getBoundingClientRect().bottom > listTop);
        const anchorId = anchor?.dataset.messageId;
        const anchorOffset = anchor ? anchor.getBoundingClientRect().top - listTop : 0;
        messageList.replaceChildren();
        if (!messages.length) {
            const empty = document.createElement("p"); empty.className = "chat-empty-message";
            empty.textContent = "No messages yet. Start a conversation!"; messageList.appendChild(empty); return;
        }
        if (hasOlder) {
            const wrapper = document.createElement("div"); wrapper.className = "chat-history-toolbar";
            const button = document.createElement("button"); button.type = "button";
            button.className = "chat-load-older"; button.textContent = "↑ Load older messages";
            button.addEventListener("click", loadOlderMessages);
            wrapper.appendChild(button); messageList.appendChild(wrapper);
        }
        let previousDate = null;
        messages.forEach(message => {
            const currentDate = new Date(message.sent_at).toDateString();
            if (currentDate !== previousDate) {
                const separator = document.createElement("div"); separator.className = "chat-date-separator";
                const label = document.createElement("span"); label.textContent = formatChatDate(message.sent_at);
                separator.appendChild(label); messageList.appendChild(separator); previousDate = currentDate;
            }
            const row = document.createElement("div"); row.className = "chat-message-row " + (message.mine ? "chat-outgoing" : "chat-incoming");
            row.dataset.messageId = message.id;
            const bubble = document.createElement("div"); bubble.className = "chat-message-bubble";
            const text = document.createElement("p"); text.textContent = message.message;
            if (message.attachment) {
                const a = message.attachment, ext = extensionOf(a.filename);
                const card = document.createElement("div"); card.className = "chat-file-card";
                const icon = document.createElement("i"); icon.className = "fa-solid chat-file-icon " + (icons[ext] || "fa-file") + " " + ({pdf:"file-pdf",docx:"file-word",xlsx:"file-excel",png:"file-image",jpg:"file-image",jpeg:"file-image"}[ext] || "");
                const info = document.createElement("div"); info.className = "chat-file-info";
                const name = document.createElement("strong"); name.textContent = a.filename;
                const size = document.createElement("small"); size.textContent = ext.toUpperCase() + " · " + formatFileSize(a.file_size);
                info.append(name, size); card.append(icon, info);
                if (a.download_url) {
                    const download = document.createElement("a"); download.className = "chat-file-download";
                    const url = new URL(a.download_url, location.origin);
                    if (url.origin === location.origin && /^https?:$/.test(url.protocol)) {
                        download.href = url.href; download.title = "Download attachment"; download.setAttribute("aria-label", "Download " + a.filename);
                        const symbol = document.createElement("i"); symbol.className = "fa-solid fa-download"; download.appendChild(symbol); card.appendChild(download);
                    }
                }
                if (imageTypes.includes(ext) && a.preview_url) {
                    const url = new URL(a.preview_url, location.origin);
                    if (url.origin === location.origin && /^https?:$/.test(url.protocol)) {
                        const image = document.createElement("img"); image.className = "chat-received-image";
                        image.alt = a.filename; image.loading = "lazy";
                        image.addEventListener("error", () => { image.hidden = true; });
                        image.src = url.href; bubble.appendChild(image);
                    }
                }
                bubble.appendChild(card);
                const prefix = "[File] " + a.filename + "\n";
                text.textContent = a.caption ?? (message.message.startsWith(prefix) ? message.message.slice(prefix.length) : "");
                text.hidden = !text.textContent;
            }
            const meta = document.createElement("div"); meta.className = "chat-message-meta";
            const time = document.createElement("span"); time.textContent = formatTime(message.sent_at); meta.appendChild(time);
            if (message.mine) {
                const status = document.createElement("i"); status.className = message.is_read ? "fa-solid fa-check-double chat-read" : "fa-solid fa-check chat-sent"; status.title = message.is_read ? "Read" : "Sent"; meta.appendChild(status);
            }
            bubble.append(text, meta); row.appendChild(bubble); messageList.appendChild(row);
        });
        if (first || (!preserve && nearBottom)) {
            messageList.scrollTop = messageList.scrollHeight;
        } else {
            const nextAnchor = Array.from(messageList.querySelectorAll("[data-message-id]"))
                .find(row => row.dataset.messageId === anchorId);
            if (nextAnchor) {
                messageList.scrollTop += nextAnchor.getBoundingClientRect().top - listTop - anchorOffset;
            } else {
                messageList.scrollTop = oldTop;
            }
        }
        previousScrollTop = messageList.scrollTop;
    }
    async function loadConversation(background = false) {
        if (!activeContact || (background && busy)) return;
        if (!background) autoRefreshBlocked = false;
        const contact = activeContact, version = ++loadVersion;
        const current = () => activeContact === contact && loadVersion === version && !(background && busy);
        try {
            const data = await apiRequest(contact.dataset.url);
            if (!current()) return;
            if (!Array.isArray(data.messages)) throw new Error("Invalid conversation response.");
            // Refresh the latest page while preserving already-loaded older history.
            const known = new Set(historyMessages.map(m => m.id));
            const overlaps = data.messages.some(m => known.has(m.id));
            if (!historyMessages.length || !overlaps) {
                // A long idle period can leave a gap; restart from the latest page.
                historyMessages = data.messages;
                hasOlder = Boolean(data.has_more);
            } else {
                const firstNewId = data.messages[0].id;
                const boundary = historyMessages.findIndex(m => m.id === firstNewId);
                if (boundary >= 0) {
                    historyMessages = [...historyMessages.slice(0, boundary), ...data.messages];
                    if (boundary === 0) hasOlder = Boolean(data.has_more);
                } else {
                    // A new page can extend before the loaded window (e.g. after deletion).
                    historyMessages = data.messages;
                    hasOlder = Boolean(data.has_more);
                }
            }
            renderMessages(historyMessages); errorBox.hidden = true;
            const ids = data.messages.filter(m => !m.mine && !m.is_read).map(m => m.id);
            if (ids.length && current() && !document.hidden && document.hasFocus()) {
                await apiRequest(contact.dataset.url, {action:"read",message_ids:ids});
                refreshBadges();
            }
        } catch (err) {
            if (!current()) return;
            if (err.status === 401 || err.status === 403) { autoRefreshBlocked = true; messageList.replaceChildren(); lastSignature = ""; historyMessages = []; hasOlder = false; }
            throw err;
        }
    }
    async function loadOlderMessages() {
        if (busy || !activeContact || !hasOlder || !historyMessages.length || autoRefreshBlocked) return;
        const contact = activeContact;
        const url = new URL(contact.dataset.url, location.origin);
        url.searchParams.set("before", historyMessages[0].id);
        setBusy(true); errorBox.hidden = true;
        const button = messageList.querySelector(".chat-load-older");
        if (button) { button.disabled = true; button.textContent = "Loading older messages…"; }
        try {
            const data = await apiRequest(url.href);
            if (activeContact !== contact) return;
            if (!Array.isArray(data.messages)) throw new Error("Invalid conversation response.");
            const known = new Set(historyMessages.map(m => m.id));
            const older = data.messages.filter(m => !known.has(m.id));
            historyMessages = [...older, ...historyMessages];
            hasOlder = Boolean(data.has_more) && older.length > 0;
            renderMessages(historyMessages, true);
            const ids = older.filter(m => !m.mine && !m.is_read).map(m => m.id);
            if (ids.length && !document.hidden && document.hasFocus()) {
                await apiRequest(contact.dataset.url, {action:"read",message_ids:ids});
                refreshBadges();
            }
        } catch (err) {
            if (err.status === 401 || err.status === 403) {
                autoRefreshBlocked = true; historyMessages = []; hasOlder = false;
                messageList.replaceChildren(); lastSignature = "";
            }
            showError(err.message);
        } finally {
            setBusy(false);
            const currentButton = messageList.querySelector(".chat-load-older");
            if (currentButton) { currentButton.disabled = false; currentButton.textContent = "↑ Load older messages"; }
        }
    }
    messageList.addEventListener("scroll", () => {
        const top = messageList.scrollTop;
        const scrollingUp = top < previousScrollTop;
        previousScrollTop = top;
        if (scrollingUp && top <= 40 && !busy && hasOlder) loadOlderMessages();
    }, {passive:true});
    contacts.forEach(contact => contact.addEventListener("click", async () => {
        if (busy || contact === activeContact) return;
        if ((messageInput.value.trim() || selectedFile) && !confirm("Discard your unsent message or attachment and switch conversations?")) return;
        messageInput.value = ""; clearSelectedAttachment(); errorBox.hidden = true;
        activeContact = contact;
        historyMessages = []; hasOlder = false; previousScrollTop = 0;
        contacts.forEach(c => c.classList.toggle("active-chat-contact", c === contact));
        byId("activeChatName").textContent = contact.dataset.name;
        byId("activeChatRole").textContent = contact.dataset.role;
        byId("activeChatAvatar").textContent = contact.dataset.name.charAt(0).toUpperCase();
        welcome.hidden = true; conversation.hidden = false; messageList.replaceChildren(); lastSignature = "";
        setBusy(true);
        try { await loadConversation(); } catch (err) { showError(err.message); } finally { setBusy(false); messageInput.focus(); }
    }));
    messageForm.addEventListener("submit", async event => {
        event.preventDefault();
        if (busy || !activeContact) return;
        const message = messageInput.value.trim();
        if (!message && !selectedFile) return;
        if (selectedFile && message.length > 4800) { showError("File caption cannot exceed 4800 characters."); return; }
        setBusy(true); errorBox.hidden = true;
        try {
            if (selectedFile) {
                const formData = new FormData(); formData.append("file", selectedFile); formData.append("caption", message);
                const data = await apiRequest(activeContact.dataset.uploadUrl, formData);
                if (!data.success) throw new Error(data.error || "File upload failed.");
            } else {
                const data = await apiRequest(activeContact.dataset.url, {action:"send",message});
                if (!data.success) throw new Error(data.error || "Message send failed.");
            }
            messageInput.value = ""; clearSelectedAttachment(); refreshBadges();
            try { await loadConversation(); messageList.scrollTop = messageList.scrollHeight; }
            catch (err) { showError("Message sent, but the chat could not refresh. " + err.message); }
        } catch (err) { showError(err.message + " Check the conversation before retrying."); }
        finally { setBusy(false); messageInput.focus(); }
    });
    messageInput.addEventListener("keydown", event => {
        if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); messageForm.requestSubmit(); }
    });
    refreshButton.addEventListener("click", async () => {
        if (busy || !activeContact) return;
        setBusy(true); errorBox.hidden = true;
        try { await loadConversation(); refreshBadges(); } catch (err) { showError(err.message); } finally { setBusy(false); }
    });
    byId("chatContactSearch").addEventListener("input", filterContacts);
    window.addEventListener("beforeunload", event => { if (messageInput.value.trim() || selectedFile) { event.preventDefault(); event.returnValue = ""; } });
    ["pointerdown","pointermove","keydown","scroll"].forEach(name => document.addEventListener(name, () => { lastActivity = Date.now(); }, {passive:true,capture:true}));
   async function refreshActiveChat() {

    if (
        !activeContact ||
        busy ||
        polling ||
        autoRefreshBlocked ||
        document.hidden
    ) return;

    polling = true;

    try {

        await loadConversation(true);

    } catch (err) {

        showError(err.message);

    } finally {

        polling = false;

    }

}
    setInterval(refreshActiveChat, 3000);
    window.addEventListener("focus", () => { lastActivity = Date.now(); refreshActiveChat(); });
    document.addEventListener("visibilitychange", () => { if (!document.hidden) { lastActivity = Date.now(); refreshActiveChat(); } });
    const requested = new URLSearchParams(location.search).get("contact_id");
    if (requested) {
        const contact = contacts.find(c => c.dataset.id === requested);
        if (contact) contact.click(); else welcome.querySelector("p").textContent = "This conversation is no longer available.";
    }
})();
