// -------------------------------------------------------------------
// Project: ICT Analyzer Pro
// Module: login_session.js — چیپ کاربر، خروج و تغییر رمز در صفحهٔ اصلی
// Version: 27.23
// -------------------------------------------------------------------
// فقط وقتی ماژول ورود فعال و کاربر وارد شده باشد کاری می‌کند؛
// در حالت عادی (ورود خاموش) هیچ تغییری در ظاهر برنامه ایجاد نمی‌شود.

(function () {
    'use strict';

    var ADMIN_ONLY_SELECTORS = [
        '[onclick*="confirmDelete()"]',
        '[onclick*="addFolder()"]'
    ];

    var session = null;

    function api(url, options) {
        var opts = options || {};
        opts.credentials = 'same-origin';
        opts.headers = Object.assign({
            'Content-Type': 'application/json',
            'X-Login-Token': session ? session.csrf_token || '' : '',
            'X-Requested-With': 'XMLHttpRequest'
        }, opts.headers || {});
        return fetch(url, opts).then(function (response) {
            return response.json().catch(function () { return {}; }).then(function (data) {
                return { ok: response.ok, status: response.status, data: data };
            });
        });
    }

    function roleLabel(role) {
        return role === 'admin' ? 'مدیر' : 'اپراتور';
    }

    function applyRole(me) {
        if (!me || me.role === 'admin') return;
        ADMIN_ONLY_SELECTORS.forEach(function (selector) {
            document.querySelectorAll(selector).forEach(function (element) {
                element.classList.add('is-hidden-by-role');
            });
        });
    }

    function closeMenu(chip) {
        chip.classList.remove('is-open');
        var trigger = chip.querySelector('.ict-userchip__trigger');
        if (trigger) trigger.setAttribute('aria-expanded', 'false');
    }

    function buildMenu(chip, me) {
        var menu = document.createElement('div');
        menu.className = 'ict-userchip__menu';
        menu.setAttribute('role', 'menu');

        var meta = document.createElement('div');
        meta.className = 'ict-userchip__meta';
        meta.textContent = me.username + ' · ' + roleLabel(me.role);
        menu.appendChild(meta);

        var changeBtn = document.createElement('button');
        changeBtn.type = 'button';
        changeBtn.setAttribute('role', 'menuitem');
        var keyIcon = document.createElement('i');
        keyIcon.className = 'fa-solid fa-key';
        keyIcon.setAttribute('aria-hidden', 'true');
        changeBtn.appendChild(keyIcon);
        changeBtn.appendChild(document.createTextNode(' تغییر رمز عبور'));
        changeBtn.addEventListener('click', function () {
            closeMenu(chip);
            openChangePassword(me);
        });
        menu.appendChild(changeBtn);

        var logoutBtn = document.createElement('button');
        logoutBtn.type = 'button';
        logoutBtn.className = 'is-danger';
        logoutBtn.setAttribute('role', 'menuitem');
        var outIcon = document.createElement('i');
        outIcon.className = 'fa-solid fa-right-from-bracket';
        outIcon.setAttribute('aria-hidden', 'true');
        logoutBtn.appendChild(outIcon);
        logoutBtn.appendChild(document.createTextNode(' خروج از حساب'));
        logoutBtn.addEventListener('click', function () {
            logoutBtn.disabled = true;
            api('/api/auth/logout', { method: 'POST', body: '{}' })
                .then(function (result) {
                    window.location.replace((result.data && result.data.redirect) || '/login');
                })
                .catch(function () {
                    window.location.replace('/login');
                });
        });
        menu.appendChild(logoutBtn);

        return menu;
    }

    function renderChip(me) {
        var toolbar = document.querySelector('.toolbar');
        if (!toolbar) return;

        var chip = document.createElement('div');
        chip.className = 'ict-userchip';
        chip.setAttribute('role', 'button');
        chip.setAttribute('tabindex', '0');
        chip.setAttribute('aria-haspopup', 'true');
        chip.setAttribute('aria-expanded', 'false');
        chip.setAttribute('aria-label', 'حساب کاربری: ' + me.username);

        var avatar = document.createElement('span');
        avatar.className = 'ict-userchip__avatar';
        avatar.textContent = (me.username || '?').charAt(0).toUpperCase();

        var name = document.createElement('span');
        name.className = 'ict-userchip__name ict-userchip__trigger';
        name.textContent = me.username;

        var badge = document.createElement('span');
        badge.className = 'ict-userchip__role' + (me.role === 'admin' ? ' is-admin' : '');
        badge.textContent = roleLabel(me.role);

        chip.appendChild(avatar);
        chip.appendChild(name);
        chip.appendChild(badge);
        chip.appendChild(buildMenu(chip, me));

        var toggle = function (event) {
            event.stopPropagation();
            var isOpen = chip.classList.toggle('is-open');
            chip.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
        };
        chip.addEventListener('click', toggle);
        chip.addEventListener('keydown', function (event) {
            if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                toggle(event);
            } else if (event.key === 'Escape') {
                closeMenu(chip);
            }
        });

        document.addEventListener('click', function () { closeMenu(chip); });
        toolbar.appendChild(chip);
    }

    function field(labelText, id, autocomplete) {
        var wrap = document.createElement('div');
        wrap.className = 'login-field';

        var label = document.createElement('label');
        label.className = 'login-label';
        label.htmlFor = id;
        label.textContent = labelText;

        var inputWrap = document.createElement('div');
        inputWrap.className = 'login-input-wrap';

        var icon = document.createElement('i');
        icon.className = 'fa-solid fa-lock login-field-icon';
        icon.setAttribute('aria-hidden', 'true');

        var input = document.createElement('input');
        input.className = 'login-input';
        input.type = 'password';
        input.id = id;
        input.autocomplete = autocomplete;
        input.dir = 'ltr';
        input.required = true;

        var toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.className = 'login-toggle';
        toggle.setAttribute('aria-label', 'نمایش رمز');
        toggle.setAttribute('aria-pressed', 'false');
        var eye = document.createElement('i');
        eye.className = 'fa-regular fa-eye';
        eye.setAttribute('aria-hidden', 'true');
        toggle.appendChild(eye);
        toggle.addEventListener('click', function () {
            var willShow = input.type === 'password';
            input.type = willShow ? 'text' : 'password';
            toggle.setAttribute('aria-pressed', willShow ? 'true' : 'false');
            eye.className = willShow ? 'fa-regular fa-eye-slash' : 'fa-regular fa-eye';
            input.focus({ preventScroll: true });
        });

        inputWrap.appendChild(icon);
        inputWrap.appendChild(input);
        inputWrap.appendChild(toggle);
        wrap.appendChild(label);
        wrap.appendChild(inputWrap);
        return { wrap: wrap, input: input };
    }

    function openChangePassword(me) {
        var overlay = document.createElement('div');
        overlay.className = 'modal-overlay active';

        var modal = document.createElement('div');
        modal.className = 'modal-content';

        var header = document.createElement('div');
        header.className = 'modal-header';
        var title = document.createElement('span');
        title.textContent = 'تغییر رمز عبور';
        header.appendChild(title);
        var close = document.createElement('i');
        close.className = 'fa-solid fa-xmark close-btn';
        close.setAttribute('aria-label', 'بستن');
        header.appendChild(close);

        var body = document.createElement('div');
        body.className = 'modal-body';

        var form = document.createElement('form');
        form.className = 'ict-cp-form';

        var current = field('رمز فعلی', 'ictCurrentPassword', 'current-password');
        var next = field('رمز جدید', 'ictNewPassword', 'new-password');
        var confirm = field('تکرار رمز جدید', 'ictConfirmPassword', 'new-password');
        form.appendChild(current.wrap);
        form.appendChild(next.wrap);
        form.appendChild(confirm.wrap);

        var message = document.createElement('div');
        message.className = 'login-error';
        message.setAttribute('role', 'alert');
        form.appendChild(message);

        var submit = document.createElement('button');
        submit.type = 'submit';
        submit.className = 'login-submit';
        var submitLabel = document.createElement('span');
        submitLabel.textContent = 'ذخیرهٔ رمز جدید';
        submit.appendChild(submitLabel);
        form.appendChild(submit);

        var showMessage = function (text, kind) {
            message.textContent = text || '';
            message.classList.toggle('is-success', kind === 'success');
        };

        var closeModal = function () {
            overlay.remove();
            document.removeEventListener('keydown', onKey);
        };

        var onKey = function (event) {
            if (event.key === 'Escape') closeModal();
        };

        close.addEventListener('click', closeModal);
        overlay.addEventListener('click', function (event) {
            if (event.target === overlay) closeModal();
        });
        document.addEventListener('keydown', onKey);

        form.addEventListener('submit', function (event) {
            event.preventDefault();
            if (submit.disabled) return;
            if (!current.input.value) {
                showMessage('رمز فعلی را وارد کنید.');
                current.input.focus();
                return;
            }
            if (next.input.value.length < 8) {
                showMessage('رمز جدید باید حداقل ۸ کاراکتر باشد.');
                next.input.focus();
                return;
            }
            if (next.input.value !== confirm.input.value) {
                showMessage('تکرار رمز جدید یکسان نیست.');
                confirm.input.focus();
                return;
            }

            submit.disabled = true;
            submitLabel.textContent = 'در حال ذخیره...';
            showMessage('');
            api('/api/auth/change_password', {
                method: 'POST',
                body: JSON.stringify({
                    current_password: current.input.value,
                    new_password: next.input.value,
                    confirm_password: confirm.input.value
                })
            }).then(function (result) {
                if (!result.ok) {
                    submit.disabled = false;
                    submitLabel.textContent = 'ذخیرهٔ رمز جدید';
                    showMessage(result.data.error || 'تغییر رمز انجام نشد.');
                    return;
                }
                showMessage(result.data.message || 'رمز عبور تغییر کرد.', 'success');
                setTimeout(closeModal, 900);
            }).catch(function () {
                submit.disabled = false;
                submitLabel.textContent = 'ذخیرهٔ رمز جدید';
                showMessage('ارتباط با سرور برقرار نشد.');
            });
        });

        body.appendChild(form);
        modal.appendChild(header);
        modal.appendChild(body);
        overlay.appendChild(modal);
        document.body.appendChild(overlay);
        current.input.focus({ preventScroll: true });
        void me;
    }

    function boot() {
        fetch('/api/auth/me', {
            credentials: 'same-origin',
            headers: { 'Accept': 'application/json' }
        }).then(function (response) {
            if (!response.ok) return null;
            return response.json();
        }).then(function (me) {
            if (!me || !me.authenticated) return;
            session = me;
            renderChip(me);
            applyRole(me);
        }).catch(function () {
            // ماژول ورود نصب نیست یا سرور در دسترس نیست: صفحه بدون چیپ کار می‌کند.
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }
})();
