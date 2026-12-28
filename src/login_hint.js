(() => {
    if (window !== top || location.protocol !== "https:" || !isSecureContext ||
        document.visibilityState !== "visible") return "";
    const input = document.activeElement;
    if (!(input instanceof HTMLInputElement) || !["email","text","tel"].includes(input.type) ||
        input.autocomplete.includes("one-time-code") || input.readOnly || input.disabled ||
        !input.value || input.value.length > 256 || !input.form) return "";
    const form = input.form;
    const visible = el => el.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}) &&
        el.offsetWidth >= 24 && el.offsetHeight >= 12 && !el.closest("[hidden],[inert]");
    if (!visible(input) || new URL(form.action,document.baseURI).origin !== location.origin ||
        form.querySelector('[autocomplete~="new-password"]')) return "";
    const passwords = [...document.querySelectorAll('input[type="password" i]')].filter(visible);
    if (passwords.length !== 1 || passwords[0].form !== form || passwords[0].value ||
        !(input.compareDocumentPosition(passwords[0]) & Node.DOCUMENT_POSITION_FOLLOWING)) return "";
    const candidates = [...form.elements].filter(el => el instanceof HTMLInputElement &&
        ["email","text","tel"].includes(el.type) && !el.autocomplete.includes("one-time-code") &&
        visible(el) && (el.compareDocumentPosition(passwords[0]) & Node.DOCUMENT_POSITION_FOLLOWING));
    const name = candidates.find(el => el.autocomplete.includes("username")) ||
        (candidates.length === 1 ? candidates[0] : null);
    if (name !== input) return "";
    globalThis.__chrustLoginInput = input;
    return input.value;
})()
