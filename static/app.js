(() => {
  const tabs = document.querySelectorAll('.tab');
  const panels = document.querySelectorAll('.tab-panel');
  const segBtns = document.querySelectorAll('.seg-btn');
  const extHint = document.getElementById('extHint');
  const extHint2 = document.getElementById('extHint2');

  const dropZone = document.getElementById('dropZone');
  const fileInput = document.getElementById('fileInput');
  const browseBtn = document.getElementById('browseBtn');
  const fileListWrap = document.getElementById('fileListWrap');
  const fileList = document.getElementById('fileList');
  const fileCountText = document.getElementById('fileCountText');
  const clearFilesBtn = document.getElementById('clearFilesBtn');
  const rawCodeInput = document.getElementById('rawCodeInput');

  const processBtn = document.getElementById('processBtn');
  const loadingBox = document.getElementById('loadingBox');
  const loadingSub = document.getElementById('loadingSub');
  const progressBar = document.getElementById('progressBar');
  const errorBanner = document.getElementById('errorBanner');

  const resultsSection = document.getElementById('resultsSection');
  const resultsSummary = document.getElementById('resultsSummary');
  const resultsList = document.getElementById('resultsList');
  const downloadAllZipBtn = document.getElementById('downloadAllZipBtn');

  const notifBtn = document.getElementById('notifBtn');
  const notifLabel = document.getElementById('notifLabel');

  let activeTab = 'upload';
  let outputExt = 'lua';
  let queuedFiles = [];
  let lastSuccessfulFiles = [];

  // Tabs
  tabs.forEach((t) => {
    t.addEventListener('click', () => {
      activeTab = t.dataset.tab;
      tabs.forEach((b) => b.classList.toggle('active', b === t));
      panels.forEach((p) => p.classList.toggle('active', p.id === `tab-${activeTab}`));
    });
  });

  // Output format selector
  segBtns.forEach((b) => {
    b.addEventListener('click', () => {
      outputExt = b.dataset.ext;
      segBtns.forEach((s) => s.classList.toggle('active', s === b));
      extHint.textContent = outputExt;
      extHint2.textContent = outputExt;
    });
  });

  // Notifications
  function updateNotifUI() {
    if (!('Notification' in window)) {
      notifLabel.textContent = 'Notifications Unsupported';
      notifBtn.disabled = true;
      return;
    }
    if (Notification.permission === 'granted') {
      notifLabel.textContent = 'Notifications Allowed';
      notifBtn.classList.add('granted');
    } else if (Notification.permission === 'denied') {
      notifLabel.textContent = 'Notifications Blocked';
      notifBtn.classList.remove('granted');
    } else {
      notifLabel.textContent = 'Enable Notifications';
      notifBtn.classList.remove('granted');
    }
  }

  notifBtn.addEventListener('click', async () => {
    if (!('Notification' in window)) return;
    if (Notification.permission === 'default') {
      await Notification.requestPermission();
    }
    updateNotifUI();
    if (Notification.permission === 'granted') {
      new Notification('Sttar Deobfuscator', {
        body: 'Notifications enabled! We will alert you when deobfuscation finishes.',
      });
    }
  });
  updateNotifUI();

  // File queue helpers
  function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function addFiles(fileCollection) {
    for (const f of fileCollection) {
      const lower = f.name.toLowerCase();
      if (!lower.endsWith('.lua') && !lower.endsWith('.txt')) continue;
      if (queuedFiles.length >= 20) break;
      queuedFiles.push(f);
    }
    renderFileList();
  }

  function renderFileList() {
    fileList.innerHTML = '';
    if (queuedFiles.length === 0) {
      fileListWrap.classList.add('hidden');
      return;
    }
    fileListWrap.classList.remove('hidden');
    fileCountText.textContent = `${queuedFiles.length} file(s) queued`;
    queuedFiles.forEach((f, idx) => {
      const li = document.createElement('li');
      li.className = 'file-item';
      li.innerHTML = `
        <div class="file-meta">
          <span>📄</span>
          <span class="file-name">${escapeHtml(f.name)}</span>
          <span class="file-size">${formatBytes(f.size)}</span>
        </div>
        <button class="remove-file" type="button" title="Remove">✕</button>
      `;
      li.querySelector('.remove-file').addEventListener('click', () => {
        queuedFiles.splice(idx, 1);
        renderFileList();
      });
      fileList.appendChild(li);
    });
  }

  browseBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    fileInput.click();
  });

  dropZone.addEventListener('click', () => fileInput.click());

  fileInput.addEventListener('change', () => {
    addFiles(fileInput.files);
    fileInput.value = '';
  });

  dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.classList.add('dragover');
  });

  dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));

  dropZone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZone.classList.remove('dragover');
    addFiles(e.dataTransfer.files);
  });

  clearFilesBtn.addEventListener('click', () => {
    queuedFiles = [];
    renderFileList();
  });

  // Process Deobfuscation
  processBtn.addEventListener('click', async () => {
    errorBanner.classList.add('hidden');
    resultsSection.classList.add('hidden');
    lastSuccessfulFiles = [];

    const formData = new FormData();
    formData.append('output_ext', outputExt);

    if (activeTab === 'upload') {
      if (queuedFiles.length === 0) {
        showError('Please upload at least one .lua or .txt file.');
        return;
      }
      queuedFiles.forEach((f) => formData.append('files', f));
    } else {
      const code = rawCodeInput.value.trim();
      if (!code) {
        showError('Please paste your obfuscated Lua code first.');
        return;
      }
      formData.append('raw_code', code);
    }

    setLoading(true);
    let fakePct = 20;
    progressBar.style.width = `${fakePct}%`;
    const timer = setInterval(() => {
      fakePct = Math.min(90, fakePct + 8);
      progressBar.style.width = `${fakePct}%`;
    }, 350);

    try {
      const resp = await fetch('/api/deobfuscate', {
        method: 'POST',
        body: formData,
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.detail || 'Server error while deobfuscating.');
      }
      progressBar.style.width = '100%';
      renderResults(data);
      sendDoneNotification(data.summary);
    } catch (err) {
      showError(err.message || 'Something went wrong.');
    } finally {
      clearInterval(timer);
      setTimeout(() => setLoading(false), 250);
    }
  });

  function setLoading(isLoading) {
    processBtn.disabled = isLoading;
    loadingBox.classList.toggle('hidden', !isLoading);
    if (isLoading) {
      loadingSub.textContent =
        activeTab === 'upload' && queuedFiles.length > 1
          ? `Processing ${queuedFiles.length} scripts statically...`
          : 'Decoding constants, folding arithmetic & reconstructing CFG...';
    }
  }

  function showError(msg) {
    errorBanner.textContent = msg;
    errorBanner.classList.remove('hidden');
  }

  function sendDoneNotification(summary) {
    if ('Notification' in window && Notification.permission === 'granted') {
      new Notification('Sttar Deobfuscator', {
        body: `Tapos na! ${summary.succeeded} of ${summary.total} script(s) deobfuscated.`,
      });
    }
  }

  function downloadSingle(filename, content) {
    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function renderResults(data) {
    const { summary, results } = data;
    resultsSummary.textContent = `${summary.succeeded} succeeded, ${summary.failed} failed (Total: ${summary.total})`;
    resultsList.innerHTML = '';
    lastSuccessfulFiles = [];

    results.forEach((item) => {
      const card = document.createElement('div');
      card.className = 'result-card';

      if (item.success) {
        lastSuccessfulFiles.push({ name: item.output_name, content: item.code });
        const previewLines = item.code.split('\n').slice(0, 35).join('\n');
        card.innerHTML = `
          <div class="result-top">
            <div>
              <div class="result-title">
                <strong>${escapeHtml(item.output_name)}</strong>
                <span class="badge badge-ok">SUCCESS</span>
                <span class="file-size">from ${escapeHtml(item.original_name)}</span>
              </div>
              <div class="result-stats">
                Functions: ${item.stats.functions} • Basic Blocks: ${item.stats.blocks} • Strings Decrypted: ${item.stats.strings_decrypted}
              </div>
            </div>
            <div class="result-actions">
              <button class="btn btn-ghost copy-btn" type="button">Copy</button>
              <button class="btn btn-secondary dl-btn" type="button">⬇ Download</button>
            </div>
          </div>
          <pre class="result-preview"></pre>
        `;
        card.querySelector('.result-preview').textContent = previewLines + (item.code.split('\n').length > 35 ? '\n-- ... (truncated in preview, download for full script)' : '');
        card.querySelector('.copy-btn').addEventListener('click', async (e) => {
          await navigator.clipboard.writeText(item.code);
          e.target.textContent = 'Copied!';
          setTimeout(() => (e.target.textContent = 'Copy'), 1500);
        });
        card.querySelector('.dl-btn').addEventListener('click', () => {
          downloadSingle(item.output_name, item.code);
        });
      } else {
        card.innerHTML = `
          <div class="result-top">
            <div>
              <div class="result-title">
                <strong>${escapeHtml(item.original_name)}</strong>
                <span class="badge badge-err">FAILED</span>
              </div>
              <div class="result-stats" style="color:#fecdd3;">${escapeHtml(item.error)}</div>
            </div>
          </div>
        `;
      }
      resultsList.appendChild(card);
    });

    downloadAllZipBtn.classList.toggle('hidden', lastSuccessfulFiles.length < 2);
    resultsSection.classList.remove('hidden');
  }

  downloadAllZipBtn.addEventListener('click', async () => {
    if (lastSuccessfulFiles.length === 0) return;
    downloadAllZipBtn.disabled = true;
    try {
      const resp = await fetch('/api/download-zip', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ files: lastSuccessfulFiles }),
      });
      if (!resp.ok) throw new Error('Failed to create ZIP archive.');
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'sttar_deobfuscated_scripts.zip';
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      showError(err.message);
    } finally {
      downloadAllZipBtn.disabled = false;
    }
  });

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }
})();
