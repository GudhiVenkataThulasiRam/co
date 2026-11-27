(() => {
  const logoutBtn = document.getElementById("logoutBtn");

  const projectFormModal = document.getElementById("projectFormModal");
  const workUpdateModal = document.getElementById("workUpdateModal");

  let projectsCache = [];
  let requestsCache = [];
  let messagesCache = [];
  let modalImages = [];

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
    if (s === "completed" || s === "accepted" || s === "replied") return "status-completed";
    if (s === "ongoing" || s === "in progress" || s === "under review") return "status-ongoing";
    if (s === "declined") return "status-declined";
    return "status-upcoming";
  }

  function getProjectImages(p) {
    const list = Array.isArray(p.images) && p.images.length ? p.images : [p.image_url];
    return list.filter(Boolean);
  }

  function renderModalImagesPreview() {
    const container = document.getElementById("projImagesPreview");
    if (!modalImages.length) {
      container.innerHTML = `<small style="color:#64748b;">No photos attached yet (default category image will be used if left empty).</small>`;
      return;
    }
    container.innerHTML = modalImages
      .map(
        (url, idx) => `
      <div class="preview-thumb-item">
        <img src="${esc(url)}" alt="Photo ${idx + 1}" onerror="this.src='/static/images/project-commercial.svg'" />
        <button type="button" class="remove-thumb-btn" data-remove-idx="${idx}" title="Remove photo">&times;</button>
      </div>
    `
      )
      .join("");
  }

  async function initDashboard() {
    const res = await fetch("/api/owner/session");
    const data = await res.json();
    if (!data.authenticated) {
      window.location.reload();
      return;
    }
    await Promise.all([loadOverview(), loadOwnerProjects(), loadClientRequests(), loadContactMessages()]);
  }

  async function loadOverview() {
    const res = await fetch("/api/owner/overview");
    if (!res.ok) return;
    const d = await res.json();
    document.getElementById("kpiTotal").textContent = d.total_projects;
    document.getElementById("kpiOngoing").textContent = d.ongoing_projects;
    document.getElementById("kpiCompleted").textContent = d.completed_projects;
    document.getElementById("kpiNewReq").textContent = d.new_requests;
    document.getElementById("kpiAccepted").textContent = d.accepted_requests;
    document.getElementById("kpiUnread").textContent = d.unread_messages;
    document.getElementById("reqBadge").textContent = d.new_requests;
    document.getElementById("msgBadge").textContent = d.unread_messages;
  }

  async function loadOwnerProjects() {
    const res = await fetch("/api/projects");
    const data = await res.json();
    projectsCache = data.projects || [];
    const list = document.getElementById("ownerProjectsList");

    if (!projectsCache.length) {
      list.innerHTML = `<div class="loading-state">No construction works added yet. Click "+ Add Project" to begin.</div>`;
      return;
    }

    list.innerHTML = projectsCache
      .map((p) => {
        const imgs = getProjectImages(p);
        const galleryHtml = `
          <div class="owner-gallery-strip">
            ${imgs
              .map(
                (url, idx) =>
                  `<a href="${esc(url)}" target="_blank" rel="noopener" title="Open photo ${idx + 1}"><img src="${esc(url)}" alt="${esc(p.title)} ${idx + 1}" onerror="this.src='/static/images/project-commercial.svg'" /></a>`
              )
              .join("")}
          </div>
        `;
        return `
      <article class="owner-item-card">
        <div class="owner-item-top">
          <div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:4px;">
              <span class="cat-tag">${esc(p.category)}</span>
              <span class="status-tag ${statusClass(p.status)}">${esc(p.status)}</span>
              <strong>${Number(p.progress)}% Complete</strong>
              <span class="status-tag status-upcoming">${imgs.length} ${imgs.length === 1 ? "Photo" : "Photos"}</span>
            </div>
            <h3>${esc(p.title)}</h3>
            <div class="owner-item-meta">
              <span>&#128205; ${esc(p.location)}</span>
              <span>&#128208; ${esc(p.area_sqft)}</span>
              <span>&#128176; ${esc(p.budget)}</span>
              <span>&#128197; ${esc(p.completion_year)}</span>
            </div>
          </div>
        </div>
        ${galleryHtml}
        <p style="font-size:0.92rem;color:#334155;">${esc(p.description)}</p>
        <div class="progress-bar" style="margin:12px 0;">
          <div class="progress-fill" style="width:${Number(p.progress)}%"></div>
        </div>
        <div style="font-size:0.84rem;color:#526074;">
          Latest site log: ${
            p.updates && p.updates.length
              ? `<strong>${esc(p.updates[0].milestone)}</strong> (${esc(p.updates[0].logged_at)})`
              : "None logged yet"
          }
        </div>
        <div class="owner-actions">
          <button class="btn btn-primary btn-sm log-work-btn" data-id="${p.id}">+ Post Work Update</button>
          <button class="btn btn-ghost btn-sm edit-proj-btn" data-id="${p.id}">Edit Details &amp; Photos</button>
          <button class="btn btn-danger btn-sm delete-proj-btn" data-id="${p.id}">Delete</button>
        </div>
      </article>
    `;
      })
      .join("");
  }

  async function loadClientRequests() {
    const status = document.getElementById("requestStatusFilter").value;
    const res = await fetch(`/api/owner/client-requests?status=${encodeURIComponent(status)}`);
    if (!res.ok) return;
    const data = await res.json();
    requestsCache = data.requests || [];
    const list = document.getElementById("clientRequestsList");

    if (!requestsCache.length) {
      list.innerHTML = `<div class="loading-state">No client project requests in this category.</div>`;
      return;
    }

    list.innerHTML = requestsCache
      .map(
        (r) => `
      <article class="owner-item-card" data-req-id="${r.id}">
        <div class="owner-item-top">
          <div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:4px;">
              <strong>${esc(r.reference_code)}</strong>
              <span class="cat-tag">${esc(r.category)}</span>
              <span class="status-tag ${statusClass(r.status)}">${esc(r.status)}</span>
              ${r.converted_project_id ? `<span class="status-tag status-completed">Added to Live Works</span>` : ""}
            </div>
            <h3>${esc(r.project_title)}</h3>
            <div class="owner-item-meta">
              <span><strong>Client:</strong> ${esc(r.client_name)}</span>
              <span>&#128222; ${esc(r.phone)}</span>
              <span>&#9993; ${esc(r.email)}</span>
            </div>
            <div class="owner-item-meta">
              <span>&#128205; ${esc(r.location)}</span>
              <span>Area: ${esc(r.area_sqft || "N/A")}</span>
              <span>Budget: ${esc(r.estimated_budget)}</span>
              <span>Timeline: ${esc(r.timeline || "Flexible")}</span>
            </div>
          </div>
          <small style="color:#64748b;">Submitted: ${esc(r.created_at)}</small>
        </div>

        <p style="font-size:0.92rem;background:#f8fafc;padding:10px 12px;border-radius:8px;border:1px solid #e2e8f0;">
          ${esc(r.requirements)}
        </p>

        <div class="inline-controls">
          <select class="req-status-select">
            ${["New", "Under Review", "Accepted", "In Progress", "Declined"]
              .map((s) => `<option value="${s}" ${r.status === s ? "selected" : ""}>${s}</option>`)
              .join("")}
          </select>
          <input class="req-quote-input" placeholder="Quoted Amount (e.g., 55 Lakhs)" value="${esc(r.quoted_amount || "")}" />
          <input class="req-notes-input" placeholder="Owner notes / next step for client..." value="${esc(r.owner_notes || "")}" />
        </div>

        <div class="owner-actions">
          <button class="btn btn-secondary btn-sm save-req-btn" data-id="${r.id}">Save Status &amp; Quote</button>
          ${
            !r.converted_project_id
              ? `<button class="btn btn-success btn-sm accept-promote-btn" data-id="${r.id}">Accept Project &amp; Publish to Ongoing Works</button>`
              : ""
          }
        </div>
      </article>
    `
      )
      .join("");
  }

  async function loadContactMessages() {
    const res = await fetch("/api/owner/messages");
    if (!res.ok) return;
    const data = await res.json();
    messagesCache = data.messages || [];
    const list = document.getElementById("contactMessagesList");

    if (!messagesCache.length) {
      list.innerHTML = `<div class="loading-state">No contact messages received yet.</div>`;
      return;
    }

    list.innerHTML = messagesCache
      .map(
        (m) => `
      <article class="owner-item-card" data-msg-id="${m.id}">
        <div class="owner-item-top">
          <div>
            <div style="display:flex;gap:8px;align-items:center;margin-bottom:4px;">
              <span class="status-tag ${statusClass(m.status)}">${esc(m.status)}</span>
              <strong>${esc(m.subject)}</strong>
            </div>
            <div class="owner-item-meta">
              <span><strong>From:</strong> ${esc(m.name)}</span>
              <span>&#9993; ${esc(m.email)}</span>
              ${m.phone ? `<span>&#128222; ${esc(m.phone)}</span>` : ""}
              <span>Received: ${esc(m.created_at)}</span>
            </div>
          </div>
        </div>
        <p style="font-size:0.92rem;background:#f8fafc;padding:10px 12px;border-radius:8px;border:1px solid #e2e8f0;">
          ${esc(m.message)}
        </p>
        <div class="inline-controls">
          <select class="msg-status-select">
            ${["Unread", "Read", "Replied"]
              .map((s) => `<option value="${s}" ${m.status === s ? "selected" : ""}>${s}</option>`)
              .join("")}
          </select>
          <input class="msg-note-input" placeholder="Internal follow-up / reply note..." value="${esc(m.owner_reply_note || "")}" />
          <button class="btn btn-secondary btn-sm save-msg-btn" data-id="${m.id}">Update Inquiry</button>
        </div>
      </article>
    `
      )
      .join("");
  }

  logoutBtn.addEventListener("click", async () => {
    await fetch("/api/owner/logout", { method: "POST" });
    window.location.reload();
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
      btn.classList.add("active");
      document.getElementById(btn.dataset.tab).classList.remove("hidden");
    });
  });

  document.getElementById("requestStatusFilter").addEventListener("change", loadClientRequests);

  const projProgress = document.getElementById("projProgress");
  const projProgressVal = document.getElementById("projProgressVal");
  projProgress.addEventListener("input", () => {
    projProgressVal.textContent = `${projProgress.value}%`;
  });

  document.getElementById("openAddProjectBtn").addEventListener("click", () => {
    document.getElementById("projectFormTitle").textContent = "Add New Project";
    document.getElementById("editProjectId").value = "";
    document.getElementById("ownerProjectForm").reset();
    document.getElementById("projYear").value = "2026";
    projProgress.value = 25;
    projProgressVal.textContent = "25%";
    modalImages = [];
    renderModalImagesPreview();
    document.getElementById("initialMilestoneWrap").classList.remove("hidden");
    document.getElementById("projectFormFeedback").textContent = "";
    projectFormModal.classList.remove("hidden");
  });

  document.getElementById("closeProjectFormModal").addEventListener("click", () => {
    projectFormModal.classList.add("hidden");
  });

  // Upload multiple photos as soon as selected
  document.getElementById("projImageFiles").addEventListener("change", async (e) => {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    const feedback = document.getElementById("projectFormFeedback");
    feedback.className = "form-feedback";
    feedback.textContent = `Uploading ${files.length} photo(s)...`;

    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    const upRes = await fetch("/api/owner/upload", { method: "POST", body: fd });
    const upData = await upRes.json();
    if (!upRes.ok) {
      feedback.className = "form-feedback err";
      feedback.textContent = upData.error || "Image upload failed";
      return;
    }

    (upData.image_urls || []).forEach((u) => {
      if (!modalImages.includes(u)) modalImages.push(u);
    });
    renderModalImagesPreview();
    feedback.className = "form-feedback ok";
    feedback.textContent = `${upData.image_urls.length} photo(s) attached.`;
    e.target.value = "";
  });

  document.getElementById("addImageUrlBtn").addEventListener("click", () => {
    const input = document.getElementById("projImageUrlInput");
    const url = input.value.trim();
    if (!url) return;
    if (!modalImages.includes(url)) {
      modalImages.push(url);
      renderModalImagesPreview();
    }
    input.value = "";
  });

  document.getElementById("projImagesPreview").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-remove-idx]");
    if (!btn) return;
    modalImages.splice(Number(btn.dataset.removeIdx), 1);
    renderModalImagesPreview();
  });

  document.getElementById("ownerProjectForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const feedback = document.getElementById("projectFormFeedback");
    feedback.className = "form-feedback";
    feedback.textContent = "Saving...";

    const extraUrl = document.getElementById("projImageUrlInput").value.trim();
    if (extraUrl && !modalImages.includes(extraUrl)) {
      modalImages.push(extraUrl);
    }

    const editId = document.getElementById("editProjectId").value;
    const payload = {
      title: document.getElementById("projTitle").value,
      category: document.getElementById("projCategory").value,
      status: document.getElementById("projStatus").value,
      progress: Number(projProgress.value),
      location: document.getElementById("projLocation").value,
      area_sqft: document.getElementById("projArea").value,
      budget: document.getElementById("projBudget").value,
      completion_year: document.getElementById("projYear").value,
      highlights: document.getElementById("projHighlights").value,
      images: modalImages,
      description: document.getElementById("projDescription").value,
      initial_milestone: document.getElementById("projInitialMilestone").value,
    };

    const url = editId ? `/api/owner/projects/${editId}` : "/api/owner/projects";
    const method = editId ? "PUT" : "POST";

    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      feedback.className = "form-feedback err";
      feedback.textContent = data.error || "Failed to save project";
      return;
    }

    projectFormModal.classList.add("hidden");
    await Promise.all([loadOverview(), loadOwnerProjects()]);
  });

  const updateProgress = document.getElementById("updateProgress");
  const updateProgressVal = document.getElementById("updateProgressVal");
  updateProgress.addEventListener("input", () => {
    updateProgressVal.textContent = `${updateProgress.value}%`;
  });

  document.getElementById("closeWorkUpdateModal").addEventListener("click", () => {
    workUpdateModal.classList.add("hidden");
  });

  document.getElementById("workUpdateForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const projectId = document.getElementById("workUpdateProjectId").value;
    const feedback = document.getElementById("workUpdateFeedback");
    feedback.textContent = "Publishing update...";

    const res = await fetch(`/api/owner/projects/${projectId}/updates`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        milestone: document.getElementById("updateMilestone").value,
        progress: Number(updateProgress.value),
        status: document.getElementById("updateStatus").value,
        notes: document.getElementById("updateNotes").value,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      feedback.className = "form-feedback err";
      feedback.textContent = data.error || "Failed to publish update";
      return;
    }

    workUpdateModal.classList.add("hidden");
    await Promise.all([loadOverview(), loadOwnerProjects()]);
  });

  document.getElementById("ownerProjectsList").addEventListener("click", async (e) => {
    const logBtn = e.target.closest(".log-work-btn");
    const editBtn = e.target.closest(".edit-proj-btn");
    const delBtn = e.target.closest(".delete-proj-btn");

    if (logBtn) {
      const p = projectsCache.find((x) => x.id === Number(logBtn.dataset.id));
      if (!p) return;
      document.getElementById("workUpdateProjectId").value = p.id;
      document.getElementById("workUpdateProjectName").textContent = p.title;
      document.getElementById("workUpdateForm").reset();
      updateProgress.value = p.progress;
      updateProgressVal.textContent = `${p.progress}%`;
      document.getElementById("updateStatus").value = p.status;
      document.getElementById("workUpdateFeedback").textContent = "";
      workUpdateModal.classList.remove("hidden");
    }

    if (editBtn) {
      const p = projectsCache.find((x) => x.id === Number(editBtn.dataset.id));
      if (!p) return;
      document.getElementById("projectFormTitle").textContent = `Edit: ${p.title}`;
      document.getElementById("editProjectId").value = p.id;
      document.getElementById("projTitle").value = p.title;
      document.getElementById("projCategory").value = p.category;
      document.getElementById("projStatus").value = p.status;
      projProgress.value = p.progress;
      projProgressVal.textContent = `${p.progress}%`;
      document.getElementById("projLocation").value = p.location;
      document.getElementById("projArea").value = p.area_sqft;
      document.getElementById("projBudget").value = p.budget;
      document.getElementById("projYear").value = p.completion_year;
      document.getElementById("projHighlights").value = p.highlights || "";
      document.getElementById("projImageUrlInput").value = "";
      modalImages = [...getProjectImages(p)];
      renderModalImagesPreview();
      document.getElementById("projDescription").value = p.description;
      document.getElementById("initialMilestoneWrap").classList.add("hidden");
      document.getElementById("projectFormFeedback").textContent = "";
      projectFormModal.classList.remove("hidden");
    }

    if (delBtn) {
      if (!confirm("Delete this project from your portfolio?")) return;
      const res = await fetch(`/api/owner/projects/${delBtn.dataset.id}`, { method: "DELETE" });
      if (res.ok) {
        await Promise.all([loadOverview(), loadOwnerProjects()]);
      }
    }
  });

  document.getElementById("clientRequestsList").addEventListener("click", async (e) => {
    const saveBtn = e.target.closest(".save-req-btn");
    const promoteBtn = e.target.closest(".accept-promote-btn");
    const btn = saveBtn || promoteBtn;
    if (!btn) return;

    const card = btn.closest("[data-req-id]");
    const id = btn.dataset.id;
    const status = promoteBtn ? "In Progress" : card.querySelector(".req-status-select").value;
    const quoted_amount = card.querySelector(".req-quote-input").value;
    const owner_notes = card.querySelector(".req-notes-input").value;

    const res = await fetch(`/api/owner/client-requests/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        status,
        quoted_amount,
        owner_notes,
        promote_to_portfolio: Boolean(promoteBtn),
      }),
    });

    if (res.ok) {
      await Promise.all([loadOverview(), loadClientRequests(), loadOwnerProjects()]);
    }
  });

  document.getElementById("contactMessagesList").addEventListener("click", async (e) => {
    const btn = e.target.closest(".save-msg-btn");
    if (!btn) return;
    const card = btn.closest("[data-msg-id]");
    const id = btn.dataset.id;
    const status = card.querySelector(".msg-status-select").value;
    const owner_reply_note = card.querySelector(".msg-note-input").value;

    const res = await fetch(`/api/owner/messages/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status, owner_reply_note }),
    });

    if (res.ok) {
      await Promise.all([loadOverview(), loadContactMessages()]);
    }
  });

  initDashboard();
})();
