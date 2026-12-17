(function () {
    let busy = false;
    const workspaceId = 'timesheetReviewWorkspace';
    const current = () => document.getElementById(workspaceId);
    function showStatus(message, kind) {
        const workspace = current();
        if (!workspace) return;
        let box = workspace.querySelector('.tsr-ajax-message');
        if (!box) {
            box = document.createElement('div');
            workspace.querySelector('.tsr-header').after(box);
        }
        box.className = 'tsr-ajax-message tsr-' + kind;
        box.setAttribute('role', kind === 'error' ? 'alert' : 'status');
        box.textContent = message;
    }
    document.addEventListener('submit', async function (event) {
        const form = event.target;
        if (form.id !== 'timesheetReviewForm') return;
        event.preventDefault();
        if (busy) return;
        const decision = event.submitter && event.submitter.value;
        if (!['approved', 'rejected'].includes(decision)) return;
        if (decision === 'rejected' && !form.elements.remarks.value.trim()) {
            showStatus('Enter a reason for rejection.', 'error');
            form.elements.remarks.focus();
            return;
        }
        if (!confirm(decision === 'approved' ? 'Approve this timesheet?' : 'Reject and return this timesheet for correction?')) return;
        const data = new FormData(form);
        data.set('decision', decision);
        const old = current();
        busy = true;
        old.setAttribute('aria-busy', 'true');
        old.inert = true;
        try {
            const response = await fetch(form.action, {method:'POST', body:data, credentials:'same-origin', cache:'no-store', headers:{Accept:'text/html'}});
            const finalUrl = new URL(response.url);
            if (finalUrl.origin !== location.origin || finalUrl.pathname !== location.pathname || !response.ok) {
                throw new Error('Review request could not be confirmed (HTTP ' + response.status + '). Check the saved status before retrying.');
            }
            const parsed = new DOMParser().parseFromString(await response.text(), 'text/html');
            const replacement = parsed.getElementById(workspaceId);
            if (!replacement) throw new Error('Unexpected server response. Check the saved status before retrying.');
            const flash = parsed.querySelector('.main-content > .notification.success');
            old.replaceWith(replacement);
            history.replaceState(history.state, '', finalUrl.href + '#tsr-detail');
            document.querySelectorAll('.main-content > .notification').forEach(el => el.remove());
            if (replacement.querySelector('.tsr-error')) {
                replacement.querySelector('.tsr-error').scrollIntoView({block:'center'});
            } else if (response.redirected && flash) {
                showStatus(flash.textContent.trim(), 'success');
            } else {
                showStatus('Check the timesheet status before retrying.', 'error');
            }
        } catch (error) {
            showStatus(error.message, 'error');
        } finally {
            old.inert = false;
            old.removeAttribute('aria-busy');
            busy = false;
        }
    });
    window.addEventListener('beforeunload', function (event) {
        const form = document.getElementById('timesheetReviewForm');
        if (busy || (form && form.elements.remarks.value.trim())) {
            event.preventDefault();
            event.returnValue = '';
        }
    });
})();
