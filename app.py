import os
import sys
import base64
import webbrowser
from io import BytesIO
from threading import Timer
from flask import Flask, request, jsonify, send_file, render_template_string
import pymupdf
from PIL import Image

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024 # 50 MB limit

WORKSPACE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOADS_DIR = os.path.expanduser(r"~\Downloads")

DEFAULT_HEADER_PATH = os.path.join(WORKSPACE_DIR, "MPC Latter head (1) (1).png")
if not os.path.exists(DEFAULT_HEADER_PATH):
    DEFAULT_HEADER_PATH = os.path.join(WORKSPACE_DIR, "default_letterhead.png")

# State in memory for current active session
current_session = {
    "pdf_bytes": None,
    "pdf_filename": "report.pdf",
    "header_bytes": None,
    "header_filename": "header.png",
    "output_filename": "Branded_Report.pdf",
    "branded_doc_bytes": None,
    "page_count": 0
}

def get_clean_header_image(image_bytes_or_path):
    """Loads image, trims transparent margins, returns PIL Image."""
    if isinstance(image_bytes_or_path, (bytes, bytearray)):
        img = Image.open(BytesIO(image_bytes_or_path))
    else:
        img = Image.open(image_bytes_or_path)

    if img.mode != 'RGBA':
        img = img.convert('RGBA')

    bbox = img.getbbox()
    if bbox:
        return img.crop(bbox)
    return img

def apply_header_to_doc(pdf_bytes, header_image_pil):
    """Applies header to Page 1 of the PDF, returns pymupdf.Document."""
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    if len(doc) == 0:
        return doc

    page = doc[0]

    # Delete tiny broken image icons on page 1 (<= 36x36)
    for img_info in page.get_images():
        xref = img_info[0]
        w, h = img_info[2], img_info[3]
        if w <= 36 and h <= 36:
            try:
                page.delete_image(xref)
            except Exception:
                pass

    # Save header image to PNG bytes
    buf = BytesIO()
    header_image_pil.save(buf, format="PNG")
    header_bytes = buf.getvalue()

    # Calculate placement
    page_width = page.rect.width
    bw, bh = header_image_pil.size
    target_height = page_width * (bh / bw)

    # Insert edge-to-edge
    rect = pymupdf.Rect(0, 0, page_width, target_height)
    page.insert_image(rect, stream=header_bytes, overlay=True)
    return doc

def render_page_to_base64(doc, page_num=0, dpi=120):
    if page_num < 0 or page_num >= len(doc):
        page_num = 0
    page = doc[page_num]
    pix = page.get_pixmap(dpi=dpi)
    png_bytes = pix.tobytes("png")
    return f"data:image/png;base64,{base64.b64encode(png_bytes).decode('utf-8')}"

# HTML Template
HTML_PAGE = r"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Foot Insole Report Marker - Live Preview & Maker</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" rel="stylesheet">
    <style>
        .custom-scrollbar::-webkit-scrollbar { width: 6px; height: 6px; }
        .custom-scrollbar::-webkit-scrollbar-track { background: #f1f5f9; }
        .custom-scrollbar::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 4px; }
        .custom-scrollbar::-webkit-scrollbar-thumb:hover { background: #94a3b8; }
        .preview-shadow { box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.1), 0 8px 10px -6px rgba(0, 0, 0, 0.1); }
    </style>
</head>
<body class="bg-slate-100 text-slate-800 font-sans min-h-screen flex flex-col">

    <!-- Top Navbar -->
    <header class="bg-[#003366] text-white shadow-md">
        <div class="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between">
            <div class="flex items-center space-x-3">
                <div class="bg-cyan-500 text-white p-2 rounded-lg font-bold text-lg">
                    <i class="fa-solid fa-shoe-prints"></i>
                </div>
                <div>
                    <h1 class="font-bold text-lg leading-tight tracking-wide">MY PAIN CLINIC GLOBAL</h1>
                    <p class="text-xs text-cyan-200">Lower Limb & Foot Insole Report Marker</p>
                </div>
            </div>
            <div class="flex items-center space-x-4">
                <span class="text-xs bg-cyan-700/60 px-3 py-1.5 rounded-full text-cyan-100 flex items-center gap-2">
                    <i class="fa-solid fa-circle-check text-emerald-400 text-xs"></i> Ready & Connected
                </span>
            </div>
        </div>
    </header>

    <!-- Main Workspace -->
    <main class="max-w-7xl mx-auto px-4 py-6 flex-1 w-full grid grid-cols-1 lg:grid-cols-12 gap-6">

        <!-- Left Column: Controls (4 cols) -->
        <div class="lg:col-span-4 space-y-5">

            <!-- Step 1: Report Selection -->
            <div class="bg-white rounded-xl p-5 shadow-sm border border-slate-200">
                <div class="flex items-center justify-between mb-3">
                    <h2 class="font-semibold text-slate-800 flex items-center gap-2">
                        <span class="w-6 h-6 rounded-full bg-cyan-100 text-cyan-700 text-xs font-bold flex items-center justify-center">1</span>
                        Select Report PDF
                    </h2>
                    <span id="pdfFileBadge" class="text-xs text-slate-400 font-mono truncate max-w-[140px]">No file</span>
                </div>

                <!-- Drag & Drop Zone -->
                <div id="dropZone" class="border-2 border-dashed border-slate-300 hover:border-cyan-500 rounded-lg p-5 text-center cursor-pointer transition bg-slate-50 hover:bg-cyan-50/40">
                    <i class="fa-solid fa-file-pdf text-3xl text-red-500 mb-2"></i>
                    <p class="text-xs font-medium text-slate-700">Drag & drop report PDF here</p>
                    <p class="text-[11px] text-slate-400 mt-1">or click to browse from device</p>
                    <input type="file" id="pdfFileInput" accept=".pdf" class="hidden">
                </div>

                <!-- Quick Load Sample / Recent -->
                <div class="mt-3">
                    <p class="text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">Available Reports</p>
                    <div id="availablePdfs" class="flex flex-col gap-1.5 max-h-32 overflow-y-auto custom-scrollbar">
                        <!-- Populated by JS -->
                        <div class="text-xs text-slate-400 italic">Scanning files...</div>
                    </div>
                </div>
            </div>

            <!-- Step 2: Header Image Selection -->
            <div class="bg-white rounded-xl p-5 shadow-sm border border-slate-200">
                <div class="flex items-center justify-between mb-3">
                    <h2 class="font-semibold text-slate-800 flex items-center gap-2">
                        <span class="w-6 h-6 rounded-full bg-cyan-100 text-cyan-700 text-xs font-bold flex items-center justify-center">2</span>
                        Transparent Letterhead
                    </h2>
                    <span class="text-xs text-emerald-600 font-medium"><i class="fa-solid fa-check"></i> Loaded</span>
                </div>

                <!-- Header Preview Thumbnail -->
                <div class="border border-slate-200 rounded-lg p-2 bg-slate-900/5 flex items-center justify-between">
                    <div class="flex items-center space-x-3 overflow-hidden">
                        <img id="headerThumb" src="/api/header-thumb" class="h-10 w-auto rounded border border-slate-300 bg-white object-contain" alt="Header">
                        <div class="overflow-hidden">
                            <p id="headerNameText" class="text-xs font-medium text-slate-800 truncate">MPC Latter head (1) (1).png</p>
                            <p class="text-[10px] text-slate-500">Auto-cropped edge-to-edge</p>
                        </div>
                    </div>
                    <label class="cursor-pointer text-xs bg-white hover:bg-slate-50 text-slate-700 px-2.5 py-1.5 rounded border border-slate-300 font-medium transition shadow-sm">
                        Change
                        <input type="file" id="headerFileInput" accept="image/*" class="hidden">
                    </label>
                </div>
            </div>

            <!-- Step 3: Filename & Save Options -->
            <div class="bg-white rounded-xl p-5 shadow-sm border border-slate-200 space-y-4">
                <div class="flex items-center justify-between">
                    <h2 class="font-semibold text-slate-800 flex items-center gap-2">
                        <span class="w-6 h-6 rounded-full bg-cyan-100 text-cyan-700 text-xs font-bold flex items-center justify-center">3</span>
                        Name Before Saving
                    </h2>
                </div>

                <div>
                    <label class="block text-xs font-medium text-slate-600 mb-1">Output PDF Name:</label>
                    <div class="relative">
                        <input type="text" id="outputFilenameInput"
                               class="w-full text-xs font-semibold px-3 py-2.5 bg-slate-50 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-cyan-500 text-slate-800 pr-10"
                               placeholder="Enter output filename...">
                        <span class="absolute right-3 top-2.5 text-xs text-slate-400 font-mono">.pdf</span>
                    </div>
                    <p class="text-[11px] text-slate-500 mt-1">You can change this name anytime before saving.</p>
                </div>

                <!-- Primary Action Buttons -->
                <div class="space-y-2 pt-2">
                    <button id="saveLocalBtn" class="w-full bg-[#003366] hover:bg-[#002244] text-white py-3 rounded-lg font-semibold text-sm transition shadow flex items-center justify-center gap-2">
                        <i class="fa-solid fa-floppy-disk"></i>
                        <span>Save to Computer & Open</span>
                    </button>
                    <button id="downloadBtn" class="w-full bg-teal-600 hover:bg-teal-700 text-white py-2.5 rounded-lg font-medium text-xs transition flex items-center justify-center gap-2 shadow-sm">
                        <i class="fa-solid fa-download"></i>
                        <span>Download directly in Browser</span>
                    </button>
                </div>

                <div id="statusMessage" class="hidden text-xs p-3 rounded-lg border"></div>
            </div>
        </div>

        <!-- Right Column: Interactive Live Preview (8 cols) -->
        <div class="lg:col-span-8 flex flex-col bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">

            <!-- Preview Toolbar -->
            <div class="bg-slate-50 border-b border-slate-200 px-5 py-3 flex flex-wrap items-center justify-between gap-3">
                <div class="flex items-center space-x-2">
                    <span class="text-xs font-bold text-slate-600 uppercase tracking-wider">Preview Mode:</span>
                    <div class="bg-slate-200 p-0.5 rounded-lg flex text-xs">
                        <button id="modeSideBySide" class="px-3 py-1 rounded-md font-medium transition bg-white text-slate-800 shadow-sm">
                            <i class="fa-solid fa-table-columns mr-1"></i> Side-by-Side
                        </button>
                        <button id="modeBrandedOnly" class="px-3 py-1 rounded-md font-medium transition text-slate-600 hover:text-slate-800">
                            <i class="fa-solid fa-award mr-1 text-teal-600"></i> Branded Result
                        </button>
                        <button id="modeOriginalOnly" class="px-3 py-1 rounded-md font-medium transition text-slate-600 hover:text-slate-800">
                            <i class="fa-solid fa-file mr-1"></i> Original
                        </button>
                    </div>
                </div>

                <!-- Page Selector -->
                <div class="flex items-center space-x-2">
                    <button id="prevPageBtn" class="w-8 h-8 rounded-lg border border-slate-300 hover:bg-slate-100 flex items-center justify-center text-xs text-slate-600">
                        <i class="fa-solid fa-chevron-left"></i>
                    </button>
                    <span class="text-xs font-medium text-slate-700">
                        Page <span id="currentPageNum" class="font-bold text-cyan-700">1</span> of <span id="totalPageNum">6</span>
                    </span>
                    <button id="nextPageBtn" class="w-8 h-8 rounded-lg border border-slate-300 hover:bg-slate-100 flex items-center justify-center text-xs text-slate-600">
                        <i class="fa-solid fa-chevron-right"></i>
                    </button>
                </div>
            </div>

            <!-- Preview Viewport -->
            <div id="previewContainer" class="flex-1 p-6 bg-slate-200/70 overflow-auto custom-scrollbar flex items-start justify-center min-h-[560px]">

                <!-- Loading Spinner -->
                <div id="previewLoader" class="hidden flex flex-col items-center justify-center h-96 space-y-3">
                    <i class="fa-solid fa-circle-notch fa-spin text-4xl text-cyan-600"></i>
                    <p class="text-xs font-medium text-slate-600">Rendering high-resolution preview...</p>
                </div>

                <!-- Side by Side View -->
                <div id="sideBySideView" class="grid grid-cols-1 md:grid-cols-2 gap-6 w-full max-w-5xl">

                    <!-- Original Box -->
                    <div class="flex flex-col items-center">
                        <div class="w-full bg-slate-800 text-slate-200 text-xs font-semibold px-3 py-1.5 rounded-t-lg flex items-center justify-between">
                            <span><i class="fa-solid fa-file-lines mr-1.5 text-slate-400"></i> Original Input</span>
                            <span class="text-[10px] text-amber-300 bg-amber-900/40 px-2 py-0.5 rounded">Raw Report</span>
                        </div>
                        <div class="w-full bg-white rounded-b-lg border border-t-0 border-slate-300 preview-shadow p-2 flex justify-center">
                            <img id="origPreviewImg" class="w-full h-auto object-contain rounded" src="" alt="Original Preview">
                        </div>
                    </div>

                    <!-- Branded Box -->
                    <div class="flex flex-col items-center">
                        <div class="w-full bg-[#003366] text-white text-xs font-semibold px-3 py-1.5 rounded-t-lg flex items-center justify-between">
                            <span><i class="fa-solid fa-award mr-1.5 text-cyan-400"></i> Branded Result (MPC Global)</span>
                            <span class="text-[10px] text-emerald-300 bg-emerald-900/50 px-2 py-0.5 rounded font-bold">Header Applied</span>
                        </div>
                        <div class="w-full bg-white rounded-b-lg border border-t-0 border-slate-300 preview-shadow p-2 flex justify-center relative">
                            <img id="brandedPreviewImg" class="w-full h-auto object-contain rounded" src="" alt="Branded Preview">
                        </div>
                    </div>
                </div>

                <!-- Single View (Branded or Original) -->
                <div id="singleView" class="hidden flex flex-col items-center max-w-xl w-full">
                    <div id="singleViewHeader" class="w-full bg-[#003366] text-white text-xs font-semibold px-3 py-1.5 rounded-t-lg flex items-center justify-between">
                        <span id="singleViewTitle">Branded Result</span>
                        <span id="singleViewTag" class="text-[10px] text-emerald-300 bg-emerald-900/50 px-2 py-0.5 rounded">Ready</span>
                    </div>
                    <div class="w-full bg-white rounded-b-lg border border-t-0 border-slate-300 preview-shadow p-2 flex justify-center">
                        <img id="singlePreviewImg" class="w-full h-auto object-contain rounded" src="" alt="Single Preview">
                    </div>
                </div>

            </div>
        </div>
    </main>

    <!-- Footer -->
    <footer class="bg-slate-200 border-t border-slate-300 text-slate-500 text-xs py-2 px-4 text-center">
        Foot Insole Report Marker &middot; MY PAIN CLINIC GLOBAL &middot; B-1, V.N. Sphere Mall, Linking Road, Bandra (W), Mumbai
    </footer>

    <!-- App JavaScript -->
    <script>
        let currentMode = 'sideBySide';
        let currentPage = 0;
        let totalPages = 1;
        let currentOrigImage = '';
        let currentBrandedImage = '';

        // Elements
        const pdfFileInput = document.getElementById('pdfFileInput');
        const dropZone = document.getElementById('dropZone');
        const headerFileInput = document.getElementById('headerFileInput');
        const outputFilenameInput = document.getElementById('outputFilenameInput');
        const saveLocalBtn = document.getElementById('saveLocalBtn');
        const downloadBtn = document.getElementById('downloadBtn');
        const statusMessage = document.getElementById('statusMessage');
        const availablePdfs = document.getElementById('availablePdfs');
        const pdfFileBadge = document.getElementById('pdfFileBadge');

        const modeSideBySide = document.getElementById('modeSideBySide');
        const modeBrandedOnly = document.getElementById('modeBrandedOnly');
        const modeOriginalOnly = document.getElementById('modeOriginalOnly');

        const prevPageBtn = document.getElementById('prevPageBtn');
        const nextPageBtn = document.getElementById('nextPageBtn');
        const currentPageNum = document.getElementById('currentPageNum');
        const totalPageNum = document.getElementById('totalPageNum');

        const previewLoader = document.getElementById('previewLoader');
        const sideBySideView = document.getElementById('sideBySideView');
        const singleView = document.getElementById('singleView');
        const origPreviewImg = document.getElementById('origPreviewImg');
        const brandedPreviewImg = document.getElementById('brandedPreviewImg');
        const singlePreviewImg = document.getElementById('singlePreviewImg');
        const singleViewTitle = document.getElementById('singleViewTitle');

        // Init
        window.addEventListener('DOMContentLoaded', () => {
            loadAvailableFiles();
            loadInitialPreview();
        });

        // Mode Switching
        function setMode(mode) {
            currentMode = mode;
            [modeSideBySide, modeBrandedOnly, modeOriginalOnly].forEach(btn => {
                btn.className = "px-3 py-1 rounded-md font-medium transition text-slate-600 hover:text-slate-800";
            });

            if (mode === 'sideBySide') {
                modeSideBySide.className = "px-3 py-1 rounded-md font-medium transition bg-white text-slate-800 shadow-sm";
                sideBySideView.classList.remove('hidden');
                singleView.classList.add('hidden');
            } else if (mode === 'brandedOnly') {
                modeBrandedOnly.className = "px-3 py-1 rounded-md font-medium transition bg-white text-teal-800 shadow-sm";
                sideBySideView.classList.add('hidden');
                singleView.classList.remove('hidden');
                singleViewTitle.innerText = "Branded Result (MPC Global)";
                singlePreviewImg.src = currentBrandedImage;
            } else if (mode === 'origOnly') {
                modeOriginalOnly.className = "px-3 py-1 rounded-md font-medium transition bg-white text-slate-800 shadow-sm";
                sideBySideView.classList.add('hidden');
                singleView.classList.remove('hidden');
                singleViewTitle.innerText = "Original Input Report";
                singlePreviewImg.src = currentOrigImage;
            }
        }

        modeSideBySide.addEventListener('click', () => setMode('sideBySide'));
        modeBrandedOnly.addEventListener('click', () => setMode('brandedOnly'));
        modeOriginalOnly.addEventListener('click', () => setMode('origOnly'));

        // Load files list
        async function loadAvailableFiles() {
            try {
                const res = await fetch('/api/available-files');
                const data = await res.json();
                availablePdfs.innerHTML = '';
                if (data.pdfs && data.pdfs.length > 0) {
                    data.pdfs.forEach(pdf => {
                        const btn = document.createElement('button');
                        btn.className = "text-left text-xs bg-slate-100 hover:bg-cyan-100/60 text-slate-700 hover:text-cyan-900 px-2.5 py-1.5 rounded transition flex items-center justify-between border border-slate-200 truncate";
                        btn.innerHTML = `<span class="truncate"><i class="fa-solid fa-file-pdf text-red-500 mr-1.5"></i> ${pdf.name}</span><span class="text-[10px] text-slate-400 ml-2 font-mono">${pdf.source}</span>`;
                        btn.onclick = () => loadPdfFromPath(pdf.path, pdf.name);
                        availablePdfs.appendChild(btn);
                    });
                } else {
                    availablePdfs.innerHTML = '<div class="text-xs text-slate-400 italic">No PDFs found in workspace.</div>';
                }
            } catch (err) {
                console.error(err);
            }
        }

        // Drag & Drop
        dropZone.addEventListener('click', () => pdfFileInput.click());
        dropZone.addEventListener('dragover', (e) => { e.preventDefault(); dropZone.classList.add('border-cyan-500', 'bg-cyan-50'); });
        dropZone.addEventListener('dragleave', () => { dropZone.classList.remove('border-cyan-500', 'bg-cyan-50'); });
        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('border-cyan-500', 'bg-cyan-50');
            if (e.dataTransfer.files.length > 0) {
                uploadPdfFile(e.dataTransfer.files[0]);
            }
        });

        pdfFileInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                uploadPdfFile(e.target.files[0]);
            }
        });

        headerFileInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                uploadHeaderFile(e.target.files[0]);
            }
        });

        async function loadInitialPreview() {
            showLoader(true);
            try {
                const res = await fetch('/api/initial-load');
                const data = await res.json();
                if (data.success) {
                    updatePreviewData(data);
                }
            } catch (err) {
                console.error(err);
            } finally {
                showLoader(false);
            }
        }

        async function loadPdfFromPath(path, name) {
            showLoader(true);
            try {
                const res = await fetch('/api/load-from-path', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({path, name})
                });
                const data = await res.json();
                if (data.success) {
                    updatePreviewData(data);
                    showStatus('Loaded: ' + name, 'success');
                }
            } catch (err) {
                showStatus('Error loading file: ' + err.message, 'error');
            } finally {
                showLoader(false);
            }
        }

        async function uploadPdfFile(file) {
            showLoader(true);
            const formData = new FormData();
            formData.append('pdf', file);
            try {
                const res = await fetch('/api/upload-pdf', { method: 'POST', body: formData });
                const data = await res.json();
                if (data.success) {
                    updatePreviewData(data);
                    showStatus('Loaded uploaded report: ' + file.name, 'success');
                } else {
                    showStatus(data.error || 'Upload failed', 'error');
                }
            } catch (err) {
                showStatus('Error uploading: ' + err.message, 'error');
            } finally {
                showLoader(false);
            }
        }

        async function uploadHeaderFile(file) {
            showLoader(true);
            const formData = new FormData();
            formData.append('header', file);
            try {
                const res = await fetch('/api/upload-header', { method: 'POST', body: formData });
                const data = await res.json();
                if (data.success) {
                    document.getElementById('headerThumb').src = '/api/header-thumb?t=' + Date.now();
                    document.getElementById('headerNameText').innerText = file.name;
                    updatePreviewData(data);
                    showStatus('Header updated: ' + file.name, 'success');
                } else {
                    showStatus(data.error || 'Header update failed', 'error');
                }
            } catch (err) {
                showStatus('Error updating header: ' + err.message, 'error');
            } finally {
                showLoader(false);
            }
        }

        function updatePreviewData(data) {
            currentOrigImage = data.orig_preview;
            currentBrandedImage = data.branded_preview;
            currentPage = data.current_page || 0;
            totalPages = data.page_count || 1;

            currentPageNum.innerText = (currentPage + 1);
            totalPageNum.innerText = totalPages;

            origPreviewImg.src = currentOrigImage;
            brandedPreviewImg.src = currentBrandedImage;
            singlePreviewImg.src = (currentMode === 'origOnly') ? currentOrigImage : currentBrandedImage;

            if (data.pdf_filename) {
                pdfFileBadge.innerText = data.pdf_filename;
            }
            if (data.output_filename) {
                outputFilenameInput.value = data.output_filename.replace(/\.pdf$/i, '');
            }
        }

        function showLoader(show) {
            if (show) {
                previewLoader.classList.remove('hidden');
                sideBySideView.classList.add('opacity-40');
                singleView.classList.add('opacity-40');
            } else {
                previewLoader.classList.add('hidden');
                sideBySideView.classList.remove('opacity-40');
                singleView.classList.remove('opacity-40');
            }
        }

        // Pagination
        prevPageBtn.addEventListener('click', () => changePage(-1));
        nextPageBtn.addEventListener('click', () => changePage(1));

        async function changePage(delta) {
            let target = currentPage + delta;
            if (target < 0 || target >= totalPages) return;
            showLoader(true);
            try {
                const res = await fetch('/api/get-page', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({page: target})
                });
                const data = await res.json();
                if (data.success) {
                    updatePreviewData(data);
                }
            } catch (err) {
                console.error(err);
            } finally {
                showLoader(false);
            }
        }

        // Save Local Button
        saveLocalBtn.addEventListener('click', async () => {
            const desiredName = (outputFilenameInput.value.trim() || 'Branded_Report') + '.pdf';
            saveLocalBtn.disabled = true;
            saveLocalBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Saving...';
            try {
                const res = await fetch('/api/save-local', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({filename: desiredName})
                });
                const data = await res.json();
                if (data.success) {
                    showStatus(`Saved successfully! File:<br><b class="font-mono">${data.saved_path}</b>`, 'success');
                } else {
                    showStatus('Error saving: ' + data.error, 'error');
                }
            } catch (err) {
                showStatus('Error: ' + err.message, 'error');
            } finally {
                saveLocalBtn.disabled = false;
                saveLocalBtn.innerHTML = '<i class="fa-solid fa-floppy-disk"></i> <span>Save to Computer & Open</span>';
            }
        });

        // Download in Browser Button
        downloadBtn.addEventListener('click', () => {
            const desiredName = (outputFilenameInput.value.trim() || 'Branded_Report') + '.pdf';
            window.location.href = '/api/download?filename=' + encodeURIComponent(desiredName);
        });

        function showStatus(msg, type) {
            statusMessage.innerHTML = msg;
            statusMessage.classList.remove('hidden', 'bg-emerald-50', 'text-emerald-700', 'border-emerald-300', 'bg-red-50', 'text-red-700', 'border-red-300');
            if (type === 'success') {
                statusMessage.classList.add('bg-emerald-50', 'text-emerald-700', 'border-emerald-300');
            } else {
                statusMessage.classList.add('bg-red-50', 'text-red-700', 'border-red-300');
            }
        }
    </script>
</body>
</html>
"""

@app.route("/")
def index():
    return render_template_string(HTML_PAGE)

@app.route("/api/header-thumb")
def header_thumb():
    if current_session["header_bytes"]:
        buf = BytesIO(current_session["header_bytes"])
    else:
        with open(DEFAULT_HEADER_PATH, "rb") as f:
            buf = BytesIO(f.read())
    return send_file(buf, mimetype="image/png")

@app.route("/api/available-files")
def available_files():
    pdfs = []
    # Workspace files
    for f in os.listdir(WORKSPACE_DIR):
        if f.lower().endswith(".pdf") and not f.endswith("_marked.pdf"):
            pdfs.append({
                "name": f,
                "path": os.path.join(WORKSPACE_DIR, f),
                "source": "Workspace"
            })
    # Downloads files
    if os.path.exists(DOWNLOADS_DIR):
        for f in os.listdir(DOWNLOADS_DIR):
            if f.lower().endswith(".pdf") and "pinakin" in f.lower() and not "branded" in f.lower():
                pdfs.append({
                    "name": f,
                    "path": os.path.join(DOWNLOADS_DIR, f),
                    "source": "Downloads"
                })
    return jsonify({"pdfs": pdfs})

@app.route("/api/initial-load")
def initial_load():
    # If no pdf loaded, look for default sample
    if not current_session["pdf_bytes"]:
        sample_path = os.path.join(DOWNLOADS_DIR, "PINAKIN MISTRY.pdf")
        if not os.path.exists(sample_path):
            sample_path = os.path.join(WORKSPACE_DIR, "PINAKIN MISTRY (Branded MPC Report).pdf")

        if os.path.exists(sample_path):
            with open(sample_path, "rb") as f:
                current_session["pdf_bytes"] = f.read()
                current_session["pdf_filename"] = os.path.basename(sample_path)
                base, _ = os.path.splitext(current_session["pdf_filename"])
                current_session["output_filename"] = f"{base} (Branded Report).pdf"

    if not current_session["header_bytes"] and os.path.exists(DEFAULT_HEADER_PATH):
        with open(DEFAULT_HEADER_PATH, "rb") as f:
            current_session["header_bytes"] = f.read()

    return generate_preview_response(0)

@app.route("/api/load-from-path", methods=["POST"])
def load_from_path():
    data = request.json or {}
    path = data.get("path")
    name = data.get("name")
    if not path or not os.path.exists(path):
        return jsonify({"success": False, "error": "File not found"}), 404

    with open(path, "rb") as f:
        current_session["pdf_bytes"] = f.read()
        current_session["pdf_filename"] = name or os.path.basename(path)
        base, _ = os.path.splitext(current_session["pdf_filename"])
        current_session["output_filename"] = f"{base} (Branded Report).pdf"

    return generate_preview_response(0)

@app.route("/api/upload-pdf", methods=["POST"])
def upload_pdf():
    if 'pdf' not in request.files:
        return jsonify({"success": False, "error": "No file uploaded"}), 400
    file = request.files['pdf']
    if not file.filename.lower().endswith('.pdf'):
        return jsonify({"success": False, "error": "File must be a PDF"}), 400

    current_session["pdf_bytes"] = file.read()
    current_session["pdf_filename"] = file.filename
    base, _ = os.path.splitext(file.filename)
    current_session["output_filename"] = f"{base} (Branded Report).pdf"

    return generate_preview_response(0)

@app.route("/api/upload-header", methods=["POST"])
def upload_header():
    if 'header' not in request.files:
        return jsonify({"success": False, "error": "No file uploaded"}), 400
    file = request.files['header']
    current_session["header_bytes"] = file.read()
    current_session["header_filename"] = file.filename
    return generate_preview_response(0)

@app.route("/api/get-page", methods=["POST"])
def get_page():
    data = request.json or {}
    page = int(data.get("page", 0))
    return generate_preview_response(page)

def generate_preview_response(page_num=0):
    if not current_session["pdf_bytes"]:
        return jsonify({"success": False, "error": "No PDF loaded"}), 400

    # Header Image PIL
    header_src = current_session["header_bytes"] or DEFAULT_HEADER_PATH
    header_pil = get_clean_header_image(header_src)

    # 1. Original Doc
    orig_doc = pymupdf.open(stream=current_session["pdf_bytes"], filetype="pdf")
    total_pages = len(orig_doc)
    current_session["page_count"] = total_pages
    orig_preview = render_page_to_base64(orig_doc, page_num)

    # 2. Branded Doc
    branded_doc = apply_header_to_doc(current_session["pdf_bytes"], header_pil)
    branded_preview = render_page_to_base64(branded_doc, page_num)

    # Cache branded document bytes
    current_session["branded_doc_bytes"] = branded_doc.tobytes(garbage=4, deflate=True)

    return jsonify({
        "success": True,
        "pdf_filename": current_session["pdf_filename"],
        "output_filename": current_session["output_filename"],
        "current_page": page_num,
        "page_count": total_pages,
        "orig_preview": orig_preview,
        "branded_preview": branded_preview
    })

@app.route("/api/save-local", methods=["POST"])
def save_local():
    data = request.json or {}
    filename = data.get("filename") or current_session["output_filename"] or "Branded_Report.pdf"
    if not filename.lower().endswith(".pdf"):
        filename += ".pdf"

    if not current_session["branded_doc_bytes"]:
        return jsonify({"success": False, "error": "No branded document generated"}), 400

    # Save to Downloads & Workspace
    save_path = os.path.join(DOWNLOADS_DIR, filename)
    with open(save_path, "wb") as f:
        f.write(current_session["branded_doc_bytes"])

    workspace_save = os.path.join(WORKSPACE_DIR, filename)
    with open(workspace_save, "wb") as f:
        f.write(current_session["branded_doc_bytes"])

    # Launch file in Windows default viewer
    try:
        os.startfile(save_path)
    except Exception:
        pass

    return jsonify({
        "success": True,
        "saved_path": save_path
    })

@app.route("/api/download")
def download():
    filename = request.args.get("filename") or current_session["output_filename"] or "Branded_Report.pdf"
    if not filename.lower().endswith(".pdf"):
        filename += ".pdf"

    if not current_session["branded_doc_bytes"]:
        return "No branded document available", 400

    buf = BytesIO(current_session["branded_doc_bytes"])
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype="application/pdf"
    )

def open_browser():
    webbrowser.open("http://127.0.0.1:5050")

if __name__ == "__main__":
    Timer(1.2, open_browser).start()
    print("=" * 60)
    print(" Foot Insole Report Marker - Web UI running at http://127.0.0.1:5050")
    print("=" * 60)
    app.run(host="127.0.0.1", port=5050, debug=False)
