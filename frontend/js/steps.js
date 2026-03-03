// js/steps.js - Gerenciamento de steps
import { UIUtils } from "./ui.js";

export class StepManager {
    constructor(state, app) {
        this.state = state;
        this.app = app;
        this.steps = document.querySelectorAll(".step");
        this.stepContents = document.querySelectorAll(".step-content");
        this.prevBtn = document.getElementById("prevBtn");
        this.nextBtn = document.getElementById("nextBtn");
        this.bindEvents();
    }

    bindEvents() {
        this.prevBtn.addEventListener("click", () => this.prevStep());
        this.nextBtn.addEventListener("click", async () => await this.nextStep());
    }

    getFlowOrder() {
        return [1, 2, 3, 4, 5, 6, 7, 8, 9];
    }

    getFlowIndex(step) {
        return this.getFlowOrder().indexOf(step);
    }

    async nextStep() {
        const flow = this.getFlowOrder();
        if (this.state.currentStep === 1) {
            if (this.app && typeof this.app.startAutomaticExtraction === "function") {
                await this.app.startAutomaticExtraction();
            }
            return;
        }
        if (this.state.currentStep === 2) return;

        const idx = this.getFlowIndex(this.state.currentStep);
        if (this.validateCurrentStep() && idx >= 0 && idx < flow.length - 1) {
            this.state.currentStep = flow[idx + 1];
            this.updateUI();
        }
    }

    prevStep() {
        const flow = this.getFlowOrder();
        const idx = this.getFlowIndex(this.state.currentStep);
        if (idx > 0) {
            this.state.currentStep = flow[idx - 1];
            this.updateUI();
        }
    }

    updateUI() {
        const flow = this.getFlowOrder();
        const idx = this.getFlowIndex(this.state.currentStep);
        UIUtils.updateProgress((idx >= 0 ? idx + 1 : 1), flow.length);

        this.steps.forEach((step, index) => {
            const stepNum = index + 1;
            const stepIdx = flow.indexOf(stepNum);
            step.classList.toggle("active", stepNum === this.state.currentStep);
            step.classList.toggle("completed", stepIdx >= 0 && stepIdx < idx);
        });

        this.stepContents.forEach(content => {
            const stepNum = parseInt(content.id.replace("step", ""), 10);
            content.classList.toggle("active", stepNum === this.state.currentStep);
        });

        this.prevBtn.disabled = this.state.currentStep === 1;
        this.nextBtn.disabled = (idx === flow.length - 1) || !this.canProceed();
        this.nextBtn.textContent = (idx === flow.length - 1) ? "Finalizar" : "Proximo";

        this.onStepChange();
    }


    validateCurrentStep() {
        const step = this.state.currentStep;
        switch (step) {
            case 3:
                return this.validateVagasStep();
            case 4:
                return this.validatePersonalData();
            default:
                return true;
        }
    }

    validatePersonalData() {
        const nome = this.state.usuario.nome?.trim();
        const cidade = this.state.usuario.cidade?.trim();
        const telefone = this.state.usuario.telefone?.trim();

        let valid = true;
        if (!nome) {
            UIUtils.showToast("Nome e obrigatorio", "error");
            valid = false;
        }
        if (!cidade) {
            UIUtils.showToast("Cidade e obrigatoria", "error");
            valid = false;
        }
        if (!telefone) {
            UIUtils.showToast("Telefone e obrigatorio", "error");
            valid = false;
        }
        return valid;
    }

    validateVagasStep() {
        const vagas = this.state.usuario.vagas;
        const salario = document.getElementById("salario")?.value;

        let valid = true;
        if (!Array.isArray(vagas) || vagas.length === 0) {
            UIUtils.showToast("Digite pelo menos uma vaga pretendida", "error");
            valid = false;
        }
        if (!salario) {
            UIUtils.showToast("Selecione uma faixa salarial", "error");
            valid = false;
        }
        return valid;
    }

    canProceed() {
        return this.validateCurrentStep();
    }

    onStepChange() {
        if (this.state.currentStep === 7 && this.app && typeof this.app.prepareEditorStep === "function") {
            this.app.prepareEditorStep();
            return;
        }
        if (this.state.currentStep === 8 && this.app && typeof this.app.renderModelos === "function") {
            this.app.renderModelos();
        }
    }

    goToStep(step) {
        if (step >= 1 && step <= 9) {
            this.state.currentStep = step;
            this.updateUI();
        }
    }
}
