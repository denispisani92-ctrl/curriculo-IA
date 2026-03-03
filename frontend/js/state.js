// js/state.js - Estado global da aplicação
export class AppState {
    constructor() {
        this.currentStep = 1;
        this.zeroMode = false;
        this.usuario = {
            nome: '',
            cidade: '',
            telefone: '',
            email: '',
            semEmail: false,
            escolaridade: '',
            nivelEscolar: '',
            vagas: [],
            salario: '',
            experiencias: [{ cargo: '', empresa: '', periodo: '', descricao: '' }],
            atividadeInformal: false,
            descInformal: '',
            habilidades: [],
            cursosExtras: '',
            modeloId: null
        };
        this.modelos = [];
        this.curriculoHtml = '';
        this.curriculoPdfUrl = '';
        this.historico = [];
        this.clearOnReloadIfNeeded();
        this.loadFromStorage();
    }

    clearOnReloadIfNeeded() {
        const navEntries = (typeof performance !== "undefined" && performance.getEntriesByType)
            ? performance.getEntriesByType("navigation")
            : [];
        const navType = navEntries && navEntries[0] ? navEntries[0].type : "";
        const legacyReload = typeof performance !== "undefined" && performance.navigation
            ? performance.navigation.type === 1
            : false;

        if (navType === "reload" || legacyReload) {
            localStorage.removeItem("curriculoAppState");
        }
    }

    // Salvar no localStorage
    saveToStorage() {
        const data = {
            currentStep: this.currentStep,
            zeroMode: this.zeroMode,
            usuario: this.usuario,
            curriculoHtml: this.curriculoHtml,
            curriculoPdfUrl: this.curriculoPdfUrl,
            historico: this.historico,
            timestamp: Date.now()
        };
        localStorage.setItem('curriculoAppState', JSON.stringify(data));
    }

    // Carregar do localStorage
    loadFromStorage() {
        const data = JSON.parse(localStorage.getItem('curriculoAppState') || '{}');
        if (data.usuario) this.usuario = { ...this.usuario, ...data.usuario };
        if (data.currentStep) this.currentStep = data.currentStep;
        if (typeof data.zeroMode === "boolean") this.zeroMode = data.zeroMode;
        if (data.curriculoHtml) this.curriculoHtml = data.curriculoHtml;
        if (data.curriculoPdfUrl) this.curriculoPdfUrl = data.curriculoPdfUrl;
        if (data.historico) this.historico = data.historico;
    }

    // Atualizar estado
    updateUsuario(updates) {
        this.usuario = { ...this.usuario, ...updates };
        this.saveToStorage();
    }

    // Adicionar ao histórico
    addToHistory(action, data) {
        this.historico.push({ action, data, timestamp: Date.now() });
        if (this.historico.length > 50) this.historico.shift(); // Limitar histórico
        this.saveToStorage();
    }

    // Reset
    reset() {
        this.currentStep = 1;
        this.zeroMode = false;
        this.usuario = {
            nome: '',
            cidade: '',
            telefone: '',
            email: '',
            semEmail: false,
            escolaridade: '',
            nivelEscolar: '',
            vagas: [],
            salario: '',
            experiencias: [{ cargo: '', empresa: '', periodo: '', descricao: '' }],
            atividadeInformal: false,
            descInformal: '',
            habilidades: [],
            cursosExtras: '',
            modeloId: null
        };
        this.curriculoHtml = '';
        this.curriculoPdfUrl = '';
        this.historico = [];
        localStorage.removeItem('curriculoAppState');
    }
}
