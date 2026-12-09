// -------------------------------------------------------------------
// Project: ICT Analyzer Pro
// Module: login.js — رفتار صفحهٔ ورود (اعتبارسنجی، نمایش رمز، پیام خطا)
// Version: 27.23
// -------------------------------------------------------------------

(function () {
    'use strict';

    var body = document.body;
    var meta = document.querySelector('meta[name="login-token"]');
    var csrfToken = meta ? meta.getAttribute('content') || '' : '';
    var minPassword = parseInt(body.dataset.minPassword || '8', 10);

    var errorBox = document.getElementById('loginError');
    var submitBtn = document.getElementById('loginSubmit');
    var spinner = document.getElementById('loginSpinner');
    var submitLabel = submitBtn ? submitBtn.querySelector('.login-submit-label') : null;

    function showMessage(text, kind) {
        if (!errorBox) return;
        errorBox.textContent = '';
        errorBox.classList.toggle('is-success', kind === 'success');
        if (!text) return;
        var icon = document.createElement('i');
        icon.className = kind === 'success'
            ? 'fa-solid fa-circle-check'
            : 'fa-solid fa-circle-exclamation';
        icon.setAttribute('aria-hidden', 'true');
        errorBox.appendChild(icon);
        errorBox.appendChild(document.createTextNode(' ' + text));
    }

    function setInvalid(input, isInvalid) {
        if (!input) return;
        if (isInvalid) input.setAttribute('aria-invalid', 'true');
        else input.removeAttribute('aria-invalid');
    }

    function setBusy(isBusy, label) {
        if (!submitBtn) return;
        submitBtn.disabled = isBusy;
        if (spinner) spinner.hidden = !isBusy;
        var icon = submitBtn.querySelector('.login-submit-icon');
        if (icon) icon.style.display = isBusy ? 'none' : '';
        if (submitLabel && label) submitLabel.textContent = label;
    }

    function shake() {
        if (!submitBtn) return;
        submitBtn.classList.remove('shake');
        // اجبار به شروع دوبارهٔ انیمیشن
        void submitBtn.offsetWidth;
        submitBtn.classList.add('shake');
        setTimeout(function () { submitBtn.classList.remove('shake'); }, 400);
    }

    async function postJSON(url, payload) {
        var response = await fetch(url, {
            method: 'POST',
            credentials: 'same-origin',
            headers: {
                'Content-Type': 'application/json',
                'X-Login-Token': csrfToken,
                'X-Requested-With': 'XMLHttpRequest'
            },
            body: JSON.stringify(payload)
        });
        var data = {};
        try { data = await response.json(); } catch (err) { data = {}; }
        return { ok: response.ok, status: response.status, data: data };
    }

    // --- نمایش/پنهان‌سازی رمز ---
    document.querySelectorAll('.login-toggle').forEach(function (button) {
        button.addEventListener('click', function () {
            var input = document.getElementById(button.dataset.toggle);
            if (!input) return;
            var willShow = input.type === 'password';
            input.type = willShow ? 'text' : 'password';
            button.setAttribute('aria-pressed', willShow ? 'true' : 'false');
            var icon = button.querySelector('i');
            if (icon) icon.className = willShow ? 'fa-regular fa-eye-slash' : 'fa-regular fa-eye';
            input.focus({ preventScroll: true });
        });
    });

    // --- هشدار Caps Lock ---
    function bindCapsLock(input, hint) {
        if (!input || !hint) return;
        var update = function (event) {
            if (typeof event.getModifierState !== 'function') return;
            hint.hidden = !event.getModifierState('CapsLock');
        };
        ['keydown', 'keyup'].forEach(function (name) { input.addEventListener(name, update); });
        input.addEventListener('blur', function () { hint.hidden = true; });
    }

    // --- فرم ورود ---
    var loginForm = document.getElementById('loginForm');
    if (loginForm) {
        var userInput = document.getElementById('username');
        var passInput = document.getElementById('password');
        bindCapsLock(passInput, document.getElementById('capsHint'));

        loginForm.addEventListener('submit', async function (event) {
            event.preventDefault();
            if (submitBtn && submitBtn.disabled) return;

            var username = (userInput.value || '').trim();
            var password = passInput.value || '';
            setInvalid(userInput, false);
            setInvalid(passInput, false);

            if (!username) {
                showMessage('نام کاربری را وارد کنید.');
                setInvalid(userInput, true);
                userInput.focus();
                shake();
                return;
            }
            if (!password) {
                showMessage('رمز عبور را وارد کنید.');
                setInvalid(passInput, true);
                passInput.focus();
                shake();
                return;
            }

            setBusy(true, 'در حال ورود...');
            showMessage('');
            try {
                var result = await postJSON('/api/auth/login', {
                    username: username,
                    password: password,
                    next: body.dataset.next || '',
                    csrf_token: csrfToken
                });

                if (!result.ok) {
                    showMessage(result.data.error || 'ورود ناموفق بود.');
                    setInvalid(passInput, true);
                    passInput.value = '';
                    passInput.focus();
                    shake();
                    if (result.data.reload) {
                        setTimeout(function () { window.location.reload(); }, 1500);
                    }
                    return;
                }

                if (result.data.csrf_token) csrfToken = result.data.csrf_token;
                window.location.replace(result.data.redirect || '/');
            } catch (err) {
                showMessage('ارتباط با سرور برقرار نشد؛ دوباره تلاش کنید.');
            } finally {
                setBusy(false, 'ورود به برنامه');
            }
        });
    }

    // --- فرم تغییر رمز (اولین ورود) ---
    var passwordForm = document.getElementById('passwordForm');
    if (passwordForm) {
        var currentInput = document.getElementById('currentPassword');
        var newInput = document.getElementById('newPassword');
        var confirmInput = document.getElementById('confirmPassword');
        var strengthBar = document.getElementById('strengthBar');
        var strengthText = document.getElementById('strengthText');
        var defaultHint = strengthText ? strengthText.textContent : '';

        if (newInput) newInput.focus({ preventScroll: true });

        var scoreOf = function (value) {
            var score = 0;
            if (value.length >= minPassword) score += 1;
            if (value.length >= Math.max(12, minPassword + 4)) score += 1;
            if (/[a-z]/.test(value) && /[A-Z]/.test(value)) score += 1;
            if (/\d/.test(value)) score += 1;
            if (/[^A-Za-z0-9]/.test(value)) score += 1;
            return Math.min(4, score);
        };

        if (newInput) {
            newInput.addEventListener('input', function () {
                var value = newInput.value;
                if (!strengthBar || !strengthText) return;
                strengthBar.className = 'login-strength level-' + scoreOf(value);
                if (!value) {
                    strengthText.textContent = defaultHint;
                } else {
                    var labels = ['ضعیف', 'ضعیف', 'متوسط', 'خوب', 'قوی'];
                    strengthText.textContent = 'قدرت رمز: ' + labels[scoreOf(value)];
                }
            });
        }

        passwordForm.addEventListener('submit', async function (event) {
            event.preventDefault();
            if (submitBtn && submitBtn.disabled) return;

            var newValue = newInput.value || '';
            var confirmValue = confirmInput.value || '';
            var currentValue = currentInput ? (currentInput.value || '') : '';

            [newInput, confirmInput, currentInput].forEach(function (input) {
                setInvalid(input, false);
            });

            if (newValue.length < minPassword) {
                showMessage('رمز جدید باید حداقل ' + minPassword + ' کاراکتر باشد.');
                setInvalid(newInput, true);
                newInput.focus();
                shake();
                return;
            }
            if (newValue !== confirmValue) {
                showMessage('تکرار رمز جدید یکسان نیست.');
                setInvalid(confirmInput, true);
                confirmInput.focus();
                shake();
                return;
            }

            setBusy(true, 'در حال ذخیره...');
            showMessage('');
            try {
                var result = await postJSON('/api/auth/change_password', {
                    current_password: currentValue,
                    new_password: newValue,
                    confirm_password: confirmValue
                });

                if (!result.ok) {
                    showMessage(result.data.error || 'تغییر رمز انجام نشد.');
                    shake();
                    if (result.data.reload) {
                        setTimeout(function () { window.location.reload(); }, 1500);
                    }
                    return;
                }

                showMessage(result.data.message || 'رمز عبور تغییر کرد.', 'success');
                setBusy(true, 'ذخیره شد');
                setTimeout(function () {
                    window.location.replace(result.data.redirect || '/');
                }, 900);
            } catch (err) {
                showMessage('ارتباط با سرور برقرار نشد؛ دوباره تلاش کنید.');
                setBusy(false, 'ذخیرهٔ رمز جدید');
            }
        });
    }
})();
