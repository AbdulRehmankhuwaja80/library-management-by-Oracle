document.addEventListener("DOMContentLoaded", function () {
    // Confirmation prompts for destructive or sensitive forms
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
        form.addEventListener("submit", function (event) {
            const msg = form.getAttribute("data-confirm") || "Are you sure you want to proceed?";
            if (!window.confirm(msg)) {
                event.preventDefault();
            }
        });
    });

    // Keep messages visible until the reader dismisses them.
    document.querySelectorAll('.btn-close').forEach(button => {
        if (!button.getAttribute('aria-label')) button.setAttribute('aria-label', 'Dismiss message');
    });
    document.querySelectorAll('.table-responsive table').forEach(table => {
        const headings = Array.from(table.querySelectorAll('thead th')).map(th => th.textContent.trim());
        table.querySelectorAll('tbody tr').forEach(row => {
            Array.from(row.children).forEach((cell, index) => cell.dataset.label = headings[index] || '');
        });
    });
    document.querySelectorAll('label:not([for])').forEach((label, index) => {
        const control = label.parentElement.querySelector('input:not([type=hidden]),select,textarea');
        if (control) {
            if (!control.id) control.id = `field-${index}`;
            label.htmlFor = control.id;
        }
    });
    document.querySelectorAll('[data-picker]').forEach(container => {
        const input = container.querySelector('[data-picker-search]');
        const select = container.querySelector('[data-picker-select]');
        const more = container.querySelector('[data-picker-more]');
        const status = container.querySelector('[data-picker-status]');
        select.addEventListener('change', () => {
            if (select.id === 'user_id' || select.id === 'copy_id') {
                const linked = document.getElementById('reservation_id');
                if (linked) linked.value = '';
            }
        });
        let page = 1, timer, controller, revision = 0;
        async function search(append = false) {
            if (controller) controller.abort();
            controller = new AbortController();
            const current = ++revision;
            const nextPage = append ? page + 1 : 1;
            const url = new URL(container.dataset.picker, window.location.origin);
            url.searchParams.set('q', input.value);
            url.searchParams.set('page', nextPage);
            const member = document.getElementById('user_id');
            if (member) url.searchParams.set('user_id', member.value);
            status.textContent = 'Searching…';
            more.disabled = true;
            try {
                const response = await fetch(url, {signal: controller.signal, headers: {'Accept': 'application/json'}});
                if (!response.ok || response.redirected) throw new Error('lookup');
                const data = await response.json();
                if (current !== revision) return;
                if (!append) select.replaceChildren(new Option('Choose a result…', '0'));
                const existing = new Set(Array.from(select.options, option => option.value));
                data.items.forEach(item => {
                    if (!existing.has(String(item.id))) select.add(new Option(item.label, item.id));
                });
                page = nextPage;
                more.hidden = !data.has_more;
                if (!append && data.items.length === 1) select.value = String(data.items[0].id);
                status.textContent = data.items.length ? `${select.options.length - 1} results. Choose one below.${data.has_more ? ' More results available.' : ''}` : 'No matches. Try a name, title, or exact code.';
                if (!append) select.dispatchEvent(new Event('change', {bubbles: true}));
            } catch (error) {
                if (error.name !== 'AbortError' && current === revision) status.textContent = 'Search is unavailable. Check your connection or sign in again, then retry.';
            } finally {
                if (current === revision) more.disabled = false;
            }
        }
        input.addEventListener('input', () => {
            clearTimeout(timer);
            ++revision;
            if (controller) controller.abort();
            select.replaceChildren(new Option('Choose a result…', '0'));
            more.hidden = true;
            timer = setTimeout(() => search(), 250);
        });
        input.addEventListener('keydown', event => {
            if (event.key === 'Enter') { event.preventDefault(); clearTimeout(timer); search(); }
        });
        more.addEventListener('click', () => search(true));
        if (container.dataset.picker.endsWith('/copies')) {
            document.getElementById('user_id')?.addEventListener('change', () => { clearTimeout(timer); search(); });
        }
    });
});
