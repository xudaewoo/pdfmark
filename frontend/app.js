const state = {
  file: null,
  engine: 'docling',
  converting: false,
  result: null,
}

// ── DOM ──
const $  = id => document.getElementById(id)
const $$ = sel => document.querySelectorAll(sel)

const uploadZone    = $('uploadZone')
const fileInput     = $('fileInput')
const browseBtn     = $('browseBtn')
const clearBtn      = $('clearBtn')
const uploadIdle    = $('uploadIdle')
const uploadSelected = $('uploadSelected')
const fileName      = $('fileName')
const fileSize      = $('fileSize')
const convertBtn    = $('convertBtn')
const convertBtnText = $('convertBtnText')
const btnSpinner    = $('btnSpinner')
const optionsToggle = $('optionsToggle')
const optionsPanel  = $('optionsPanel')
const historyToggle = $('historyToggle')
const historyList   = $('historyList')
const tabRaw        = $('tabRaw')
const tabPreview    = $('tabPreview')
const copyBtn       = $('copyBtn')
const downloadBtn   = $('downloadBtn')
const openFolderBtn = $('openFolderBtn')
const retryBtn      = $('retryBtn')

const pageHint      = $('pageHint')
const emptyState    = $('emptyState')
const progressState = $('progressState')
const resultState   = $('resultState')
const errorState    = $('errorState')
const progressLabel = $('progressLabel')
const resultRaw     = $('resultRaw')
const resultPreview = $('resultPreview')
const resultMeta    = $('resultMeta')
const errorDetail   = $('errorDetail')
const engineBadges  = $('engineBadges')
const historyEl     = document.querySelector('.history')

// ── Utils ──
const fmtSize = b => b < 1024 ? b + ' B' : b < 1048576 ? (b/1024).toFixed(1) + ' KB' : (b/1048576).toFixed(1) + ' MB'
const fmtTime = ts => new Date(ts * 1000).toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })

function show(name) {
  emptyState.hidden    = name !== 'empty'
  progressState.hidden = name !== 'progress'
  resultState.hidden   = name !== 'result'
  errorState.hidden    = name !== 'error'
}

// ── Engines ──
const glmKeyRow    = $('glmKeyRow')
const glmKeyInput  = $('glmKeyInput')
const glmKeySave   = $('glmKeySave')
const glmKeyEdit   = $('glmKeyEdit')
const glmKeyChange = $('glmKeyChange')

async function loadEngines() {
  try {
    const res = await fetch('/engines')
    const data = await res.json()
    renderBadges(data)
    updateDots(data)
    updateGlmKeyUI(data.glm_ocr?.available ?? false)
  } catch {
    engineBadges.innerHTML = '<span style="font-family:var(--mono);font-size:10.5px;color:var(--text-4)">engine check failed</span>'
  }
}

function renderBadges(data) {
  engineBadges.innerHTML = Object.values(data).map(e =>
    `<span class="status-badge ${e.available ? 'on' : 'off'}">${e.name}</span>`
  ).join('')
}

function updateDots(data) {
  $$('.engine-dot').forEach(dot => {
    const info = data[dot.dataset.engine]
    if (info) {
      dot.classList.remove('available', 'unavailable')
      dot.classList.add(info.available ? 'available' : 'unavailable')
    }
  })
}

function updateGlmKeyUI(available) {
  glmKeyRow.hidden  = available
  glmKeyEdit.hidden = !available
  if (available) glmKeyInput.value = ''
}

glmKeySave.addEventListener('click', async () => {
  const key = glmKeyInput.value.trim()
  if (!key) return
  glmKeySave.disabled = true
  glmKeySave.textContent = '…'
  try {
    const res = await fetch('/settings/glm_key', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: key }),
    })
    const data = await res.json()
    if (res.ok && data.available) {
      await loadEngines()
    } else {
      glmKeySave.textContent = 'Error'
      setTimeout(() => { glmKeySave.textContent = 'Save'; glmKeySave.disabled = false }, 2000)
      return
    }
  } catch {
    glmKeySave.textContent = 'Error'
    setTimeout(() => { glmKeySave.textContent = 'Save'; glmKeySave.disabled = false }, 2000)
    return
  }
  glmKeySave.textContent = 'Save'
  glmKeySave.disabled = false
})

glmKeyChange.addEventListener('click', e => {
  e.preventDefault()
  glmKeyEdit.hidden = true
  glmKeyRow.hidden  = false
  glmKeyInput.focus()
})

// ── File handling ──
async function checkPageCount(file) {
  if (!file.name.toLowerCase().endsWith('.pdf')) { pageHint.hidden = true; return }
  try {
    const form = new FormData()
    form.append('file', file)
    const res = await fetch('/pdf/pagecount', { method: 'POST', body: form })
    const { pages } = await res.json()
    pageHint.hidden = !(pages && pages > 100)
  } catch { pageHint.hidden = true }
}

function setFile(file) {
  if (!file) return
  state.file = file
  fileName.textContent = file.name
  fileSize.textContent = fmtSize(file.size)
  uploadIdle.hidden = true
  uploadSelected.hidden = false
  uploadZone.classList.add('has-file')
  updateBtn()
  checkPageCount(file)
}

function clearFile() {
  state.file = null
  fileInput.value = ''
  uploadIdle.hidden = false
  uploadSelected.hidden = true
  uploadZone.classList.remove('has-file')
  pageHint.hidden = true
  updateBtn()
  show('empty')
}

function updateBtn() {
  const ready = !!state.file && !state.converting
  convertBtn.disabled = !ready
  convertBtn.classList.toggle('running', state.converting)
  if (state.converting) {
    convertBtnText.textContent = 'Forging…'
    btnSpinner.hidden = false
  } else if (!state.file) {
    convertBtnText.textContent = 'Select a file to begin'
    btnSpinner.hidden = true
  } else {
    convertBtnText.textContent = 'Forge to Markdown'
    btnSpinner.hidden = true
  }
}

// drag & drop
uploadZone.addEventListener('dragover', e => {
  e.preventDefault()
  if (!state.file) uploadZone.classList.add('drag-over')
})
uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('drag-over'))
uploadZone.addEventListener('drop', e => {
  e.preventDefault()
  uploadZone.classList.remove('drag-over')
  const f = e.dataTransfer?.files[0]
  if (f) setFile(f)
})
uploadZone.addEventListener('click', () => { if (!state.file) fileInput.click() })
browseBtn.addEventListener('click', e => { e.stopPropagation(); fileInput.click() })
fileInput.addEventListener('change', () => setFile(fileInput.files[0]))
clearBtn.addEventListener('click', e => { e.stopPropagation(); clearFile() })

// ── Engine select ──
$$('input[name="engine"]').forEach(r => r.addEventListener('change', () => { state.engine = r.value }))

// ── Options ──
optionsToggle.addEventListener('click', () => {
  const open = optionsPanel.classList.toggle('open')
  optionsToggle.classList.toggle('open', open)
})

// ── History ──
historyToggle.addEventListener('click', () => {
  const expand = historyList.hidden
  historyList.hidden = !expand
  historyToggle.classList.toggle('open', expand)
  historyEl.classList.toggle('expanded', expand)
  if (expand) loadHistory()
})

// ── Convert ──
convertBtn.addEventListener('click', startConvert)
retryBtn.addEventListener('click', startConvert)

async function startConvert() {
  if (!state.file || state.converting) return

  const engine  = document.querySelector('input[name="engine"]:checked')?.value || 'docling'
  const forceOcr = $('forceOcr').checked
  const includeImages = $('includeImages').checked
  const pageStart = $('pageStart').value
  const pageEnd   = $('pageEnd').value

  state.converting = true
  state.result = null
  updateBtn()
  show('progress')

  const engineLabels = { docling: 'Docling', mineru: 'MinerU', glm_ocr: 'GLM-OCR' }
  progressLabel.textContent = `${engineLabels[engine] || engine} processing…`

  const form = new FormData()
  form.append('file', state.file)
  form.append('engine', engine === 'glm_ocr' ? 'docling' : engine)
  form.append('force_ocr', forceOcr)
  form.append('include_images', includeImages)
  form.append('output_format', 'markdown')
  if (pageStart) form.append('page_start', pageStart)
  if (pageEnd)   form.append('page_end', pageEnd)

  try {
    const endpoint = engine === 'glm_ocr' ? '/glm/verify' : '/convert'
    const res = await fetch(endpoint, { method: 'POST', body: form })
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: res.statusText }))
      throw new Error(err.detail || 'Request failed')
    }
    const { task_id } = await res.json()
    listenSSE(task_id)
  } catch (err) {
    state.converting = false
    updateBtn()
    showErr(err.message)
  }
}

function listenSSE(taskId) {
  const es = new EventSource(`/progress/${taskId}`)

  es.addEventListener('progress', e => {
    progressLabel.textContent = e.data.replace(/\\n/g, '\n')
  })
  es.addEventListener('result', e => {
    state.result = e.data.replace(/\\n/g, '\n')
  })
  es.addEventListener('done', () => {
    es.close()
    state.converting = false
    updateBtn()
    if (state.result !== null) {
      showResult(state.result)
      loadHistory()
    } else {
      showErr('Conversion finished but no content received.')
    }
  })
  es.addEventListener('fail', e => {
    es.close()
    state.converting = false
    updateBtn()
    showErr(e.data.replace(/\\n/g, '\n'))
  })
  es.onerror = () => {
    if (!state.converting) return
    es.close()
    state.converting = false
    updateBtn()
    showErr('Connection lost.')
  }
}

// ── Result ──
function showResult(md) {
  resultRaw.textContent = md
  try { resultPreview.innerHTML = marked.parse(md) }
  catch { resultPreview.textContent = md }
  resultMeta.textContent = `${md.length.toLocaleString()} chars · ${md.split('\n').length.toLocaleString()} lines`
  show('result')
  setTab('raw')
}

function showErr(msg) {
  errorDetail.textContent = msg
  show('error')
}

// tabs
tabRaw.addEventListener('click',     () => setTab('raw'))
tabPreview.addEventListener('click', () => setTab('preview'))
function setTab(t) {
  tabRaw.classList.toggle('active', t === 'raw')
  tabPreview.classList.toggle('active', t === 'preview')
  resultRaw.hidden     = t !== 'raw'
  resultPreview.hidden = t !== 'preview'
}

// actions
copyBtn.addEventListener('click', async () => {
  if (!state.result) return
  await navigator.clipboard.writeText(state.result)
  copyBtn.classList.add('flash')
  const orig = copyBtn.innerHTML
  copyBtn.innerHTML = '✓ Copied'
  setTimeout(() => { copyBtn.classList.remove('flash'); copyBtn.innerHTML = orig }, 1800)
})

downloadBtn.addEventListener('click', () => {
  if (!state.result) return
  const name = (state.file?.name || 'output').replace(/\.[^.]+$/, '') + '.md'
  const url = URL.createObjectURL(new Blob([state.result], { type: 'text/markdown' }))
  Object.assign(document.createElement('a'), { href: url, download: name }).click()
  URL.revokeObjectURL(url)
})

openFolderBtn.addEventListener('click', () =>
  fetch('/open_folder', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
)

// ── History ──
async function loadHistory() {
  try {
    const { items } = await fetch('/outputs/recent?limit=20').then(r => r.json())
    renderHistory(items || [])
  } catch { /* silent */ }
}

function renderHistory(items) {
  if (!items.length) {
    historyList.innerHTML = '<span class="chip-meta" style="padding:4px 0">No recent conversions</span>'
    return
  }
  historyList.innerHTML = items.map(it => `
    <div class="history-chip" data-path="${it.path}">
      <span class="chip-name">${it.name}</span>
      <span class="chip-meta">${fmtSize(it.size)} · ${fmtTime(it.modified)}</span>
    </div>
  `).join('')
  historyList.querySelectorAll('.history-chip').forEach(el => {
    el.addEventListener('click', async () => {
      try {
        const data = await fetch('/outputs/read', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ path: el.dataset.path })
        }).then(r => r.json())
        state.result = data.content
        state.file = { name: data.name }
        showResult(data.content)
      } catch (e) { showErr('Cannot read file: ' + e.message) }
    })
  })
}

// ── Init ──
loadEngines()
show('empty')
updateBtn()
