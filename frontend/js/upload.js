// js/upload.js - Upload avancado
import { UIUtils } from './ui.js';
import { ApiService } from './api.js';

export class UploadManager {
    constructor(inputId, dropZoneId) {
        this.input = document.getElementById(inputId);
        this.dropZone = document.getElementById(dropZoneId);
        this.selectedFile = null;
        this.preview = document.createElement('div');
        this.preview.id = 'upload-preview';
        this.dropZone.appendChild(this.preview);
        this.init();
    }

    init() {
        this.dropZone.addEventListener('dragover', this.handleDragOver.bind(this));
        this.dropZone.addEventListener('drop', this.handleDrop.bind(this));
        this.dropZone.addEventListener('dragleave', this.handleDragLeave.bind(this));
        this.input.addEventListener('change', this.handleFileSelect.bind(this));
    }

    handleDragOver(e) {
        e.preventDefault();
        this.dropZone.classList.add('drag-over');
    }

    handleDrop(e) {
        e.preventDefault();
        this.dropZone.classList.remove('drag-over');
        const files = e.dataTransfer.files;
        if (files.length > 0) {
            this.processFile(files[0]);
        }
    }

    handleDragLeave(e) {
        e.preventDefault();
        this.dropZone.classList.remove('drag-over');
    }

    handleFileSelect(e) {
        const file = e.target.files[0];
        if (file) {
            this.processFile(file);
        }
    }

    processFile(file) {
        if (!this.validateFile(file)) return;
        this.selectedFile = file;
        this.showPreview(file);
    }

    getSelectedFile() {
        return this.selectedFile || this.input?.files?.[0] || null;
    }

    validateFile(file) {
        const allowedTypes = ['application/pdf', 'image/jpeg', 'image/png', 'image/jpg'];
        const maxSize = 30 * 1024 * 1024;

        if (!allowedTypes.includes(file.type)) {
            UIUtils.showToast('Tipo de arquivo nao permitido. Use PDF ou imagem.', 'error');
            return false;
        }

        if (file.size > maxSize) {
            UIUtils.showToast('Arquivo muito grande. Maximo 30MB.', 'error');
            return false;
        }

        return true;
    }

    showPreview(file) {
        this.preview.innerHTML = '';
        if (file.type.startsWith('image/')) {
            const img = document.createElement('img');
            img.src = URL.createObjectURL(file);
            img.style.maxWidth = '200px';
            img.style.maxHeight = '200px';
            this.preview.appendChild(img);
        } else {
            const icon = document.createElement('div');
            icon.innerHTML = 'PDF';
            this.preview.appendChild(icon);
        }
    }

    async uploadFile(file) {
        UIUtils.showLoader(true);
        try {
            const data = await ApiService.uploadArquivo(file);
            UIUtils.showToast('Arquivo processado com sucesso!', 'success');
            return data;
        } catch (error) {
            UIUtils.showToast('Erro no upload: ' + error.message, 'error');
            throw error;
        } finally {
            UIUtils.showLoader(false);
        }
    }
}