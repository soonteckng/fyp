// API endpoint
const API_URL = 'http://localhost:5000/api/analyze';

// DOM elements
const fileInput = document.getElementById('file-input');
const dropZone = document.getElementById('drop-zone');
const selectedFile = document.getElementById('selected-file');
const fileName = document.getElementById('file-name');
const fileSize = document.getElementById('file-size');
const removeBtn = document.getElementById('remove-file');
const analyseBtn = document.getElementById('analyse-btn');
const btnText = document.getElementById('btn-text');
const btnLoading = document.getElementById('btn-loading');
const errorMessage = document.getElementById('error-message');
const uploadForm = document.getElementById('upload-form');

let currentFile = null;

// === File selection ===
fileInput.addEventListener('change', (e) => {
    if (e.target.files.length > 0) {
        handleFile(e.target.files[0]);
    }
});

// === Drag and drop ===
const dropZoneInner = dropZone.querySelector('div');

dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZoneInner.classList.add('drop-zone-active');
});

dropZone.addEventListener('dragleave', () => {
    dropZoneInner.classList.remove('drop-zone-active');
});

dropZone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZoneInner.classList.remove('drop-zone-active');
    if (e.dataTransfer.files.length > 0) {
        handleFile(e.dataTransfer.files[0]);
    }
});

function handleFile(file) {
    const allowedExtensions = ['.pdf', '.docx', '.txt'];
    const ext = '.' + file.name.split('.').pop().toLowerCase();
    
    if (!allowedExtensions.includes(ext)) {
        showError(`Unsupported file type. Please upload PDF, DOCX, or TXT.`);
        return;
    }
    
    if (file.size > 10 * 1024 * 1024) {
        showError(`File too large. Maximum size is 10MB.`);
        return;
    }
    
    currentFile = file;
    fileName.textContent = file.name;
    fileSize.textContent = formatFileSize(file.size);
    selectedFile.classList.remove('hidden');
    analyseBtn.disabled = false;
    hideError();
}

function formatFileSize(bytes) {
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}

// === Remove file ===
removeBtn.addEventListener('click', () => {
    currentFile = null;
    fileInput.value = '';
    selectedFile.classList.add('hidden');
    analyseBtn.disabled = true;
    hideError();
});

// === Submit ===
uploadForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!currentFile) return;
    
    // Show loading state
    btnText.classList.add('hidden');
    btnLoading.classList.remove('hidden');
    analyseBtn.disabled = true;
    hideError();
    
    try {
        const formData = new FormData();
        formData.append('file', currentFile);
        
        const response = await fetch(API_URL, {
            method: 'POST',
            body: formData,
        });
        
        if (!response.ok) {
            const error = await response.json().catch(() => ({ error: 'Server error' }));
            throw new Error(error.error || 'Analysis failed');
        }
        
        const data = await response.json();
        
        // Store result and redirect to dashboard
        sessionStorage.setItem('analysisResult', JSON.stringify(data));
        sessionStorage.setItem('fileName', currentFile.name);
        window.location.href = 'dashboard.html';
        
    } catch (err) {
        showError(err.message || 'Failed to analyse. Make sure the API server is running on localhost:5000.');
        btnText.classList.remove('hidden');
        btnLoading.classList.add('hidden');
        analyseBtn.disabled = false;
    }
});

function showError(message) {
    errorMessage.textContent = message;
    errorMessage.classList.remove('hidden');
}

function hideError() {
    errorMessage.classList.add('hidden');
}