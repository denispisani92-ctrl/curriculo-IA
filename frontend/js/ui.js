// js/ui.js - Utilitários de UI
export class UIUtils {
    static showLoader(show) {
        const loader = document.getElementById('loader');
        loader.style.display = show ? 'flex' : 'none';
        if (show) {
            loader.setAttribute('aria-hidden', 'false');
        } else {
            loader.setAttribute('aria-hidden', 'true');
        }
    }

    static showToast(message, type = 'info') {
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        toast.innerHTML = `
            <span>${message}</span>
            <button class="toast-close" aria-label="Fechar">&times;</button>
        `;
        document.body.appendChild(toast);

        // Auto-remove
        setTimeout(() => {
            if (toast.parentNode) toast.remove();
        }, 5000);

        // Close button
        toast.querySelector('.toast-close').addEventListener('click', () => toast.remove());
    }

    static updateProgress(step, total = 9) {
        const progressBar = document.getElementById('progress');
        const percentage = (step / total) * 100;
        progressBar.style.width = `${percentage}%`;
        progressBar.setAttribute('aria-valuenow', step);
        progressBar.setAttribute('aria-valuemax', total);
    }

    static validateField(field) {
        const value = field.value.trim();
        let isValid = true;
        let message = '';

        if (field.hasAttribute('required') && !value) {
            isValid = false;
            message = 'Campo obrigatório';
        } else if (field.type === 'email' && value && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) {
            isValid = false;
            message = 'Email inválido';
        } else if (field.type === 'tel' && value && !/^\+?[\d\s\-\(\)]+$/.test(value)) {
            isValid = false;
            message = 'Telefone inválido';
        }

        field.classList.toggle('invalid', !isValid);
        field.classList.toggle('valid', isValid && value);

        const errorMsg = field.parentNode.querySelector('.error-msg');
        if (errorMsg) errorMsg.textContent = message;

        return isValid;
    }

    static sanitizeHtml(html) {
        const temp = document.createElement('div');
        temp.textContent = html;
        return temp.innerHTML;
    }

    static escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }
}
