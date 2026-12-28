([site, user, secret, prefix]) => {
    if (window !== top || !isSecureContext || location.origin !== site ||
        location.protocol !== "https:" || document.visibilityState !== "visible") return false;
    const visible = el => {
        const rect = el.getBoundingClientRect();
        return el.isConnected && !el.disabled && !el.readOnly && !el.closest("[hidden],[inert]") &&
            el.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}) &&
            rect.width >= 24 && rect.height >= 12;
    };
    const fields = [...document.querySelectorAll('input[type="password" i]')].filter(visible);
    if (fields.length !== 1) return false;
    const pass = fields[0], form = pass.form;
    if (pass.value || pass.autocomplete.includes("new-password") || !form ||
        form.querySelector('input[autocomplete~="new-password"]')) return false;
    const safe = () => location.origin === site && pass.form === form && visible(pass) &&
        new URL(form.action, document.baseURI).origin === site &&
        ![...form.querySelectorAll("[formaction]")].some(b=>new URL(b.formAction,document.baseURI).origin!==site);
    if (!safe()) return false;
    const names = [...form.elements].filter(el=>el instanceof HTMLInputElement &&
        ["email","text","tel"].includes(el.type) && !el.autocomplete.includes("one-time-code") &&
        visible(el) && (el.compareDocumentPosition(pass)&Node.DOCUMENT_POSITION_FOLLOWING));
    const name=names.find(el=>el.autocomplete.includes("username")) || (names.length===1?names[0]:null);
    if (names.length && !name) return false;
    if (prefix != null) {
        if (!name || name !== globalThis.__chrustLoginInput || name.value !== prefix) return false;
        delete globalThis.__chrustLoginInput;
    } else if (name && name.value && !user.toLowerCase().startsWith(name.value.toLowerCase())) return false;
    const write=(el,value)=>{
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,value);
        el.dispatchEvent(new Event("input",{bubbles:true}));
        el.dispatchEvent(new Event("change",{bubbles:true}));
    };
    if (name && user && name.value !== user) write(name,user);
    if (name && (!visible(name) || name.form !== form || name.value !== user)) return false;
    if (!safe() || pass.type!=="password" || pass.value) return false;
    write(pass,secret);
    return true;
}
