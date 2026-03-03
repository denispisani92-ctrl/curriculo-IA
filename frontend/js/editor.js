// js/editor.js - Editor WYSIWYG
export class EditorManager {
    constructor(containerId) {
        this.container = document.getElementById(containerId);
        this.init();
    }

    init() {
        this.container.innerHTML = `
            <div class="editor-toolbar">
                <button type="button" data-command="bold" title="Negrito"><strong>B</strong></button>
                <button type="button" data-command="italic" title="Italico"><em>I</em></button>
                <button type="button" data-command="underline" title="Sublinhado"><u>U</u></button>
                <button type="button" data-command="insertUnorderedList" title="Lista">Lista</button>
                <button type="button" data-command="insertOrderedList" title="Lista Numerada">1. Lista</button>
                <button type="button" data-command="justifyLeft" title="Alinhar a esquerda">Esq</button>
                <button type="button" data-command="justifyCenter" title="Centralizar">Centro</button>
                <button type="button" data-command="justifyRight" title="Alinhar a direita">Dir</button>
            </div>
            <div class="editor-content" contenteditable="true" id="editor-content"></div>
        `;

        this.content = document.getElementById("editor-content");
        this.bindEvents();
    }

    bindEvents() {
        this.container.addEventListener("click", e => {
            const button = e.target.closest("[data-command]");
            if (!button) return;
            e.preventDefault();
            const command = button.getAttribute("data-command");
            document.execCommand(command, false, null);
            this.content.focus();
        });
    }

    setContent(html) {
        this.content.innerHTML = html;
    }

    getContent() {
        return this.content.innerHTML;
    }

    getTextContent() {
        return this.content.textContent || this.content.innerText || "";
    }
}
