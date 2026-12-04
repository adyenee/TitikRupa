(() => {
  "use strict";

  // Same-origin by default (local development); cloud frontend can point to Render.
  const API_BASE = String(window.TITIKRUPA_API_BASE || "").trim().replace(/\/+$/, "");
  function apiUrl(path) {
    const normalized = path.startsWith("/") ? path : `/${path}`;
    return `${API_BASE}${normalized}`;
  }

  const state = {
    meta: null, sessionId: null, filename: "", sourceFile: null,
    upload: null, analysis: null, pageCount: 1, pageIndex: 0,
    activeLens: "original", zoom: 1, showBoxes: true,
    selectedElementId: null, focusedFindingIndex: null, findingFilter: "all", reviewedFindings: new Set(),
    lastCvOutput: null, lastCvOperation: null, lastCvMetrics: null, lastCvToolId: null, secondFile: null,
    theme: localStorage.getItem("tr_theme") || "ivory", busy: false,
  };

  const $ = (id) => document.getElementById(id);
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;", "'":"&#39;"}[c]));
  const imageUrl = (base64) => `data:image/png;base64,${base64 || ""}`;
  const fmt = (value, digits = 1) => typeof value === "number" && Number.isFinite(value) ? value.toFixed(digits) : (value ?? "—");

  async function responseJson(response) {
    const raw = await response.text();
    let data;
    try { data = raw ? JSON.parse(raw) : {}; }
    catch (_) {
      const excerpt = raw.replace(/\s+/g, " ").slice(0, 180);
      throw new Error(`Server mengirim respons yang bukan JSON (HTTP ${response.status}). ${excerpt || "Respons kosong."}`);
    }
    if (!response.ok) throw new Error(data.detail || data.error || `Permintaan gagal (HTTP ${response.status}).`);
    return data;
  }

  function showToast(message) {
    const el = $("toast");
    el.textContent = message;
    el.classList.remove("hidden");
    el.classList.add("show");
    clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => { el.classList.remove("show"); el.classList.add("hidden"); }, 3200);
  }

  function setLoading(show, title = "Menganalisis desain…", sub = "Mendeteksi teks, elemen visual, warna, komposisi, dan indikator Computer Vision.") {
    $("loadingTitle").textContent = title;
    $("loadingSub").textContent = sub;
    $("loadingOverlay").classList.toggle("hidden", !show);
    state.busy = show;
  }

  function applyTheme(theme) {
    state.theme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("tr_theme", theme);
  }
  function toggleTheme() { applyTheme(state.theme === "ivory" ? "obsidian" : "ivory"); }

  const GUIDE_STEPS = [
    {title:"Selamat datang di TitikRupa",text:"TitikRupa membantu mengevaluasi komposisi, warna, tipografi, keterbacaan, dan kesiapan media melalui analisis visual.",tip:"Mulai dari Audit Desain untuk memeriksa poster, feed, presentasi, atau dokumen."},
    {title:"Unggah desain dan tentukan target",text:"Tarik file ke area unggah atau pilih dari perangkat. Pilih target media yang sesuai agar rasio dan kesiapan output dapat diperiksa dengan konteks yang benar.",tip:"PNG, JPG, WEBP, PDF, PPTX, DOCX, dan beberapa format dokumen didukung."},
    {title:"Baca temuan langsung di kanvas",text:"Kotak T menandai area teks dan V menandai kandidat visual. Pilih temuan atau elemen untuk menyorot dan memperbesar area yang perlu diperiksa.",tip:"Gunakan tombol zoom dan Fit untuk kembali melihat seluruh halaman."},
    {title:"Alat visual terhubung ke audit",text:"TitikRupa memilih alat bantu berdasarkan masalah yang ditemukan. Kamu juga dapat membuka alat visual lain jika ingin mencoba peningkatan tambahan.",tip:"Hasil pemrosesan bisa dibandingkan dengan desain asli sebelum diunduh."},
  ];
  let guideIndex = 0;
  function renderGuide() {
    const step = GUIDE_STEPS[guideIndex];
    $("guideStepLabel").textContent = `LANGKAH ${String(guideIndex + 1).padStart(2,"0")} / 04`;
    $("guideTitle").textContent = step.title;
    $("guideText").textContent = step.text;
    $("guideTip").textContent = step.tip;
    $("guideProgressBar").style.width = `${((guideIndex + 1) / GUIDE_STEPS.length) * 100}%`;
    $("guidePrevBtn").disabled = guideIndex === 0;
    $("guideNextBtn").textContent = guideIndex === GUIDE_STEPS.length - 1 ? "Selesai ✓" : "Lanjutkan →";
  }
  function openGuide() { guideIndex = 0; renderGuide(); $("quickGuideModal").classList.remove("hidden"); }
  function closeGuide() { $("quickGuideModal").classList.add("hidden"); localStorage.setItem("tr_guide_seen_v24", "1"); }

  let productTourSteps = [];
  let productTourIndex = 0;
  let productTourResize = null;
  function beginProductTour() {
    closeGuide();
    if (state.analysis) {
      productTourSteps = [
        {target:"#stageViewport", title:"Kanvas pemeriksaan", text:"Desain tampil di area ini. Kamu bisa memperbesar, memperkecil, dan melihat penanda elemen langsung di atas karya.", before:() => switchTab("overview")},
        {target:".inspector-tabs [data-tab='findings']", title:"Temuan yang perlu diperhatikan", text:"Buka daftar temuan untuk melihat alasan, dampak, dan saran yang dihasilkan dari audit desain.", before:() => switchTab("findings")},
        {target:"#findingsList [data-jump-finding]", fallback:"#findingsList", title:"Lihat lokasi masalah", text:"Tekan tombol ini untuk memusatkan kanvas ke area yang dimaksud. Area tersebut akan diberi sorotan berdenyut agar mudah ditemukan.", autoAdvanceOnClick:true, before:() => switchTab("findings")},
        {target:"#stageViewport", title:"Area masalah langsung disorot", text:"Setelah tombol lokasi ditekan, kanvas memperbesar area yang relevan dan menambahkan bingkai berpendar serta penanda agar titiknya mudah terlihat.", before:() => switchTab("overview")},
        {target:"#smartAdviceList", title:"Saran yang sesuai dengan desain", text:"Bagian ini hanya menampilkan tindakan yang relevan dengan temuanmu. Jika tidak ada alat otomatis yang cocok, TitikRupa akan menjelaskan langkah manual yang lebih tepat.", before:() => switchTab("overview")},
        {target:"#smartToolsGrid", title:"Perbaikan yang kontekstual", text:"Di sini muncul alat yang cocok dengan masalah pada desain aktif. Alat yang tidak berhubungan tidak akan dipaksakan sebagai rekomendasi.", before:() => switchTab("cv7")},
        {target:".other-tools-details summary", title:"Alat visual lainnya", text:"Buka bagian ini jika ingin menjelajahi semua teknologi visual, meskipun tidak sedang direkomendasikan untuk temuan saat ini."},
        {target:"#lensDock", title:"Akses cepat dari kanvas", text:"Dock ini menyediakan akses cepat ke tampilan audit dan alat visual. Pilih alat sesuai kebutuhan, lalu bandingkan hasilnya dengan desain asli."},
        {target:"#exportToggleBtn", title:"Simpan hasil audit", text:"Setelah selesai meninjau, ekspor laporan dan data pendukung sesuai kebutuhan."},
      ];
    } else {
      productTourSteps = [
        {target:"#dropZone", title:"Mulai dari file desain", text:"Klik area ini atau tarik file desain ke dalamnya. TitikRupa akan memeriksa gambar, poster, feed, maupun dokumen yang didukung."},
        {target:"#landingPreset", title:"Pilih tujuan desain", text:"Tentukan media tujuan agar pemeriksaan rasio dan kesiapan output mengikuti kebutuhan desainmu."},
        {target:"#demoPosterBtn", title:"Coba dengan desain demo", text:"Jika belum siap mengunggah file, gunakan poster demo untuk melihat alur audit. Setelah masuk ke studio, buka tombol bantuan untuk tur fitur lengkap."},
      ];
    }
    productTourIndex = 0;
    $("productTour").classList.remove("hidden");
    if (!productTourResize) {
      productTourResize = () => renderProductTourStep();
      window.addEventListener("resize", productTourResize);
    }
    renderProductTourStep();
  }

  function renderProductTourStep() {
    if ($("productTour").classList.contains("hidden")) return;
    if (productTourIndex < 0) productTourIndex = 0;
    if (productTourIndex >= productTourSteps.length) return endProductTour();
    const step = productTourSteps[productTourIndex];
    if (typeof step.before === "function") step.before();
    requestAnimationFrame(() => {
      let target = document.querySelector(step.target);
      if (!target && step.fallback) target = document.querySelector(step.fallback);
      if (!target || target.getClientRects().length === 0) {
        productTourIndex += 1;
        if (productTourIndex < productTourSteps.length) renderProductTourStep();
        else endProductTour();
        return;
      }
      target.scrollIntoView({behavior:"smooth", block:"center", inline:"nearest"});
      if (step.autoAdvanceOnClick) {
        target.addEventListener("click", () => {
          if (productTourSteps[productTourIndex] === step) {
            productTourIndex += 1;
            renderProductTourStep();
          }
        }, {once:true});
      }
      window.setTimeout(() => {
        if ($("productTour").classList.contains("hidden")) return;
        const rect = target.getBoundingClientRect();
        const pad = 8;
        const left = Math.max(7, rect.left - pad);
        const top = Math.max(7, rect.top - pad);
        const width = Math.min(window.innerWidth - left - 7, rect.width + pad * 2);
        const height = Math.min(window.innerHeight - top - 7, rect.height + pad * 2);
        const spotlight = $("tourSpotlight");
        spotlight.style.left = `${left}px`;
        spotlight.style.top = `${top}px`;
        spotlight.style.width = `${Math.max(24, width)}px`;
        spotlight.style.height = `${Math.max(24, height)}px`;
        const card = $("tourCard");
        const cardWidth = Math.min(360, window.innerWidth - 28);
        card.style.width = `${cardWidth}px`;
        $("tourCounter").textContent = `${productTourIndex + 1} / ${productTourSteps.length}`;
        $("tourTitle").textContent = step.title;
        $("tourText").textContent = step.text;
        $("tourPrevBtn").disabled = productTourIndex === 0;
        $("tourNextBtn").textContent = productTourIndex === productTourSteps.length - 1 ? "Selesai ✓" : "Berikutnya →";
        const cardHeight = card.offsetHeight || 190;
        const placeBelow = rect.bottom + cardHeight + 22 < window.innerHeight;
        const cardTop = placeBelow ? Math.min(window.innerHeight - cardHeight - 12, rect.bottom + 18) : Math.max(12, rect.top - cardHeight - 18);
        const cardLeft = Math.max(12, Math.min(window.innerWidth - cardWidth - 12, rect.left + rect.width / 2 - cardWidth / 2));
        card.style.left = `${cardLeft}px`;
        card.style.top = `${cardTop}px`;
      }, 320);
    });
  }

  function endProductTour() {
    $("productTour").classList.add("hidden");
    if (productTourResize) {
      window.removeEventListener("resize", productTourResize);
      productTourResize = null;
    }
  }


  function isStudioVisible() { return !$("studioView").classList.contains("hidden"); }
  function selectedPreset() {
    return (isStudioVisible() ? $("presetSelect")?.value : $("landingPreset")?.value) || "Instagram feed 4:5";
  }
  function selectedOutputMode() {
    return (isStudioVisible() ? $("outputMode")?.value : $("landingOutputMode")?.value) || "digital";
  }
  function syncPrintFields() {
    const visible = selectedOutputMode() === "print";
    $("landingPrintFields").classList.toggle("hidden", !visible);
  }
  function syncPresetDimensions(name, landing = true) {
    const preset = state.meta?.presets?.find((item) => item.name === name);
    if (!preset) return;
    if (landing) $("landingOutputMode").value = preset.mode || "digital";
    else $("outputMode").value = preset.mode || "digital";
    if (preset.width_cm) $("landingPrintWidth").value = preset.width_cm;
    if (preset.height_cm) $("landingPrintHeight").value = preset.height_cm;
    syncPrintFields();
  }

  async function init() {
    applyTheme(state.theme);
    bindEvents();
    try {
      const meta = await responseJson(await fetch(apiUrl("/api/meta"), {cache:"no-store"}));
      state.meta = meta;
      populatePresets();
      syncPresetDimensions($("landingPreset").value, true);
      populateCvChapters();
      populateLensDock();
      renderSmartTools();
    } catch (error) {
      showToast(`Metadata aplikasi belum termuat: ${error.message}`);
    }
    if (!localStorage.getItem("tr_guide_seen_v24")) openGuide();
  }

  function populatePresets() {
    const presets = state.meta?.presets || [];
    [$("landingPreset"), $("presetSelect")].forEach((select) => {
      select.innerHTML = presets.map((p) => `<option value="${escapeHtml(p.name)}">${escapeHtml(p.name)}</option>`).join("");
      if ([...select.options].some((o) => o.value === "Instagram feed 4:5")) select.value = "Instagram feed 4:5";
    });
  }

  function bindEvents() {
    ["landingThemeBtn", "studioThemeBtn"].forEach((id) => $(id).addEventListener("click", toggleTheme));
    ["guideBtn", "studioGuideBtn"].forEach((id) => $(id).addEventListener("click", openGuide));
    $("guideCloseBtn").addEventListener("click", closeGuide);
    $("guideTourBtn").addEventListener("click", beginProductTour);
    $("tourCloseBtn").addEventListener("click", endProductTour);
    $("tourPrevBtn").addEventListener("click", () => { productTourIndex = Math.max(0, productTourIndex - 1); renderProductTourStep(); });
    $("tourNextBtn").addEventListener("click", () => { if (productTourIndex >= productTourSteps.length - 1) endProductTour(); else { productTourIndex += 1; renderProductTourStep(); } });
    document.addEventListener("keydown", (event) => { if (event.key === "Escape" && !$("productTour").classList.contains("hidden")) endProductTour(); });
    $("guideSkipBtn").addEventListener("click", closeGuide);
    $("guidePrevBtn").addEventListener("click", () => { guideIndex = Math.max(0, guideIndex - 1); renderGuide(); });
    $("guideNextBtn").addEventListener("click", () => { if (guideIndex >= GUIDE_STEPS.length - 1) closeGuide(); else { guideIndex++; renderGuide(); } });
    $("quickGuideModal").addEventListener("click", (event) => { if (event.target === $("quickGuideModal")) closeGuide(); });

    const dropZone = $("dropZone"), fileInput = $("fileInput");
    dropZone.addEventListener("click", () => fileInput.click());
    dropZone.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); fileInput.click(); } });
    ["dragenter", "dragover"].forEach((name) => dropZone.addEventListener(name, (event) => { event.preventDefault(); dropZone.classList.add("dragover"); }));
    ["dragleave", "drop"].forEach((name) => dropZone.addEventListener(name, (event) => { event.preventDefault(); dropZone.classList.remove("dragover"); }));
    dropZone.addEventListener("drop", (event) => { const file = event.dataTransfer?.files?.[0]; if (file) uploadFile(file); });
    fileInput.addEventListener("change", () => { if (fileInput.files?.[0]) uploadFile(fileInput.files[0]); fileInput.value = ""; });
    $("demoPosterBtn").addEventListener("click", loadDemoPoster);
    $("uploadAnotherBtn").addEventListener("click", () => fileInput.click());
    $("backHomeBtn").addEventListener("click", () => { $("studioView").classList.add("hidden"); $("landingView").classList.remove("hidden"); window.scrollTo({top:0,behavior:"smooth"}); });

    $("landingOutputMode").addEventListener("change", syncPrintFields);
    $("landingPreset").addEventListener("change", () => {
      syncPresetDimensions($("landingPreset").value, true);
      syncPrintFields();
    });
    $("presetSelect").addEventListener("change", () => {
      syncPresetDimensions($("presetSelect").value, false);
      if (state.sourceFile) reuploadWithSettings();
    });
    $("outputMode").addEventListener("change", () => { if (state.sourceFile) reuploadWithSettings(); });

    $("zoomInBtn").addEventListener("click", () => setZoom(state.zoom + 0.15));
    $("zoomOutBtn").addEventListener("click", () => setZoom(state.zoom - 0.15));
    $("zoomFitBtn").addEventListener("click", fitCanvas);
    $("toggleBoxes").addEventListener("change", (event) => { state.showBoxes = event.target.checked; renderBoxOverlay(); });

    document.querySelectorAll(".tab-btn").forEach((button) => button.addEventListener("click", () => switchTab(button.dataset.tab)));
    document.querySelectorAll(".filter-pill").forEach((button) => button.addEventListener("click", () => {
      document.querySelectorAll(".filter-pill").forEach((item) => item.classList.toggle("active", item === button));
      state.findingFilter = button.dataset.filter;
      renderFindings();
    }));
    $("exportToggleBtn").addEventListener("click", (event) => { event.stopPropagation(); $("exportMenu").classList.toggle("hidden"); });
    document.addEventListener("click", () => $("exportMenu").classList.add("hidden"));
    document.querySelectorAll("#exportMenu [data-export]").forEach((button) => button.addEventListener("click", () => exportReport(button.dataset.export)));

    $("cvChapterSelect").addEventListener("change", renderCvOperationOptions);
    $("cvOperationSelect").addEventListener("change", renderCvOperationDescription);
    $("cvRunBtn").addEventListener("click", () => runCvOperation($("cvOperationSelect").value, collectCvParams(), false));
    $("cvSecondFrame").addEventListener("change", () => { state.secondFile = $("cvSecondFrame").files?.[0] || null; });
    $("cvShowOnCanvas").addEventListener("click", applyCvOutputToCanvas);
    $("cvCompareBtn").addEventListener("click", showCvComparison);
    $("cvDownloadBtn").addEventListener("click", downloadCvOutput);
    $("compareRange").addEventListener("input", updateComparePosition);

    $("stageImage").addEventListener("load", () => { if (state.activeLens === "original") renderBoxOverlay(); });
  }

  async function uploadFile(file, options = {}) {
    if (!file) return;
    if (file.size > 24 * 1024 * 1024) { showToast("Ukuran file maksimal 24 MB."); return; }
    state.sourceFile = file;
    const presetForUpload = selectedPreset();
    const outputForUpload = selectedOutputMode();
    setLoading(true, `Memproses ${file.name}…`, "Merender halaman, membaca teks, memetakan elemen visual, dan menghitung indikator desain.");
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("target_preset", presetForUpload);
      form.append("output_mode", outputForUpload);
      form.append("print_width_cm", $("landingPrintWidth").value || "60");
      form.append("print_height_cm", $("landingPrintHeight").value || "80");
      form.append("target_ppi", $("landingTargetPpi").value || "300");
      const upload = await responseJson(await fetch(apiUrl("/api/analyze"), {method:"POST", body:form}));
      state.sessionId = upload.session_id;
      state.upload = upload;
      state.filename = upload.filename || file.name;
      state.pageCount = upload.page_count || 1;
      state.pageIndex = 0;
      state.reviewedFindings.clear();
      await loadAuditPage(0, false);
      $("landingView").classList.add("hidden");
      $("studioView").classList.remove("hidden");
      if (!$("productTour").classList.contains("hidden")) endProductTour();
      $("presetSelect").value = presetForUpload;
      $("outputMode").value = outputForUpload;
      $("cvSourceName").textContent = state.filename;
      if (!options.silent) showToast("Audit desain selesai. Pilih temuan atau lensa untuk mulai inspeksi.");
      window.scrollTo({top:0,behavior:"smooth"});
    } catch (error) {
      showToast(error.message || "File gagal diproses.");
      console.error(error);
    } finally { setLoading(false); }
  }

  async function reuploadWithSettings() {
    if (!state.sourceFile || state.busy) return;
    const file = state.sourceFile;
    const currentPage = state.pageIndex;
    await uploadFile(file, {silent:true});
    if (state.sessionId && currentPage > 0 && currentPage < state.pageCount) await loadAuditPage(currentPage);
  }

  function loadDemoPoster() {
    const canvas = document.createElement("canvas");
    canvas.width = 1080; canvas.height = 1350;
    const ctx = canvas.getContext("2d");
    const gradient = ctx.createLinearGradient(0, 0, 1080, 1350);
    gradient.addColorStop(0, "#F6F0E8"); gradient.addColorStop(0.55, "#E6F5EE"); gradient.addColorStop(1, "#FCE7F1");
    ctx.fillStyle = gradient; ctx.fillRect(0, 0, 1080, 1350);
    ctx.fillStyle = "#142033"; ctx.font = "700 30px Arial"; ctx.fillText("MALANG CREATIVE WEEK · 2026", 88, 120);
    ctx.fillStyle = "#142033"; ctx.font = "800 112px Arial"; ctx.fillText("Make space", 88, 330);
    ctx.fillStyle = "#059669"; ctx.font = "italic 800 118px Arial"; ctx.fillText("for ideas.", 88, 455);
    ctx.fillStyle = "#F472B6"; ctx.beginPath(); ctx.arc(800, 720, 205, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#4F46E5"; ctx.beginPath(); ctx.roundRect(530, 800, 420, 230, 38); ctx.fill();
    ctx.fillStyle = "#10B981"; ctx.beginPath(); ctx.arc(545, 1030, 105, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#475569"; ctx.font = "500 31px Arial"; ctx.fillText("A visual exploration of form, color and balance.", 88, 700);
    ctx.fillStyle = "#142033"; ctx.font = "700 24px Arial"; ctx.fillText("WORKSHOP · EXHIBITION · OPEN STUDIO", 88, 1190);
    ctx.fillStyle = "#64748B"; ctx.font = "500 20px Arial"; ctx.fillText("12—14 AUGUST 2026  /  MALANG, INDONESIA", 88, 1230);
    canvas.toBlob((blob) => {
      if (!blob) { showToast("Demo poster gagal dibuat."); return; }
      uploadFile(new File([blob], "titikrupa-demo-poster.png", {type:"image/png"}));
    }, "image/png");
  }

  async function loadAuditPage(page, showLoading = true) {
    if (!state.sessionId) return;
    if (showLoading) setLoading(true, `Memuat halaman ${page + 1}…`, "Memperbarui temuan, pointing, dan indikator desain.");
    try {
      const data = await responseJson(await fetch(apiUrl(`/api/session/${state.sessionId}?page=${page}`), {cache:"no-store"}));
      state.pageIndex = page;
      state.analysis = data;
      state.activeLens = "original";
      state.selectedElementId = null;
      state.focusedFindingIndex = null;
      state.lastCvOutput = null;
      state.lastCvOperation = null;
      state.lastCvMetrics = null;
      state.lastCvToolId = null;
      state.secondFile = null;
      $("cvSecondFrame").value = "";
      $("cvOutputImage").hidden = true;
      $("cvOutputFrame").querySelector(".cv-output-empty")?.classList.remove("hidden");
      $("cvOutputMetrics").innerHTML = "";
      $("cvShowOnCanvas").disabled = true;
      $("cvCompareBtn").disabled = true;
      $("cvDownloadBtn").disabled = true;
      $("cvSmartAdvice").classList.add("hidden");
      $("cvSourceName").textContent = `${state.filename} · halaman ${page + 1}`;
      renderWorkspace();
    } finally { if (showLoading) setLoading(false); }
  }

  function switchTab(tab) {
    document.querySelectorAll(".tab-btn").forEach((button) => button.classList.toggle("active", button.dataset.tab === tab));
    document.querySelectorAll(".tab-panel").forEach((panel) => panel.classList.toggle("active", panel.id === `tab-${tab}`));
  }

  function renderWorkspace() {
    const a = state.analysis;
    if (!a) return;
    $("fileNameLabel").textContent = state.filename;
    $("fileDimsLabel").textContent = `${a.width.toLocaleString()} × ${a.height.toLocaleString()} px`;
    $("ocrStatusPill").textContent = a.ocr_status || "OCR";
    $("ocrStatusPill").title = a.ocr_status || "Status OCR";
    renderDeckStrip();
    renderOverview();
    renderFindings();
    renderCvChapters();
    renderElementsList();
    renderSmartAdvice();
    renderSmartTools();
    populateLensDock();
    setStageImage(a.images.original, "original");
    switchTab("overview");
    $("findingsCountBadge").textContent = (a.findings || []).length;
    $("elementsCountBadge").textContent = (a.text_count || 0) + (a.visual_count || 0);
    $("cvRunBtn").disabled = false;
  }

  function renderDeckStrip() {
    const strip = $("deckStrip");
    if (!state.upload || state.pageCount <= 1) { strip.classList.add("hidden"); return; }
    strip.classList.remove("hidden");
    $("deckTitle").textContent = `Dokumen multi-halaman · ${state.pageCount} halaman`;
    $("deckConsistencyBadge").textContent = state.upload.metadata?.warning || "Pilih halaman untuk ditinjau";
    $("deckThumbs").innerHTML = (state.upload.pages || []).map((page) => `<button class="deck-thumb${page.index === state.pageIndex ? " active" : ""}" data-page="${page.index}"><img src="${imageUrl(page.thumbnail)}" alt="Halaman ${page.index + 1}"><span>Hal ${page.index + 1}</span></button>`).join("");
    $("deckThumbs").querySelectorAll("[data-page]").forEach((button) => button.addEventListener("click", () => loadAuditPage(Number(button.dataset.page))));
  }

  function indicatorScores(a) {
    const layout = a.layout || {}, aspect = a.aspect || {}, palette = a.palette || {}, hierarchy = a.hierarchy || {};
    const text = (a.reliable_detections || []).filter((item) => item.contrast?.ratio != null);
    const contrastAvg = text.length ? text.reduce((sum, item) => sum + item.contrast.ratio, 0) / text.length : 5;
    const scores = [
      {label:"Komposisi", value:Math.max(0, 100 - Math.min(100, (layout.horizontal_balance_delta || 0) * 1.2 + (layout.vertical_balance_delta || 0) * 0.7))},
      {label:"Alignment", value:Math.max(0, Math.min(100, layout.alignment_share_percent ?? 55))},
      {label:"Keterbacaan", value:Math.max(0, Math.min(100, contrastAvg / 7 * 100))},
      {label:"Hierarki", value:hierarchy.groups?.length >= 2 ? 82 : (a.text_count ? 62 : 45)},
      {label:"Format", value:Math.max(0, 100 - Math.min(100, (aspect.delta_percent || 0) * 2.5))},
      {label:"Kepadatan", value:Math.max(0, 100 - Math.min(100, Math.abs((layout.whitespace_percent ?? 50) - 48) * 1.45))},
    ];
    return scores;
  }

  function renderOverview() {
    const a = state.analysis;
    const scores = indicatorScores(a);
    const score = Math.round(scores.reduce((sum, item) => sum + item.value, 0) / scores.length);
    const circ = 2 * Math.PI * 46;
    $("overallRingArc").style.strokeDashoffset = `${circ * (1 - score / 100)}`;
    $("overallScoreNum").textContent = score;
    $("overallVerdict").textContent = score >= 82 ? "Indikator relatif kuat" : score >= 65 ? "Ada ruang optimasi" : "Perlu peninjauan visual";
    $("overallSub").textContent = `${a.text_count} teks · ${a.visual_count} kandidat visual · ${(a.findings || []).length} temuan. Indeks ini heuristik, bukan penilaian estetika mutlak.`;
    renderRadar(scores);
    renderQuickKpis(a);
    renderPalette(a.palette);
    drawHistogram(a);
  }

  function renderRadar(scores) {
    const size = 256, cx = size / 2, cy = size / 2, maxR = 82, n = scores.length;
    const angle = (i) => -Math.PI / 2 + i * 2 * Math.PI / n;
    let rings = "", axes = "", labels = ""; const points = [], dots = "";
    [0.25, 0.5, 0.75, 1].forEach((factor) => {
      const pts = scores.map((_, i) => `${cx + Math.cos(angle(i)) * maxR * factor},${cy + Math.sin(angle(i)) * maxR * factor}`).join(" ");
      rings += `<polygon points="${pts}" fill="none" stroke="var(--border-strong)" stroke-width="1"/>`;
    });
    scores.forEach((item, i) => {
      const a = angle(i), r = maxR * item.value / 100;
      axes += `<line x1="${cx}" y1="${cy}" x2="${cx + Math.cos(a) * maxR}" y2="${cy + Math.sin(a) * maxR}" stroke="var(--border)"/>`;
      points.push(`${cx + Math.cos(a) * r},${cy + Math.sin(a) * r}`);
      labels += `<text x="${cx + Math.cos(a) * (maxR + 23)}" y="${cy + Math.sin(a) * (maxR + 20)}" text-anchor="middle" fill="var(--ink-2)" font-size="9" font-weight="700">${item.label}</text>`;
    });
    $("radarContainer").innerHTML = `<svg viewBox="0 0 ${size} ${size}" role="img" aria-label="Profil indikator audit">${rings}${axes}<polygon points="${points.join(" ")}" fill="var(--emerald-soft)" stroke="var(--emerald)" stroke-width="2.5"/>${labels}</svg>`;
    $("radarLegend").innerHTML = scores.map((item) => `<div class="rl-item"><span>${item.label}</span><b>${Math.round(item.value)}</b></div>`).join("");
  }

  function renderQuickKpis(a) {
    const kpis = [
      ["Teks terdeteksi", a.text_count, a.ocr_status || "OCR"],
      ["Area visual", a.visual_count, "Kandidat non-teks"],
      ["Whitespace", `${fmt(a.layout.whitespace_percent)}%`, "Estimasi ruang kosong"],
      ["Selisih rasio", `${fmt(a.aspect.delta_percent)}%`, a.aspect.status],
    ];
    $("quickKpis").innerHTML = kpis.map(([label, value, note]) => `<div class="kpi-box"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong><small>${escapeHtml(note)}</small></div>`).join("");
  }

  function renderPalette(palette) {
    const colors = palette?.colors || [];
    $("harmonyBadge").textContent = palette?.harmony || "—";
    $("paletteStrip").innerHTML = colors.map((color) => `<span class="swatch-dot" style="background:${escapeHtml(color.hex)}" title="${escapeHtml(color.hex)} · ${fmt(color.share_percent)}%"></span>`).join("");
    $("paletteList").innerHTML = colors.map((color) => `<button class="swatch-btn" data-hex="${escapeHtml(color.hex)}"><span class="swatch-dot" style="background:${escapeHtml(color.hex)}"></span><b>${escapeHtml(color.hex)}</b><small>${fmt(color.share_percent)}%</small></button>`).join("");
    $("paletteList").querySelectorAll("[data-hex]").forEach((button) => button.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(button.dataset.hex); showToast(`Warna ${button.dataset.hex} disalin.`); }
      catch (_) { showToast(`Kode warna: ${button.dataset.hex}`); }
    }));
    $("harmonyNote").textContent = palette?.harmony_note || "Palet merupakan estimasi dari pengelompokan warna dominan.";
  }

  function drawHistogram(a) {
    const canvas = $("histogramCanvas"), ctx = canvas.getContext("2d");
    const img = new Image();
    img.onload = () => {
      const temp = document.createElement("canvas"); temp.width = 180; temp.height = 180;
      const tctx = temp.getContext("2d", {willReadFrequently:true}); tctx.drawImage(img, 0, 0, temp.width, temp.height);
      const pixels = tctx.getImageData(0, 0, temp.width, temp.height).data;
      const hist = new Array(32).fill(0);
      for (let i = 0; i < pixels.length; i += 4) {
        const lum = Math.round((0.2126 * pixels[i] + 0.7152 * pixels[i+1] + 0.0722 * pixels[i+2]) / 255 * 31);
        hist[lum]++;
      }
      const max = Math.max(1, ...hist); ctx.clearRect(0, 0, canvas.width, canvas.height);
      const w = canvas.width / hist.length;
      hist.forEach((value, index) => {
        const h = (value / max) * (canvas.height - 12);
        ctx.fillStyle = "#10B981"; ctx.globalAlpha = 0.82;
        ctx.fillRect(index * w + 1, canvas.height - h, Math.max(1, w - 2), h);
      });
      ctx.globalAlpha = 1;
      $("histClassBadge").textContent = "Luminans";
      $("histMetaRow").innerHTML = `<span>Low</span><b>${hist.slice(0, 8).reduce((a,b)=>a+b,0)}</b><span>Mid</span><b>${hist.slice(8,24).reduce((a,b)=>a+b,0)}</b><span>High</span><b>${hist.slice(24).reduce((a,b)=>a+b,0)}</b>`;
    };
    img.src = imageUrl(a.images.original);
  }

  function allElements() {
    const a = state.analysis;
    if (!a) return {texts:[], visuals:[], all:[]};
    const reliable = a.reliable_detections || [];
    const texts = (a.detections || []).map((item, index) => {
      const point = item.point_id || reliable.find((r) => r.x === item.x && r.y === item.y && r.text === item.text)?.point_id;
      return {...item, id: point ? `T${point}` : `OCR${index + 1}`, width:item.w, height:item.h, elementType:"text"};
    });
    const visuals = (a.visual_elements || []).map((item, index) => ({...item, id:`V${item.id || index + 1}`, width:item.w, height:item.h, elementType:"visual"}));
    return {texts, visuals, all:[...texts.filter((t)=>!t.id.startsWith("OCR")), ...visuals]};
  }

  function renderElementsList() {
    const {texts, visuals} = allElements();
    $("textElementsList").innerHTML = texts.length ? texts.map((item) => `<button class="el-row${state.selectedElementId === item.id ? " active" : ""}" data-el="${item.id}"><div class="el-row-left"><span class="el-id-badge text">${item.id}</span><div><div class="el-row-title">${escapeHtml(item.text)}</div><div class="el-row-sub">OCR ${Math.round((item.confidence || 0) * 100)}% · ${item.display_height || item.h}px</div></div></div><span class="pill ${(item.contrast?.ratio || 0) < 4.5 ? "pill-amber" : "pill-emerald"}">${item.contrast?.ratio ? `${fmt(item.contrast.ratio,1)}:1` : "—"}</span></button>`).join("") : `<div class="card"><p class="card-note">Tidak ada teks yang dikenali. Pastikan OCR tersedia atau lanjutkan evaluasi visual.</p></div>`;
    $("visualElementsList").innerHTML = visuals.length ? visuals.map((item) => `<button class="el-row${state.selectedElementId === item.id ? " active" : ""}" data-el="${item.id}"><div class="el-row-left"><span class="el-id-badge visual">${item.id}</span><div><div class="el-row-title">${escapeHtml(item.kind || "Elemen visual")}</div><div class="el-row-sub">${item.width} × ${item.height}px · ${fmt(item.area_percent)}% kanvas</div></div></div><span class="swatch-dot" style="background:${escapeHtml(item.dominant_hex || "#10B981")}"></span></button>`).join("") : `<div class="card"><p class="card-note">Tidak ada kandidat visual terpisah.</p></div>`;
    document.querySelectorAll(".el-row[data-el]").forEach((button) => button.addEventListener("click", () => inspectElement(button.dataset.el)));
    $("textCountLbl").textContent = `${texts.length} item`;
    $("visualCountLbl").textContent = `${visuals.length} item`;
  }

  function renderBoxOverlay() {
    const svg = $("boxOverlaySvg"), a = state.analysis;
    if (!a || state.activeLens !== "original" || !state.showBoxes) { svg.innerHTML = ""; svg.style.pointerEvents = "none"; return; }
    svg.style.pointerEvents = "auto";
    svg.setAttribute("viewBox", `0 0 ${a.width} ${a.height}`);
    const stroke = Math.max(2, Math.round(a.width / 650));
    const font = Math.max(15, Math.round(a.width / 65));
    let markup = "";
    const {texts, visuals} = allElements();
    visuals.forEach((item) => {
      const selected = state.selectedElementId === item.id ? " selected" : "";
      markup += `<g data-el-id="${item.id}"><rect class="box-rect${selected}" x="${item.x}" y="${item.y}" width="${item.width}" height="${item.height}" rx="${stroke * 2}" fill="#10B981" fill-opacity=".07" stroke="#059669" stroke-width="${stroke}"/><rect x="${item.x}" y="${Math.max(0,item.y-font-5)}" width="${font*2.1}" height="${font+5}" rx="4" fill="#059669"/><text x="${item.x+5}" y="${Math.max(font-1,item.y-4)}" fill="#fff" font-size="${font*.76}" font-family="JetBrains Mono,monospace" font-weight="700">${item.id}</text></g>`;
    });
    texts.filter((item) => !item.id.startsWith("OCR")).forEach((item) => {
      const selected = state.selectedElementId === item.id ? " selected" : "";
      const color = item.contrast?.ratio != null && item.contrast.ratio < 4.5 ? "#D97706" : "#DB2777";
      markup += `<g data-el-id="${item.id}"><rect class="box-rect${selected}" x="${item.x}" y="${item.y}" width="${item.width}" height="${item.height}" rx="${stroke*1.5}" fill="${color}" fill-opacity=".09" stroke="${color}" stroke-width="${stroke}"/><rect x="${item.x}" y="${Math.max(0,item.y-font-5)}" width="${font*2.1}" height="${font+5}" rx="4" fill="${color}"/><text x="${item.x+5}" y="${Math.max(font-1,item.y-4)}" fill="#fff" font-size="${font*.76}" font-family="JetBrains Mono,monospace" font-weight="700">${item.id}</text></g>`;
    });
    const selectedItem = [...texts, ...visuals].find((item) => item.id === state.selectedElementId);
    if (selectedItem) {
      const x = selectedItem.x, y = selectedItem.y, w = selectedItem.width, h = selectedItem.height;
      const pad = Math.max(8, stroke * 3), labelW = Math.min(Math.max(190, font * 13), Math.max(120, a.width - 4)), labelH = font * 1.8;
      const labelX = Math.max(2, Math.min(a.width - labelW - 2, x));
      const labelY = Math.max(2, y - labelH - pad * 1.5);
      const sparkle = (sx, sy, size) => `<path class="focus-sparkle" d="M ${sx} ${sy-size} Q ${sx+size*.18} ${sy-size*.18} ${sx+size} ${sy} Q ${sx+size*.18} ${sy+size*.18} ${sx} ${sy+size} Q ${sx-size*.18} ${sy+size*.18} ${sx-size} ${sy} Q ${sx-size*.18} ${sy-size*.18} ${sx} ${sy-size} Z"/>`;
      markup += `<g class="focus-marker" pointer-events="none"><rect class="focus-halo" x="${x-pad}" y="${y-pad}" width="${w+pad*2}" height="${h+pad*2}" rx="${stroke*4}"/><rect class="focus-ring" x="${x-pad/2}" y="${y-pad/2}" width="${w+pad}" height="${h+pad}" rx="${stroke*3}"/><rect class="focus-label-bg" x="${labelX}" y="${labelY}" width="${labelW}" height="${labelH}" rx="${labelH/2}"/><text class="focus-label-text" x="${labelX+labelH*.42}" y="${labelY+labelH*.69}" style="font-size:${font*.92}px">✦ AREA YANG DITINJAU</text>${sparkle(x-pad, y-pad, Math.max(8,stroke*4))}${sparkle(x+w+pad, y-pad, Math.max(7,stroke*3.5))}${sparkle(x+w+pad, y+h+pad, Math.max(7,stroke*3.5))}</g>`;
    }
    svg.innerHTML = markup;
    svg.querySelectorAll("g[data-el-id]").forEach((group) => group.addEventListener("click", (event) => { event.stopPropagation(); inspectElement(group.dataset.elId); }));
  }

  function setStageImage(base64, lensId = "original") {
    state.activeLens = lensId;
    $("stageImage").src = imageUrl(base64);
    $("stageImage").hidden = false;
    $("standardStage").classList.remove("hidden");
    $("compareStage").classList.add("hidden");
    $("activeLensBadge").textContent = lensLabel(lensId);
    $("lensCaption").textContent = lensCaption(lensId);
    $("boxesToggleWrap").classList.toggle("hidden", lensId !== "original");
    document.querySelectorAll(".lens-pill").forEach((button) => button.classList.toggle("active", button.dataset.lens === lensId));
    renderBoxOverlay();
    setZoom(1);
  }

  const LENSES = [
    {id:"original", label:"Kanvas asli", chapter:"Audit"},
    {id:"pointing", label:"Titik masalah", chapter:"Audit"},
    {id:"heatmap", label:"Heatmap", chapter:"Audit"},
  ];

  const SMART_TOOLS = [
    {id:"upscale", chapter:"02", title:"HD Upscale 2×", short:"HD 2×", icon:"↗", operation:"upscale_hd", params:{scale:2,sharpen:0.18}, desc:"Naikkan resolusi untuk kebutuhan digital atau cetak. Menggunakan Lanczos4; tidak menciptakan detail baru.", action:"Tingkatkan resolusi"},
    {id:"enhance", chapter:"03", title:"Auto Enhance", short:"Enhance", icon:"✦", operation:"auto_enhance", params:{strength:0.72,sharpen:0.18}, desc:"Seimbangkan kontras lokal dan pertegas detail tanpa mengubah komposisi desain.", action:"Perjelas desain"},
    {id:"frequency", chapter:"04", title:"Kurangi Noise & Grain", short:"Anti-noise", icon:"⌁", operation:"frequency_cleanup", params:{radius:48,strength:0.38}, desc:"Kurangi grain dan noise frekuensi tinggi. Detail yang sangat halus mungkin ikut melembut.", action:"Bersihkan gangguan"},
    {id:"color", chapter:"06", title:"Color Balance Assist", short:"Warna", icon:"◉", operation:"auto_color_balance", params:{strength:0.45,vibrance:1.05}, desc:"Bantu menetralkan cast warna dan menjaga vibrance. Cocokkan hasilnya dengan identitas warna desain.", action:"Seimbangkan warna"},
    {id:"cleanup", chapter:"09", title:"Rapikan Scan & Logo", short:"Rapikan", icon:"✧", operation:"artwork_cleanup", params:{kernel:3,strength:0.42}, desc:"Kurangi bintik kecil dan rapikan celah tipis pada scan, logo, atau ilustrasi garis.", action:"Rapikan artwork"},
    {id:"background", chapter:"10", title:"Hapus Latar Polos", short:"Hapus latar", icon:"◫", operation:"background_remove", params:{margin:0.055,iterations:4}, desc:"Coba pisahkan objek utama dari latar sederhana dan hasilkan PNG transparan. Wajib periksa tepi objek.", action:"Buat cutout"},
    {id:"layout", chapter:"11", title:"Layout & Visual Center", short:"Layout", icon:"▦", operation:"layout_guide", params:{}, desc:"Tampilkan rule of thirds, kandidat region, dan perkiraan pusat perhatian untuk membantu penataan.", action:"Tampilkan panduan"},
  ];

  function getSmartTool(id) { return SMART_TOOLS.find((tool) => tool.id === id); }
  function getToolForChapter(chapter) { return SMART_TOOLS.find((tool) => tool.chapter === String(chapter)); }
  function lensLabel(id) { return LENSES.find((item) => item.id === id)?.label || id; }
  function lensCaption(id) {
    const notes = {
      original:"Klik kotak T# atau V# pada desain untuk membuka detail elemen dan memperbesar area terkait.",
      pointing:"Peta titik masalah menampilkan kandidat teks dan elemen visual yang terdeteksi oleh analisis.",
      heatmap:"Heatmap memperlihatkan konsentrasi kontras, saturasi, dan aktivitas tepi sebagai estimasi bobot visual.",
    };
    return notes[id] || "Visualisasi Computer Vision dari halaman yang sedang diaudit.";
  }
  function populateLensDock() {
    const auditButtons = LENSES.map((lens) => `<button class="lens-pill${state.activeLens === lens.id ? " active" : ""}" data-lens="${lens.id}"><span class="lp-ch">${lens.chapter}</span><span class="lp-lbl">${lens.label}</span></button>`).join("");
    const showToolActive = state.activeLens === "compare" || String(state.activeLens).startsWith("cv:");
    const toolButtons = SMART_TOOLS.map((tool) => `<button class="lens-pill smart-lens-pill${showToolActive && state.lastCvToolId === tool.id ? " active" : ""}" data-smart-tool="${tool.id}" title="${escapeHtml(tool.desc)}"><span class="lp-ch">CV ${tool.chapter}</span><span class="lp-lbl">${tool.short}</span></button>`).join("");
    $("lensDock").innerHTML = auditButtons + toolButtons;
    $("lensDock").querySelectorAll("[data-lens]").forEach((button) => button.addEventListener("click", () => selectLens(button.dataset.lens)));
    $("lensDock").querySelectorAll("[data-smart-tool]").forEach((button) => button.addEventListener("click", () => runSmartTool(button.dataset.smartTool)));
  }

  function getRelevantSmartSuggestions() {
    const findings = state.analysis?.findings || [];
    const rules = [
      {pattern:/resolusi rendah|effective ppi|\bppi\b|jumlah piksel|gambar terlalu kecil|ketajaman gambar|pixel density/i, tool:"upscale", action:"Tingkatkan resolusi"},
      {pattern:/kontras rendah|kontras lokal|keterbacaan|luminans|terlalu redup|terlalu gelap|terlalu terang/i, tool:"enhance", action:"Coba perjelas gambar"},
      {pattern:/warna|color|palet|harmony|saturasi|gamut|color cast/i, tool:"color", action:"Coba koreksi warna"},
      {pattern:/noise|grain|moir|gangguan frekuensi|bintik acak/i, tool:"frequency", action:"Kurangi noise"},
      {pattern:/bintik|scan|logo|tepi bergerigi|lubang kecil|artefak/i, tool:"cleanup", action:"Rapikan artwork"},
      {pattern:/latar|background|objek utama|cut.?out|hapus latar/i, tool:"background", action:"Coba hapus latar"},
      {pattern:/rasio|media tujuan|margin|alignment|jarak|komposisi|keseimbangan|whitespace|area aman|safe area/i, tool:"layout", action:"Lihat panduan layout"},
    ];
    const suggestions = [];
    findings.forEach((finding, index) => {
      const haystack = `${finding.category || ""} ${finding.title || ""} ${finding.detail || ""} ${finding.action || ""}`;
      const rule = rules.find((entry) => entry.pattern.test(haystack));
      if (!rule || suggestions.some((item) => item.tool.id === rule.tool)) return;
      const tool = getSmartTool(rule.tool);
      if (tool) suggestions.push({tool, reason:finding.title || finding.detail || "Sesuai hasil pemeriksaan desain.", action:rule.action, findingIndex:index});
    });
    return suggestions.slice(0, 4);
  }

  function renderToolCards(host, tools, contextual = false) {
    if (!host) return;
    host.innerHTML = tools.map(({tool, reason, action}) => `
      <article class="smart-tool-card${contextual ? " contextual-tool-card" : ""}">
        <div class="st-icon" aria-hidden="true">${tool.icon}</div>
        <div class="st-copy">
          <div class="st-meta"><span class="st-chapter">CV ${tool.chapter}</span><span class="muted-tag">${contextual ? "SESUAI TEMUAN" : "ALAT VISUAL"}</span></div>
          <h5>${escapeHtml(tool.title)}</h5>
          ${contextual && reason ? `<p class="tool-reason"><b>Ditemukan:</b> ${escapeHtml(reason)}</p>` : ""}
          <p>${escapeHtml(tool.desc)}</p>
        </div>
        <button class="st-action" data-smart-tool="${tool.id}">${escapeHtml(action || tool.action)} ↗</button>
      </article>`).join("");
    host.querySelectorAll("[data-smart-tool]").forEach((button) => button.addEventListener("click", () => runSmartTool(button.dataset.smartTool)));
  }

  function renderSmartTools() {
    const host = $("smartToolsGrid");
    if (!host) return;
    const suggestions = getRelevantSmartSuggestions();
    if (suggestions.length) {
      renderToolCards(host, suggestions, true);
    } else {
      host.innerHTML = `<div class="context-empty"><span class="context-empty-icon">✦</span><div><b>Tidak ada alat otomatis yang perlu dipaksakan</b><p>Temuan desain ini lebih tepat ditangani melalui penyesuaian manual di editor. TitikRupa tidak akan menyarankan filter yang tidak berkaitan.</p></div></div>`;
    }
  }

  function renderSmartAdvice() {
    const host = $("smartAdviceList");
    if (!host || !state.analysis) return;
    const suggestions = getRelevantSmartSuggestions();
    if (!suggestions.length) {
      host.innerHTML = `<div class="smart-advice-empty"><span>✓</span><div><b>Tidak ada tindakan otomatis yang relevan</b><p>Temuan saat ini lebih tepat diperbaiki langsung pada elemen desain. Tidak semua masalah visual perlu diberi filter pemrosesan gambar.</p></div></div>`;
      return;
    }
    host.innerHTML = suggestions.map(({tool,reason,action}) => `
      <article class="smart-advice-card">
        <div class="sa-top"><span class="sa-icon">${tool.icon}</span><span class="st-chapter">CV ${tool.chapter}</span></div>
        <h5>${escapeHtml(tool.title)}</h5>
        <p><b>Relevan karena:</b> ${escapeHtml(reason)}<br>${escapeHtml(tool.desc)}</p>
        <button data-smart-tool="${tool.id}">${escapeHtml(action || "Coba alat ini")} ↗</button>
      </article>`).join("");
    host.querySelectorAll("[data-smart-tool]").forEach((button) => button.addEventListener("click", () => runSmartTool(button.dataset.smartTool)));
  }

  function runSmartTool(id) {
    const tool = getSmartTool(id);
    if (!tool || !state.analysis) return;
    const group = (state.meta?.chapters || []).find((item) => item.chapter === tool.chapter);
    if (group) {
      $("cvChapterSelect").value = tool.chapter;
      renderCvOperationOptions();
      $("cvOperationSelect").value = tool.operation;
      renderCvOperationDescription();
    }
    switchTab("cv7");
    const advanced = document.querySelector(".advanced-cv-details");
    if (advanced) advanced.open = true;
    runCvOperation(tool.operation, {...tool.params}, true, tool.id);
  }

  async function selectLens(lensId) {
    const a = state.analysis;
    if (!a) return;
    if (lensId === "original") return setStageImage(a.images.original, "original");
    if (lensId === "pointing") return setStageImage(a.images.pointing, "pointing");
    if (lensId === "heatmap") return setStageImage(a.images.heatmap, "heatmap");
    if (lensId === "grid") {
      setStageImage(a.images.original, "grid");
      drawGridOverlay();
      $("activeLensBadge").textContent = "Grid komposisi";
      return;
    }
    const mappings = {
      squint:["04","gaussian_filter",{kernel:11,sigma:2.0}],
      fft:["04","fft_spectrum",{}],
      otsu:["10","threshold",{method:"otsu"}],
      hough:["10","edge_hough",{}],
      morphology:["09","morph_gradient",{kernel:5}],
      color:["06","color_model",{model:"HSV",channel:"all"}],
      enhance:["03","combined_enhancement",{}],
    };
    const mapped = mappings[lensId];
    if (!mapped) return;
    $("cvChapterSelect").value = mapped[0];
    renderCvOperationOptions();
    $("cvOperationSelect").value = mapped[1];
    renderCvOperationDescription();
    await runCvOperation(mapped[1], mapped[2], true);
  }

  function drawGridOverlay() {
    const a = state.analysis, svg = $("boxOverlaySvg");
    if (!a) return;
    svg.style.pointerEvents = "none";
    svg.setAttribute("viewBox", `0 0 ${a.width} ${a.height}`);
    const w = a.width, h = a.height;
    svg.innerHTML = `<g stroke="#10B981" stroke-width="${Math.max(2,w/900)}" stroke-dasharray="12 10" opacity=".82"><line x1="${w/3}" y1="0" x2="${w/3}" y2="${h}"/><line x1="${2*w/3}" y1="0" x2="${2*w/3}" y2="${h}"/><line x1="0" y1="${h/3}" x2="${w}" y2="${h/3}"/><line x1="0" y1="${2*h/3}" x2="${w}" y2="${2*h/3}"/></g><rect x="${w*.05}" y="${h*.05}" width="${w*.9}" height="${h*.9}" fill="none" stroke="#F472B6" stroke-width="${Math.max(2,w/700)}" stroke-dasharray="18 12" opacity=".9"/>`;
  }

  function setZoom(value) {
    state.zoom = Math.max(0.5, Math.min(3.5, value));
    $("zoomLabel").textContent = `${Math.round(state.zoom * 100)}%`;
    const wrapper = $("canvasWrapper");
    wrapper.style.transformOrigin = "center center";
    wrapper.style.transform = `scale(${state.zoom})`;
  }
  function fitCanvas() {
    state.zoom = 1;
    $("zoomLabel").textContent = "100%";
    const wrapper = $("canvasWrapper");
    wrapper.style.transformOrigin = "center center";
    wrapper.style.transform = "none";
    $("stageViewport").scrollTo({left:0,top:0,behavior:"smooth"});
  }

  function findTargetForFinding(finding) {
    const {texts, visuals, all} = allElements();
    if (!all.length) return null;
    const title = `${finding.category || ""} ${finding.title || ""} ${finding.detail || ""}`.toLowerCase();
    if (/kontras|keterbacaan|teks|typograph|tipografi/.test(title)) {
      const candidates = texts.filter((item) => item.contrast?.ratio != null);
      if (candidates.length) return candidates.sort((a,b) => a.contrast.ratio - b.contrast.ratio)[0];
      if (texts.length) return texts.sort((a,b) => (a.display_height || a.h) - (b.display_height || b.h))[0];
    }
    if (/margin|safe area|tepi|pinggir/.test(title)) {
      return all.slice().sort((a,b) => edgeDistance(a) - edgeDistance(b))[0];
    }
    if (/warna|color|palet/.test(title) && visuals.length) return visuals.slice().sort((a,b) => b.area_percent - a.area_percent)[0];
    if (/alignment|jarak|spacing|komposisi|keseimbangan/.test(title) && all.length) {
      return all.slice().sort((a,b) => Math.abs((a.x+a.width/2)/state.analysis.width-.5) - Math.abs((b.x+b.width/2)/state.analysis.width-.5))[0];
    }
    return all[0];
  }
  function edgeDistance(item) {
    const a = state.analysis;
    return Math.min(item.x, item.y, a.width - (item.x + item.width), a.height - (item.y + item.height));
  }

  function renderFindings() {
    const findings = (state.analysis?.findings || []).map((finding,index) => ({...finding, _index:index, _target:findTargetForFinding(finding)}));
    const filtered = findings.filter((finding) => state.findingFilter === "warn" ? !/sesuai|info/i.test(finding.level || "") : state.findingFilter === "info" ? /info|sesuai/i.test(finding.level || "") : true);
    if (!filtered.length) { $("findingsList").innerHTML = `<div class="card"><p class="card-note">Tidak ada temuan pada filter ini.</p></div>`; return; }
    $("findingsList").innerHTML = filtered.map((finding) => {
      const warning = !/sesuai|info/i.test(finding.level || "");
      const target = finding._target;
      const reviewed = state.reviewedFindings.has(String(finding._index));
      return `<article class="finding-card${reviewed ? " done" : ""}${state.focusedFindingIndex === finding._index ? " is-focus" : ""}" data-finding-card="${finding._index}"><div class="finding-top"><span class="pill ${warning ? "pill-amber" : "pill-emerald"}">${escapeHtml(finding.level || "Info")}</span><span class="muted-tag">${escapeHtml(finding.category || "Audit")}</span></div><h5>${escapeHtml(finding.title)}</h5><p>${escapeHtml(finding.detail || "")}</p><div class="finding-action"><b>Rekomendasi:</b> ${escapeHtml(finding.action || "Tinjau kembali bagian ini sesuai tujuan desain.")}</div><div class="finding-foot"><label class="check-lbl"><input type="checkbox" data-reviewed="${finding._index}" ${reviewed ? "checked" : ""}><span>Sudah ditinjau</span></label><button class="mini-btn accent" data-jump-finding="${finding._index}">${target ? `Lihat ${target.id} ↗` : "Lihat visual ↗"}</button></div></article>`;
    }).join("");
    $("findingsList").querySelectorAll("[data-reviewed]").forEach((checkbox) => checkbox.addEventListener("change", () => {
      const key = String(checkbox.dataset.reviewed);
      if (checkbox.checked) state.reviewedFindings.add(key); else state.reviewedFindings.delete(key);
      renderFindings();
    }));
    $("findingsList").querySelectorAll("[data-jump-finding]").forEach((button) => button.addEventListener("click", () => focusFinding(Number(button.dataset.jumpFinding))));
  }

  function focusFinding(index) {
    const finding = state.analysis.findings[index];
    if (!finding) return;
    const target = findTargetForFinding(finding);
    state.focusedFindingIndex = index;
    document.querySelectorAll(".finding-card").forEach((card) => card.classList.toggle("is-focus", Number(card.dataset.findingCard) === index));
    const focusedCard = document.querySelector(`[data-finding-card="${index}"]`);
    if (focusedCard) focusedCard.scrollIntoView({behavior:"smooth", block:"nearest"});
    if (target) {
      state.showBoxes = true;
      $("toggleBoxes").checked = true;
      setStageImage(state.analysis.images.original, "original");
      state.selectedElementId = target.id;
      renderBoxOverlay();
      requestAnimationFrame(() => autoZoomTo(target));
      showToast(`Menyorot ${target.id} · ${finding.title}`);
    } else {
      selectLens(/warna|color/i.test(`${finding.category} ${finding.title}`) ? "heatmap" : "pointing");
      showToast("Temuan bersifat global; kanvas menampilkan visualisasi pendukung.");
    }
  }

  function autoZoomTo(item) {
    const viewport = $("stageViewport"), wrapper = $("canvasWrapper"), image = $("stageImage");
    if (!image.complete || !image.naturalWidth || !image.clientWidth) {
      image.addEventListener("load", () => requestAnimationFrame(() => autoZoomTo(item)), {once:true});
      return;
    }
    // Measure the untransformed image and its wrapper before computing the pan.
    wrapper.style.transform = "none";
    wrapper.style.transformOrigin = "top left";
    viewport.scrollLeft = 0;
    viewport.scrollTop = 0;
    const wrapperRect = wrapper.getBoundingClientRect();
    const imageRect = image.getBoundingClientRect();
    const viewRect = viewport.getBoundingClientRect();
    const sx = image.clientWidth / Math.max(1, state.analysis.width);
    const sy = image.clientHeight / Math.max(1, state.analysis.height);
    const localX = (imageRect.left - wrapperRect.left) + (item.x + item.width / 2) * sx;
    const localY = (imageRect.top - wrapperRect.top) + (item.y + item.height / 2) * sy;
    const wrapperLeft = wrapperRect.left - viewRect.left;
    const wrapperTop = wrapperRect.top - viewRect.top;
    const zoom = Math.min(2.5, Math.max(1.65, Math.min(
      viewport.clientWidth / Math.max(160, item.width * sx * 3.2),
      viewport.clientHeight / Math.max(140, item.height * sy * 3.2)
    )));
    const dx = (viewRect.left + viewport.clientWidth / 2) - (wrapperRect.left + localX * zoom);
    const dy = (viewRect.top + viewport.clientHeight / 2) - (wrapperRect.top + localY * zoom);
    wrapper.style.transformOrigin = "top left";
    wrapper.style.transform = `translate(${dx}px, ${dy}px) scale(${zoom})`;
    wrapper.classList.remove("focus-arrival");
    void wrapper.offsetWidth;
    wrapper.classList.add("focus-arrival");
    state.zoom = zoom;
    $("zoomLabel").textContent = `${Math.round(zoom * 100)}%`;
  }

  async function inspectElement(id) {
    const {texts, visuals} = allElements();
    const item = texts.find((entry) => entry.id === id) || visuals.find((entry) => entry.id === id);
    if (!item) return;
    state.selectedElementId = id;
    setStageImage(state.analysis.images.original, "original");
    renderBoxOverlay();
    requestAnimationFrame(() => autoZoomTo(item));
    switchTab("elements");
    renderElementsList();
    const card = $("selectedElementCard");
    const isText = item.elementType === "text";
    const crop = apiUrl(`/api/session/${state.sessionId}/crop?page=${state.pageIndex}&x=${item.x}&y=${item.y}&w=${item.width}&h=${item.height}`);
    const reviewNote = Array.isArray(item.review_guidance) ? (item.review_guidance[0]?.body || item.review_guidance[0]?.title) : (item.review_guidance || item.priority?.[0]?.action);
    const details = isText
      ? `<div class="cv-metrics-grid"><div class="cv-m"><span>Kontras estimasi</span><strong>${item.contrast?.ratio ? `${fmt(item.contrast.ratio,2)}:1` : "—"}</strong></div><div class="cv-m"><span>OCR confidence</span><strong>${Math.round((item.confidence || 0)*100)}%</strong></div><div class="cv-m"><span>Tinggi teks</span><strong>${item.display_height || item.h} px</strong></div></div><p class="card-note">${escapeHtml(reviewNote || "Periksa keterbacaan pada ukuran tampilan akhir.")}</p>`
      : `<div class="cv-metrics-grid"><div class="cv-m"><span>Kategori</span><strong>${escapeHtml(item.kind || "Visual")}</strong></div><div class="cv-m"><span>Luas</span><strong>${fmt(item.area_percent)}%</strong></div><div class="cv-m"><span>Dimensi</span><strong>${item.width} × ${item.height}px</strong></div></div>`;
    card.classList.remove("hidden");
    card.innerHTML = `<div class="finding-top"><span class="el-id-badge ${isText ? "text" : "visual"}">${id}</span><span class="muted-tag">x:${item.x}, y:${item.y}</span></div><h5>${escapeHtml(isText ? item.text : (item.kind || "Elemen visual"))}</h5><div class="sel-crop-wrap"><img src="${crop}" alt="Potongan ${id}" onerror="this.style.display='none'"></div>${details}`;
  }

  function renderCvChapters() {
    const groups = state.meta?.chapters || [];
    const snapshots = state.analysis?.cv_snapshot || [];
    $("cv7List").innerHTML = groups.map((group) => {
      const tool = getToolForChapter(group.chapter);
      const snapshot = snapshots.find((item) => item.chapter === group.chapter);
      const metricEntries = Object.entries(snapshot?.metrics || {}).slice(0, 2);
      const metricHtml = metricEntries.map(([key, value]) => `<div class="cv-m"><span>${escapeHtml(key)}</span><strong>${escapeHtml(typeof value === "number" ? fmt(value, 2) : String(value))}</strong></div>`).join("");
      const imageHtml = snapshot?.preview ? `<img class="cv-snapshot-image" src="${imageUrl(snapshot.preview)}" alt="Preview fitur CV ${group.chapter}" loading="lazy">` : `<div class="cv-snapshot-fallback">Preview belum tersedia</div>`;
      return `<button class="cv-chapter-card" data-cv-chapter="${group.chapter}" data-smart-tool="${tool?.id || ""}"><div class="cv-ch-head"><span class="ch-num">CV ${group.chapter}</span><strong>${escapeHtml(tool?.title || group.group)}</strong><span class="cv-operation-count">${group.items.length} teknik</span></div>${imageHtml}<p>${escapeHtml(tool?.desc || snapshot?.note || group.group)}</p><div class="cv-metrics-grid">${metricHtml}</div><span class="cv-ch-note">${escapeHtml(tool?.action || "Buka alat ini")} ↗</span></button>`;
    }).join("");
    $("cv7List").querySelectorAll("[data-cv-chapter]").forEach((button) => button.addEventListener("click", () => {
      if (button.dataset.smartTool) return runSmartTool(button.dataset.smartTool);
      $("cvChapterSelect").value = button.dataset.cvChapter;
      renderCvOperationOptions();
      $("cvOperationSelect").focus();
    }));
  }

  const chapterConcepts = {
    "02":["Dasar citra digital","Citra digital direpresentasikan sebagai matriks piksel. Sampling menentukan resolusi spasial, kuantisasi menentukan jumlah level intensitas, sedangkan konektivitas, interpolasi, dan metrik jarak menjelaskan hubungan antarpiksel."],
    "03":["Transformasi intensitas & filter spasial","Histogram, gamma, contrast stretching, dan transformasi intensitas mengubah rentang kecerahan. Filter spasial menggunakan kernel untuk smoothing, pengurangan noise, sharpening, dan deteksi gradien."],
    "04":["Domain frekuensi","DFT 2D mengubah citra menjadi spektrum frekuensi. Low-pass menghaluskan detail, high-pass menonjolkan detail, sedangkan band/notch filter membantu mempelajari gangguan periodik dan struktur frekuensi."],
    "06":["Pemrosesan warna","Model RGB, CMY(K), HSV/HSI, dan YCbCr memisahkan informasi warna dengan cara berbeda. Teknik color slicing, segmentasi, pseudocolor, dan koreksi tonal membantu meninjau penggunaan warna."],
    "09":["Morfologi citra","Operasi erosion, dilation, opening, closing, boundary extraction, hole filling, skeleton, dan convex hull memproses bentuk berdasarkan structuring element."],
    "10":["Segmentasi citra","Segmentasi memisahkan citra menjadi objek atau region. Thresholding, edge detection, Hough, region growing, split-merge, dan watershed merupakan pendekatan yang dapat dibandingkan."],
    "11":["Representasi & deskripsi","Bentuk dan tekstur dapat diringkas melalui contour, chain code, polygon, Fourier descriptors, Hu moments, PCA, Euler number, dan GLCM."],
  };

  function populateCvChapters() {
    const groups = state.meta?.chapters || [];
    $("cvChapterSelect").innerHTML = groups.map((group) => `<option value="${group.chapter}">CV ${group.chapter} · ${escapeHtml(group.group)}</option>`).join("");
    if (groups.length) renderCvOperationOptions();
  }

  function renderCvOperationOptions() {
    const chapter = $("cvChapterSelect").value;
    const group = (state.meta?.chapters || []).find((item) => item.chapter === chapter);
    $("cvOperationSelect").innerHTML = (group?.items || []).map((item) => `<option value="${escapeHtml(item.id)}">${escapeHtml(item.name)}</option>`).join("");
    const concept = chapterConcepts[chapter] || [group?.group || "Computer Vision", "Pilih teknik untuk menjalankan eksperimen pada halaman desain yang sedang diaudit."];
    $("cvConceptTitle").textContent = concept[0];
    $("cvConceptText").textContent = concept[1];
    renderCvOperationDescription();
  }

  function renderCvOperationDescription() {
    const chapter = $("cvChapterSelect").value, operation = $("cvOperationSelect").value;
    const group = (state.meta?.chapters || []).find((item) => item.chapter === chapter);
    const item = group?.items.find((entry) => entry.id === operation);
    $("cvOperationDesc").textContent = item?.desc || "Pilih teknik untuk melihat penjelasan singkat.";
    $("cvOutputTitle").textContent = item?.name || "Hasil pemrosesan tampil di sini";
    $("cvOutputSub").textContent = item ? `${group.group} · CV ${chapter}` : "Pilih teknik lalu jalankan untuk melihat perubahan piksel.";
    $("cvSecondFrameWrap").classList.toggle("hidden", !["motion_difference", "logical_ops"].includes(operation));
    renderCvParams(operation);
  }

  const paramConfigs = {
  upscale_hd:[['scale','Faktor pembesaran','select',[1.5,2,3,4],null,null,2],['sharpen','Ketajaman ringan','range',0,0.65,0.05,0.18]],
  auto_enhance:[['strength','Kekuatan perbaikan','range',0,1,0.05,0.72],['sharpen','Penajaman detail','range',0,0.55,0.05,0.18],['clip_limit','Kontras lokal','range',1,3,0.1,1.7]],
  frequency_cleanup:[['radius','Radius frekuensi','range',8,220,2,48],['strength','Kekuatan pengurangan','range',0,1,0.05,0.38]],
  auto_color_balance:[['strength','Kekuatan balance','range',0,1,0.05,0.45],['vibrance','Vibrance','range',0.8,1.35,0.05,1.05]],
  artwork_cleanup:[['kernel','Ukuran morfologi','select',[3,5,7,9],null,null,3],['strength','Kekuatan pembersihan','range',0,1,0.05,0.42]],
  background_remove:[['margin','Margin objek','range',0.01,0.2,0.005,0.055],['iterations','Iterasi GrabCut','select',[2,3,4,5,6,7,8],null,null,4]],
  layout_guide:[],
  quantize:[['levels','Jumlah level','range',2,256,2,8]],
  sampling:[['scale','Sampling scale','range',0.1,1,0.05,0.5],['interpolation','Interpolation','select',['nearest','bilinear','bicubic'],null,null,'nearest'],['anti_alias','Anti-alias prefilter','check',null,null,null,true]],
  interpolation:[['scale','Scale factor','range',0.5,3,0.1,1.5],['interpolation','Interpolation','select',['nearest','bilinear','bicubic'],null,null,'bicubic']],
  pixel_neighborhood:[['x','Pixel X','number',0,99999,1,0],['y','Pixel Y','number',0,99999,1,0]],
  pixel_arithmetic:[['math','Operation','select',['add','subtract','multiply','divide'],null,null,'add'],['amount','Scalar','range',0.1,100,0.5,25]],
  logical_ops:[['logic','Logical operation','select',['and','or','xor','not'],null,null,'and'],['threshold','Binarization threshold','range',0,255,1,127]],
  geometric_transform:[['angle','Rotation angle (°)','range',-180,180,1,15],['translate_x','Translate X','range',-300,300,5,0],['translate_y','Translate Y','range',-300,300,5,0]],
  gamma:[['gamma','Gamma','range',0.1,4,0.05,0.65]],
  contrast_stretch:[['low_percentile','Low percentile','range',0,20,1,2],['high_percentile','High percentile','range',80,100,1,98]],
  threshold:[['method','Method','select',['global','iterative','otsu','adaptive'],null,null,'otsu'],['threshold','Threshold','range',0,255,1,127],['block_size','Adaptive block size','number',3,99,2,31]],
  histogram_matching:[['target','Target distribution','select',['uniform','gaussian'],null,null,'uniform']],
  local_enhancement:[['kernel','Local window size','select',[15,21,31,41,51],null,null,31],['k0','k0','range',0.1,1,0.05,0.4],['k1','k1','range',0.01,0.5,0.01,0.02],['k2','k2','range',0.1,1,0.05,0.4],['gain','Enhancement gain','range',0.5,5,0.1,2]],
  combined_enhancement:[['gradient_weight','Gradient blend weight','range',0,1,0.05,0.25]],
  clahe:[['clip_limit','Clip limit','range',0.5,8,0.1,2],['tile_size','Tile size','range',4,24,1,8]],
  bit_plane:[['bit','Bit plane','select',[0,1,2,3,4,5,6,7],null,null,7]],
  mean_filter:[['kernel','Kernel size','select',[3,5,7,9,11],null,null,5]],
  min_filter:[['kernel','Kernel size','select',[3,5,7,9,11],null,null,5]],
  max_filter:[['kernel','Kernel size','select',[3,5,7,9,11],null,null,5]],
  median_filter:[['kernel','Kernel size','select',[3,5,7,9,11],null,null,5]],
  gaussian_filter:[['kernel','Kernel size','select',[3,5,7,9,11],null,null,5],['sigma','Sigma','range',0.1,5,0.1,1.2]],
  laplacian:[['gain','Response gain','range',0.2,4,0.1,1]],
  unsharp:[['sigma','Blur sigma','range',0.1,5,0.1,1.2],['amount','Amount','range',0.1,3,0.1,1]],
  highboost:[['sigma','Blur sigma','range',0.1,5,0.1,1.2],['amount','Boost amount','range',1,5,0.1,2.5]],
  freq_lpf:[['filter_type','Filter type','select',['ideal','butterworth','gaussian'],null,null,'gaussian'],['radius','Cut-off radius','range',2,160,1,35],['order','Butterworth order','range',1,6,1,2]],
  freq_hpf:[['filter_type','Filter type','select',['ideal','butterworth','gaussian'],null,null,'gaussian'],['radius','Cut-off radius','range',2,160,1,35],['order','Butterworth order','range',1,6,1,2]],
  freq_band_reject:[['inner_radius','Inner radius','range',2,100,1,20],['outer_radius','Outer radius','range',10,200,1,55]],
  freq_band_pass:[['inner_radius','Inner radius','range',2,100,1,20],['outer_radius','Outer radius','range',10,200,1,55]],
  freq_laplacian:[['gain','Laplacian response gain','range',0.1,5,0.1,1]],
  freq_unsharp:[['radius','Low-pass radius','range',2,160,1,35],['amount','High-pass amount','range',0.1,3,0.1,1]],
  freq_highboost:[['radius','Low-pass radius','range',2,160,1,35],['amount','Boost amount','range',1,5,0.1,2]],
  freq_notch:[['notch_x','Notch X offset','range',-180,180,1,55],['notch_y','Notch Y offset','range',-180,180,1,0],['notch_radius','Notch radius','range',1,40,1,8]],
  homomorphic:[['gamma_l','Low gamma','range',0.05,1,0.05,0.6],['gamma_h','High gamma','range',1,3,0.05,1.8],['radius','Cut-off radius','range',2,120,1,35],['slope','Slope','range',0.1,5,0.1,1]],
  color_model:[['model','Color model','select',['RGB','CMY','CMYK','HSI','HSV','YCBCR'],null,null,'HSV'],['channel','Channel','select',['all','red','green','blue','hue','saturation','value','intensity','cyan','magenta','yellow','key','y','cr','cb'],null,null,'all']],
  pseudocolor:[['colormap','Colormap','select',['turbo','jet','viridis','inferno','plasma','hot'],null,null,'turbo']],
  gray_to_color:[['phase','Color phase','range',0,6.28,0.1,0]],
  intensity_slicing:[['low','Intensity low','range',0,255,1,80],['high','Intensity high','range',0,255,1,180]],
  color_adjust:[['hue_shift','Hue shift (°)','range',-180,180,1,0],['saturation_gain','Saturation gain','range',0,3,0.1,1],['value_gamma','Value gamma','range',0.2,3,0.1,1],['red_gain','Red gain','range',0.5,1.5,0.05,1],['green_gain','Green gain','range',0.5,1.5,0.05,1],['blue_gain','Blue gain','range',0.5,1.5,0.05,1]],
  color_segment:[['hue_center','Hue center (0–179)','range',0,179,1,30],['hue_span','Hue tolerance','range',1,90,1,18],['saturation_min','Minimum saturation','range',0,255,1,35],['value_min','Minimum value','range',0,255,1,25]],
  color_slice:[['rgb','Sample RGB color','color',null,null,null,'#DC503C'],['tolerance','Color tolerance','range',5,220,1,65],['distance_type','Distance geometry','select',['sphere','cube'],null,null,'sphere']],
  color_smooth:[['mode','Filter','select',['median','gaussian'],null,null,'median'],['kernel','Kernel size','select',[3,5,7,9],null,null,5]],
  color_sharpen:[['amount','Sharpen amount','range',0.1,4,0.1,1.2],['sigma','Sigma','range',0.1,5,0.1,1.2]],
  jpeg_chroma:[['quality','JPEG quality','range',25,100,1,85],['subsampling','Chroma subsampling','select',[0,2],null,null,2]],
  erode:[['kernel','Structuring element size','select',[3,5,7,9,11],null,null,5],['shape','SE shape','select',['ellipse','rect','cross'],null,null,'ellipse'],['threshold_method','Binarization','select',['otsu','global'],null,null,'otsu'],['threshold','Threshold','range',0,255,1,127]],
  dilate:[['kernel','Structuring element size','select',[3,5,7,9,11],null,null,5],['shape','SE shape','select',['ellipse','rect','cross'],null,null,'ellipse']],
  opening:[['kernel','Structuring element size','select',[3,5,7,9,11],null,null,5],['shape','SE shape','select',['ellipse','rect','cross'],null,null,'ellipse']],
  closing:[['kernel','Structuring element size','select',[3,5,7,9,11],null,null,5],['shape','SE shape','select',['ellipse','rect','cross'],null,null,'ellipse']],
  morph_gradient:[['kernel','Structuring element size','select',[3,5,7,9],null,null,5],['shape','SE shape','select',['ellipse','rect','cross'],null,null,'ellipse']],
  top_hat:[['kernel','Structuring element size','select',[3,5,7,9],null,null,5]],
  black_hat:[['kernel','Structuring element size','select',[3,5,7,9],null,null,5]],
  boundary_extract:[['kernel','Structuring element size','select',[3,5,7,9],null,null,3]],
  hit_miss:[['threshold','Threshold','range',0,255,1,127]],
  hole_fill:[['threshold_method','Binarization','select',['otsu','global'],null,null,'otsu']],
  connected_components:[['threshold_method','Binarization','select',['otsu','global'],null,null,'otsu']],
  convex_hull:[['threshold_method','Binarization','select',['otsu','global'],null,null,'otsu']],
  skeleton:[['kernel','Structuring element size','select',[3,5],null,null,3]],
  thinning:[['kernel','Structuring element size','select',[3,5],null,null,3]],
  thickening:[['kernel','Structuring element size','select',[3,5,7],null,null,3]],
  pruning:[['min_length','Minimum component pixels','range',1,80,1,8]],
  gray_erode:[['kernel','Structuring element size','select',[3,5,7],null,null,5]],
  gray_dilate:[['kernel','Structuring element size','select',[3,5,7],null,null,5]],
  gray_opening:[['kernel','Structuring element size','select',[3,5,7],null,null,5]],
  gray_closing:[['kernel','Structuring element size','select',[3,5,7],null,null,5]],
  gray_morph_gradient:[['kernel','Structuring element size','select',[3,5,7],null,null,5]],
  morph_reconstruct:[['kernel','Structuring element size','select',[3,5,7],null,null,3]],
  edge_canny:[['low','Low threshold','range',0,250,1,60],['high','High threshold','range',1,255,1,150]],
  edge_log:[['threshold','Zero-crossing threshold','range',1,100,1,12]],
  edge_point:[['threshold','Point response threshold','range',1,255,1,45]],
  edge_line:[['threshold','Line response threshold','range',1,255,1,80]],
  edge_hough:[['threshold','Hough votes','range',5,150,1,45],['min_length','Minimum line length','range',5,200,1,30],['max_gap','Maximum line gap','range',0,50,1,8]],
  region_grow:[['seed_x','Seed X','number',0,99999,1,0],['seed_y','Seed Y','number',0,99999,1,0],['tolerance','Intensity tolerance','range',1,120,1,20]],
  region_split_merge:[['variance','Variance threshold','range',10,2500,10,180],['depth','Maximum split depth','range',2,7,1,5]],
  motion_difference:[['threshold','Difference threshold','range',0,255,1,25],['mode','Difference mode','select',['absolute','positive','negative'],null,null,'absolute']],
  shape_descriptors:[['threshold','Threshold','range',0,255,1,127]],
  boundary_chain:[['threshold','Threshold','range',0,255,1,127]],
  polygon_approx:[['epsilon','Approximation ratio','range',0.005,0.1,0.005,0.02]],
  shape_signature:[['threshold','Threshold','range',0,255,1,127]],
  fourier_descriptors:[['coefficients','Coefficients kept','range',4,64,1,12]],
  hu_moments:[['threshold','Threshold','range',0,255,1,127]],
  pca_shape:[['threshold','Threshold','range',0,255,1,127]],
  glcm_texture:[['levels','Gray levels','select',[4,8,16,32],null,null,16]],
  topology:[['threshold','Threshold','range',0,255,1,127]],
  convex_deficiency:[['threshold','Threshold','range',0,255,1,127]],
  medial_skeleton:[['threshold','Threshold','range',0,255,1,127]]
};

  function renderCvParams(operation) {
    const configs = paramConfigs[operation] || [];
    $("cvParameters").innerHTML = configs.map(([key,label,type,min,max,step,value]) => {
      if (type === "select") {
        const options = Array.isArray(min) ? min : [];
        return `<div class="param-field"><label for="cv-param-${key}">${escapeHtml(label)}</label><select class="field-control" data-param="${key}" id="cv-param-${key}">${options.map((option) => `<option value="${escapeHtml(option)}" ${String(option)===String(value)?"selected":""}>${escapeHtml(option===0 && key==="subsampling"?"4:4:4":option===2 && key==="subsampling"?"4:2:0":option)}</option>`).join("")}</select></div>`;
      }
      if (type === "check") return `<div class="param-field"><label for="cv-param-${key}">${escapeHtml(label)}</label><input id="cv-param-${key}" data-param="${key}" type="checkbox" ${value?"checked":""}></div>`;
      if (type === "color") return `<div class="param-field"><label for="cv-param-${key}">${escapeHtml(label)}</label><input id="cv-param-${key}" data-param="${key}" type="color" value="${value}"></div>`;
      if (type === "number") return `<div class="param-field"><label for="cv-param-${key}">${escapeHtml(label)}</label><input id="cv-param-${key}" data-param="${key}" class="field-control" type="number" min="${min}" max="${max}" step="${step}" value="${value}"></div>`;
      return `<div class="param-field"><label for="cv-param-${key}">${escapeHtml(label)}</label><input id="cv-param-${key}" data-param="${key}" type="range" min="${min}" max="${max}" step="${step}" value="${value}"><span class="param-value" id="cv-value-${key}">${value}</span></div>`;
    }).join("");
    $("cvParameters").querySelectorAll('input[type="range"]').forEach((input) => input.addEventListener("input", () => { const label = $(`cv-value-${input.dataset.param}`); if (label) label.textContent = input.value; }));
  }

  function collectCvParams() {
    const params = {};
    $("cvParameters").querySelectorAll("[data-param]").forEach((element) => {
      const key = element.dataset.param;
      if (element.type === "checkbox") params[key] = element.checked;
      else if (element.type === "color") {
        const hex = element.value.replace("#", "");
        params[key] = [parseInt(hex.slice(0,2),16), parseInt(hex.slice(2,4),16), parseInt(hex.slice(4,6),16)];
      } else if (element.tagName === "SELECT") {
        params[key] = ["model","channel","interpolation","method","target","filter_type","shape","threshold_method","mode","colormap","math","distance_type"].includes(key) ? element.value : (Number.isNaN(Number(element.value)) ? element.value : Number(element.value));
      } else params[key] = element.value === "" ? 0 : Number(element.value);
    });
    return params;
  }

  async function runCvOperation(operation, params = {}, showOnCanvas = false, toolId = null) {
    if (!state.sessionId || !state.analysis) { showToast("Unggah desain dan jalankan audit terlebih dahulu."); return; }
    if (!operation) return;
    const needsSecond = operation === "motion_difference" || (operation === "logical_ops" && params.logic !== "not");
    if (needsSecond && !state.secondFile) { showToast("Operasi ini memerlukan gambar pembanding. Pilih file pada panel eksperimen."); return; }
    $("cvRunBtn").disabled = true;
    const form = new FormData();
    form.append("page", String(state.pageIndex));
    form.append("operation", operation);
    form.append("params", JSON.stringify(params));
    if (needsSecond && state.secondFile) form.append("second_file", state.secondFile);
    setLoading(true, "Menjalankan alat bantu desain…", "Memproses halaman yang sedang diaudit dan menyiapkan preview hasil.");
    try {
      const data = await responseJson(await fetch(apiUrl(`/api/session/${state.sessionId}/cv`), {method:"POST", body:form}));
      state.lastCvOutput = data.image;
      state.lastCvOperation = operation;
      state.lastCvMetrics = data.metrics || {};
      state.lastCvToolId = toolId || (SMART_TOOLS.find((item) => item.operation === operation)?.id || null);
      $("cvOutputImage").src = imageUrl(data.image);
      $("cvOutputImage").hidden = false;
      $("cvOutputFrame").querySelector(".cv-output-empty")?.classList.add("hidden");
      $("cvOutputTitle").textContent = toolId ? (getSmartTool(toolId)?.title || operationName(operation)) : operationName(operation);
      $("cvOutputSub").textContent = `${toolId ? `CV ${getSmartTool(toolId)?.chapter} · ` : ""}${data.metrics?.output_width || data.source?.width || ""} × ${data.metrics?.output_height || data.source?.height || ""} px`;
      renderCvMetrics(data.metrics || {});
      renderCvSmartAdvice(operation, data.metrics || {});
      $("cvShowOnCanvas").disabled = false;
      $("cvCompareBtn").disabled = false;
      $("cvDownloadBtn").disabled = false;
      if (showOnCanvas) applyCvOutputToCanvas();
      populateLensDock();
      if (toolId) $("cvOutputFrame").scrollIntoView({behavior:"smooth", block:"nearest"});
      showToast(`${toolId ? getSmartTool(toolId)?.title : operationName(operation)} berhasil diproses. Periksa preview sebelum mengunduh.`);
    } catch (error) {
      showToast(error.message || "Operasi Computer Vision gagal.");
      console.error(error);
    } finally {
      setLoading(false);
      $("cvRunBtn").disabled = false;
    }
  }

  function renderCvSmartAdvice(operation, metrics) {
    const host = $("cvSmartAdvice");
    const advice = {
      upscale_hd: {title:"Resolusi sudah diperbesar", body:`Output sekarang ${metrics.output_width || "—"} × ${metrics.output_height || "—"} px. Pembesaran Lanczos membantu ukuran output, tetapi tidak dapat memulihkan detail yang tidak ada pada gambar sumber.`},
      auto_enhance: {title:"Periksa keseimbangan terang dan detail", body:`Kontras luminans berubah dari ${fmt(metrics.contrast_std_before,1)} menjadi ${fmt(metrics.contrast_std_after,1)}. Jika teks atau warna mulai tampak terlalu keras, turunkan kekuatan perbaikan.`},
      frequency_cleanup: {title:"Pengurangan frekuensi tinggi diterapkan", body:`Energi frekuensi tinggi turun sekitar ${fmt(metrics.high_frequency_energy_reduction_percent,1)}%. Periksa tepi huruf dan detail kecil agar tidak menjadi terlalu lembut.`},
      auto_color_balance: {title:"Warna diseimbangkan sebagai saran awal", body:"Bandingkan dengan identitas warna brand. Koreksi gray-world dapat menggeser warna yang memang sengaja dibuat hangat atau dingin."},
      artwork_cleanup: {title:"Pembersihan morfologi diterapkan", body:`Sekitar ${fmt(metrics.pixels_adjusted_percent,1)}% piksel luminans berubah. Cocok untuk scan atau line-art; periksa garis tipis dan sudut kecil.`},
      background_remove: {title:"Cutout otomatis siap ditinjau", body:`Perkiraan area objek ${fmt(metrics.foreground_percent,1)}%. Periksa rambut, bayangan, lubang objek, dan tepi yang menyentuh batas gambar sebelum menyimpan PNG transparan.`},
      layout_guide: {title:"Panduan komposisi ditampilkan", body:`Pusat perhatian terdeteksi sekitar X ${fmt(metrics.visual_center_x_percent,1)}% dan Y ${fmt(metrics.visual_center_y_percent,1)}%. Gunakan grid sebagai alat bantu, bukan aturan komposisi mutlak.`},
    };
    const item = advice[operation];
    if (!item) { host.classList.add("hidden"); return; }
    host.innerHTML = `<strong>${escapeHtml(item.title)}</strong>${escapeHtml(item.body)}`;
    host.classList.remove("hidden");
  }

  function applyCvOutputToCanvas() {
    if (!state.lastCvOutput) return;
    state.activeLens = `cv:${state.lastCvOperation}`;
    $("stageImage").src = imageUrl(state.lastCvOutput);
    $("stageImage").hidden = false;
    $("standardStage").classList.remove("hidden");
    $("compareStage").classList.add("hidden");
    $("boxOverlaySvg").innerHTML = "";
    $("boxOverlaySvg").style.pointerEvents = "none";
    $("activeLensBadge").textContent = getSmartTool(state.lastCvToolId)?.title || `CV · ${operationName(state.lastCvOperation)}`;
    $("lensCaption").textContent = "Preview hasil pemrosesan. Gunakan Bandingkan untuk melihat desain asli dan hasil secara geser.";
    $("boxesToggleWrap").classList.add("hidden");
    document.querySelectorAll(".lens-pill").forEach((button) => button.classList.toggle("active", button.dataset.smartTool === state.lastCvToolId));
    setZoom(1);
  }

  function updateComparePosition() {
    const value = Number($("compareRange").value || 50);
    $("compareBeforeClip").style.clipPath = `inset(0 ${100 - value}% 0 0)`;
    $("compareDivider").style.left = `${value}%`;
  }

  function showCvComparison() {
    if (!state.lastCvOutput || !state.analysis) return;
    $("compareBeforeImg").src = imageUrl(state.analysis.images.original);
    $("compareAfterImg").src = imageUrl(state.lastCvOutput);
    $("compareRange").value = 50;
    updateComparePosition();
    $("standardStage").classList.add("hidden");
    $("compareStage").classList.remove("hidden");
    $("activeLensBadge").textContent = "Bandingkan · Asli / Hasil";
    $("lensCaption").textContent = "Geser kontrol untuk membandingkan desain asli dengan hasil pemrosesan.";
    $("boxesToggleWrap").classList.add("hidden");
    document.querySelectorAll(".lens-pill").forEach((button) => button.classList.toggle("active", button.dataset.smartTool === state.lastCvToolId));
    state.activeLens = "compare";
    setZoom(1);
  }

  function downloadCvOutput() {
    if (!state.lastCvOutput) return;
    const link = document.createElement("a");
    link.href = imageUrl(state.lastCvOutput);
    link.download = `TitikRupa_${state.lastCvToolId || state.lastCvOperation || "CV"}_hasil.png`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    showToast("Hasil PNG disiapkan untuk diunduh.");
  }

  function operationName(id) {
    for (const group of (state.meta?.chapters || [])) {
      const item = group.items.find((entry) => entry.id === id);
      if (item) return item.name;
    }
    return id;
  }
  function renderCvMetrics(metrics) {
    const exclude = new Set(["operation","input_width","input_height","output_width","output_height"]);
    const entries = Object.entries(metrics).filter(([key,value]) => !exclude.has(key) && (typeof value === "number" || typeof value === "string" || typeof value === "boolean"));
    $("cvOutputMetrics").innerHTML = entries.slice(0,10).map(([key,value]) => `<div class="cv-m"><span>${escapeHtml(key.replaceAll("_"," "))}</span><strong>${escapeHtml(typeof value === "number" ? fmt(value,2) : String(value))}</strong></div>`).join("");
  }

  async function exportReport(format) {
    if (!state.sessionId) return;
    try {
      const response = await fetch(apiUrl(`/api/session/${state.sessionId}/export/${format}?page=${state.pageIndex}`));
      if (!response.ok) await responseJson(response);
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url; link.download = `TitikRupa_${format.toUpperCase()}_Halaman_${state.pageIndex+1}.${format}`;
      document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url);
      showToast(`Ekspor ${format.toUpperCase()} berhasil disiapkan.`);
    } catch (error) { showToast(error.message || "Ekspor gagal."); }
  }

  function bindFindingFilters() {
    // Filters are bound in bindEvents; this helper is reserved for future state restoration.
  }

  document.addEventListener("DOMContentLoaded", init);
})();
