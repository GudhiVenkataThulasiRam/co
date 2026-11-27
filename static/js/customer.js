(() => {
  const state = {
    category: "All",
    status: "All",
    search: "",
    projects: [],
  };

  const projectsGrid = document.getElementById("projectsGrid");
  const projectsCount = document.getElementById("projectsCount");
  const projectSearch = document.getElementById("projectSearch");
  const clearSearchBtn = document.getElementById("clearSearchBtn");
  const projectModal = document.getElementById("projectModal");
  const projectModalBody = document.getElementById("projectModalBody");
  const closeProjectModal = document.getElementById("closeProjectModal");
  const mobileMenuBtn = document.getElementById("mobileMenuBtn");
  const navLinks = document.getElementById("navLinks");

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function statusClass(status) {
    const s = (status || "").toLowerCase();
    if (s === "completed") return "status-completed";
    if (s === "ongoing" || s === "in progress" || s === "accepted") return "status-ongoing";
    if (s === "declined") return "status-declined";
    return "status-upcoming";
  }

  function getProjectImages(p) {
    const list = Array.isArray(p.images) && p.images.length ? p.images : [p.image_url];
    return list.filter(Boolean);
  }

  async function loadStats() {
    try {
      const res = await fetch("/api/stats");
      const data = await res.json();
      document.getElementById("statTotal").textContent = data.total_projects;
      document.getElementById("statCompleted").textContent = data.completed_projects;
      document.getElementById("statOngoing").textContent = data.ongoing_projects;
    } catch {
      // Ignore transient stats errors
    }
  }

  async function loadProjects() {
    const params = new URLSearchParams({
      category: state.category,
      status: state.status,
      q: state.search,
    });
    try {
      const res = await fetch(`/api/projects?${params.toString()}`);
      const data = await res.json();
      state.projects = data.projects || [];
      renderProjects();
    } catch {
      projectsCount.textContent = "";
      projectsGrid.innerHTML = `<div class="loading-state">Could not load projects right now.</div>`;
    }
  }

  function renderProjects() {
    const count = state.projects.length;
    projectsCount.textContent = `Showing ${count} ${count === 1 ? "project" : "projects"}`;

    if (!count) {
      const hasFilters = state.search || state.category !== "All" || state.status !== "All";
      projectsGrid.innerHTML = hasFilters
        ? `<div class="loading-state">No projects matched your search or filters. Try clearing the search box.</div>`
        : `<div class="loading-state">No projects added yet. Check back soon or submit your project request below.</div>`;
      return;
    }

    projectsGrid.innerHTML = state.projects
      .map((p) => {
        const imgs = getProjectImages(p);
        const thumbsHtml =
          imgs.length > 1
            ? `<div class="card-thumbs">${imgs
                .slice(0, 4)
                .map(
                  (img, idx) =>
                    `<img src="${esc(img)}" data-card-thumb="${p.id}" data-img-src="${esc(img)}" class="${idx === 0 ? "active" : ""}" alt="${esc(p.title)} photo ${idx + 1}" onerror="this.src='/static/images/project-commercial.svg'" />`
                )
                .join("")}${imgs.length > 4 ? `<span class="thumb-more">+${imgs.length - 4}</span>` : ""}</div>`
            : "";

        return `
      <article class="project-card" data-project-id="${p.id}">
        <div class="project-thumb">
          <img class="card-cover-img" src="${esc(imgs[0])}" alt="${esc(p.title)}" onerror="this.src='/static/images/project-commercial.svg'" />
          <div class="project-badges">
            <span class="cat-tag">${esc(p.category)}</span>
            <span class="status-tag ${statusClass(p.status)}">${esc(p.status)}</span>
          </div>
          ${imgs.length > 1 ? `<span class="photo-count-badge">${imgs.length} Photos</span>` : ""}
        </div>
        ${thumbsHtml}
        <div class="project-body">
          <h3>${esc(p.title)}</h3>
          <div class="project-loc">&#128205; ${esc(p.location)}</div>
          <p class="project-desc">${esc(p.description)}</p>
          <div class="project-specs">
            <div><span>Area</span><strong>${esc(p.area_sqft)}</strong></div>
            <div><span>Value</span><strong>${esc(p.budget)}</strong></div>
            <div><span>Year</span><strong>${esc(p.completion_year)}</strong></div>
          </div>
          <div class="progress-wrap">
            <div class="progress-head">
              <span>Work Completion</span>
              <span>${Number(p.progress)}%</span>
            </div>
            <div class="progress-bar">
              <div class="progress-fill" style="width:${Number(p.progress)}%"></div>
            </div>
          </div>
          <button class="btn btn-secondary btn-block view-project-btn" data-id="${p.id}">
            View Details &amp; Photos (${imgs.length})
          </button>
        </div>
      </article>
    `;
      })
      .join("");
  }

  function openProjectModal(projectId) {
    const p = state.projects.find((item) => item.id === Number(projectId));
    if (!p) return;

    const imgs = getProjectImages(p);
    let activeIdx = 0;

    const highlights = (p.highlights || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    const updatesHtml =
      p.updates && p.updates.length
        ? p.updates
            .map(
              (u) => `
        <div class="update-entry">
          <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
            <strong>${esc(u.milestone)}</strong>
            <span class="status-tag status-ongoing">${Number(u.progress_at_update)}% Done</span>
          </div>
          <p style="margin:6px 0 4px;font-size:0.9rem;">${esc(u.notes)}</p>
          <small>Logged on ${esc(u.logged_at)}</small>
        </div>
      `
            )
            .join("")
        : `<p style="color:#64748b;font-size:0.9rem;">No site logs published yet.</p>`;

    const galleryControls =
      imgs.length > 1
        ? `
      <button type="button" class="gallery-nav gallery-prev" id="galleryPrev" aria-label="Previous photo">&lsaquo;</button>
      <button type="button" class="gallery-nav gallery-next" id="galleryNext" aria-label="Next photo">&rsaquo;</button>
      <span class="gallery-counter" id="galleryCounter">1 / ${imgs.length}</span>
    `
        : "";

    const galleryThumbs =
      imgs.length > 1
        ? `<div class="modal-thumbs" id="modalThumbs">${imgs
            .map(
              (img, idx) =>
                `<img src="${esc(img)}" data-idx="${idx}" class="${idx === 0 ? "active" : ""}" alt="Thumbnail ${idx + 1}" onerror="this.src='/static/images/project-commercial.svg'" />`
            )
            .join("")}</div>`
        : "";

    projectModalBody.innerHTML = `
      <div class="modal-gallery">
        <img id="modalMainImg" class="modal-hero-img" src="${esc(imgs[0])}" alt="${esc(p.title)}" onerror="this.src='/static/images/project-commercial.svg'" />
        ${galleryControls}
      </div>
      ${galleryThumbs}
      <div style="display:flex;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
        <span class="cat-tag">${esc(p.category)}</span>
        <span class="status-tag ${statusClass(p.status)}">${esc(p.status)}</span>
      </div>
      <h2>${esc(p.title)}</h2>
      <p class="project-loc" style="margin-bottom:12px;">&#128205; ${esc(p.location)} &bull; Target/Delivered ${esc(p.completion_year)}</p>
      <p style="margin-bottom:14px;">${esc(p.description)}</p>
      ${
        highlights.length
          ? `<div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:16px;">${highlights
              .map((h) => `<span class="chip" style="cursor:default;">${esc(h)}</span>`)
              .join("")}</div>`
          : ""
      }
      <div class="project-specs" style="margin-bottom:16px;">
        <div><span>Built-up Area</span><strong>${esc(p.area_sqft)}</strong></div>
        <div><span>Project Value</span><strong>${esc(p.budget)}</strong></div>
        <div><span>Completion</span><strong>${Number(p.progress)}%</strong></div>
      </div>
      <h3>Owner Site Work Updates</h3>
      <div class="updates-timeline">${updatesHtml}</div>
      <div style="margin-top:20px;display:flex;gap:10px;flex-wrap:wrap;">
        <a href="#submit-project" class="btn btn-primary" id="modalQuoteBtn">Request a Similar Project</a>
      </div>
    `;

    function setModalImage(newIdx) {
      activeIdx = (newIdx + imgs.length) % imgs.length;
      document.getElementById("modalMainImg").src = imgs[activeIdx];
      const counter = document.getElementById("galleryCounter");
      if (counter) counter.textContent = `${activeIdx + 1} / ${imgs.length}`;
      projectModalBody.querySelectorAll("#modalThumbs img").forEach((el, idx) => {
        el.classList.toggle("active", idx === activeIdx);
      });
    }

    if (imgs.length > 1) {
      document.getElementById("galleryPrev").addEventListener("click", () => setModalImage(activeIdx - 1));
      document.getElementById("galleryNext").addEventListener("click", () => setModalImage(activeIdx + 1));
      document.getElementById("modalThumbs").addEventListener("click", (e) => {
        const thumb = e.target.closest("[data-idx]");
        if (thumb) setModalImage(Number(thumb.dataset.idx));
      });
    }

    document.getElementById("modalQuoteBtn").addEventListener("click", () => {
      projectModal.classList.add("hidden");
      document.getElementById("reqCategory").value = p.category;
      document.getElementById("reqTitle").value = `Similar to ${p.title}`;
    });

    projectModal.classList.remove("hidden");
  }

  document.getElementById("categoryFilters").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-category]");
    if (!btn) return;
    document.querySelectorAll("#categoryFilters .chip").forEach((c) => c.classList.remove("active"));
    btn.classList.add("active");
    state.category = btn.dataset.category;
    loadProjects();
  });

  document.getElementById("statusFilters").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-status]");
    if (!btn) return;
    document.querySelectorAll("#statusFilters .chip").forEach((c) => c.classList.remove("active"));
    btn.classList.add("active");
    state.status = btn.dataset.status;
    loadProjects();
  });

  let searchTimer;
  projectSearch.addEventListener("input", () => {
    const val = projectSearch.value.trim();
    clearSearchBtn.classList.toggle("hidden", !val);
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.search = val;
      loadProjects();
    }, 200);
  });

  clearSearchBtn.addEventListener("click", () => {
    projectSearch.value = "";
    clearSearchBtn.classList.add("hidden");
    state.search = "";
    loadProjects();
    projectSearch.focus();
  });

  projectsGrid.addEventListener("click", (e) => {
    const thumb = e.target.closest("[data-card-thumb]");
    if (thumb) {
      const card = thumb.closest(".project-card");
      card.querySelector(".card-cover-img").src = thumb.dataset.imgSrc;
      card.querySelectorAll(".card-thumbs img").forEach((img) => img.classList.remove("active"));
      thumb.classList.add("active");
      return;
    }

    const btn = e.target.closest(".view-project-btn");
    if (btn) openProjectModal(btn.dataset.id);
  });

  closeProjectModal.addEventListener("click", () => projectModal.classList.add("hidden"));
  projectModal.addEventListener("click", (e) => {
    if (e.target === projectModal) projectModal.classList.add("hidden");
  });

  mobileMenuBtn.addEventListener("click", () => navLinks.classList.toggle("open"));

  document.getElementById("projectRequestForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target;
    const feedback = document.getElementById("projectRequestFeedback");
    feedback.textContent = "Submitting project request...";
    feedback.className = "form-feedback";

    const payload = Object.fromEntries(new FormData(form).entries());
    try {
      const res = await fetch("/api/client-requests", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Submission failed");

      const ref = data.request.reference_code;
      feedback.className = "form-feedback ok";
      feedback.innerHTML = `Project submitted! Your tracking Reference Code is <strong>${esc(ref)}</strong>. Save this code to track owner approval.`;
      document.getElementById("trackCodeInput").value = ref;
      form.reset();
    } catch (err) {
      feedback.className = "form-feedback err";
      feedback.textContent = err.message;
    }
  });

  document.getElementById("trackRequestForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const code = document.getElementById("trackCodeInput").value.trim();
    const box = document.getElementById("trackResult");
    box.classList.remove("hidden");
    box.innerHTML = "Checking status...";

    try {
      const res = await fetch(`/api/client-requests/track?ref=${encodeURIComponent(code)}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Not found");

      const r = data.request;
      box.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
          <strong>${esc(r.reference_code)}</strong>
          <span class="status-tag ${statusClass(r.status)}">${esc(r.status)}</span>
        </div>
        <div><strong>${esc(r.project_title)}</strong> (${esc(r.category)})</div>
        <div style="color:#64748b;margin:4px 0;">${esc(r.location)} &bull; Budget: ${esc(r.estimated_budget)}</div>
        ${r.quoted_amount ? `<div style="margin-top:6px;"><strong>Owner Quote:</strong> ${esc(r.quoted_amount)}</div>` : ""}
        ${r.owner_notes ? `<div style="margin-top:6px;"><strong>Owner Notes:</strong> ${esc(r.owner_notes)}</div>` : ""}
        <div style="margin-top:6px;font-size:0.8rem;color:#64748b;">Last updated: ${esc(r.updated_at)}</div>
      `;
    } catch (err) {
      box.innerHTML = `<span style="color:#b91c1c;font-weight:600;">${esc(err.message)}</span>`;
    }
  });

  document.getElementById("contactForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target;
    const feedback = document.getElementById("contactFeedback");
    feedback.textContent = "Sending message...";
    feedback.className = "form-feedback";

    const payload = Object.fromEntries(new FormData(form).entries());
    try {
      const res = await fetch("/api/contact", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Could not send message");

      feedback.className = "form-feedback ok";
      feedback.textContent = data.message;
      form.reset();
    } catch (err) {
      feedback.className = "form-feedback err";
      feedback.textContent = err.message;
    }
  });

  loadStats();
  loadProjects();
})();
