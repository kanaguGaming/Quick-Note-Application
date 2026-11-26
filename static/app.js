(() => {
  "use strict";

  const state = {
    notes: [],
    selectedColor: "default",
    searchQuery: "",
    editingId: null,
    isSaving: false,
  };

  const els = {
    composerCard: document.querySelector(".composer-card"),
    form: document.getElementById("note-form"),
    titleInput: document.getElementById("note-title"),
    contentInput: document.getElementById("note-content"),
    pinnedInput: document.getElementById("note-pinned"),
    saveBtn: document.getElementById("save-btn"),
    charCount: document.getElementById("char-count"),
    formFeedback: document.getElementById("form-feedback"),
    swatches: Array.from(document.querySelectorAll(".swatch")),
    searchInput: document.getElementById("search-input"),
    notesGrid: document.getElementById("notes-grid"),
    emptyState: document.getElementById("empty-state"),
    emptyTitle: document.getElementById("empty-title"),
    emptySubtitle: document.getElementById("empty-subtitle"),
    notesCountPill: document.getElementById("notes-count-pill"),
    connectionPill: document.getElementById("connection-pill"),
    connectionText: document.getElementById("connection-text"),
    syncBadge: document.getElementById("sync-badge"),
    toast: document.getElementById("toast"),
  };

  let toastTimer = null;
  let searchTimer = null;

  async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
      ...options,
    });

    let payload = {};
    try {
      payload = await response.json();
    } catch {
      payload = {};
    }

    if (!response.ok) {
      throw new Error(payload.error || `Request failed (${response.status})`);
    }
    return { status: response.status, payload };
  }

  function setConnectionStatus(online, label) {
    els.connectionPill.classList.toggle("is-online", online);
    els.connectionPill.classList.toggle("is-offline", !online);
    els.connectionText.textContent = label;
  }

  function showToast(message, isError = false) {
    clearTimeout(toastTimer);
    els.toast.textContent = message;
    els.toast.classList.toggle("is-error", isError);
    els.toast.hidden = false;
    toastTimer = setTimeout(() => {
      els.toast.hidden = true;
    }, 2800);
  }

  function setFeedback(message, type = "") {
    els.formFeedback.textContent = message;
    els.formFeedback.className = "form-feedback";
    if (type) {
      els.formFeedback.classList.add(type);
    }
  }

  function updateCharCount() {
    const len = els.contentInput.value.length;
    els.charCount.textContent = `${len} / 20000`;
  }

  function selectColor(color) {
    state.selectedColor = color;
    els.composerCard.dataset.color = color;
    for (const swatch of els.swatches) {
      const isSelected = swatch.dataset.color === color;
      swatch.classList.toggle("is-selected", isSelected);
      swatch.setAttribute("aria-checked", String(isSelected));
    }
  }

  function formatTimestamp(isoString) {
    if (!isoString) return "";
    const date = new Date(isoString);
    if (Number.isNaN(date.getTime())) return isoString;
    return date.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function updateCountPill(count) {
    els.notesCountPill.textContent = count === 1 ? "1 note" : `${count} notes`;
  }

  function renderNotes() {
    els.notesGrid.innerHTML = "";
    updateCountPill(state.notes.length);

    if (state.notes.length === 0) {
      els.emptyState.hidden = false;
      if (state.searchQuery.trim()) {
        els.emptyTitle.textContent = "No matching notes";
        els.emptySubtitle.textContent = `No saved notes matched "${state.searchQuery.trim()}".`;
      } else {
        els.emptyTitle.textContent = "No notes yet";
        els.emptySubtitle.textContent = "Write a note above and click Save Note to store it in the database.";
      }
      return;
    }

    els.emptyState.hidden = true;

    for (const note of state.notes) {
      const card = document.createElement("article");
      card.className = "note-card";
      if (note.pinned) {
        card.classList.add("is-pinned");
      }
      card.dataset.color = note.color || "default";
      card.dataset.noteId = String(note.id);

      if (state.editingId === note.id) {
        renderEditCard(card, note);
      } else {
        renderViewCard(card, note);
      }

      els.notesGrid.appendChild(card);
    }
  }

  function renderViewCard(card, note) {
    if (note.title || note.pinned) {
      const header = document.createElement("div");
      header.className = "note-card-header";

      const titleEl = document.createElement("h3");
      titleEl.className = "note-title";
      titleEl.textContent = note.title || "Untitled note";
      header.appendChild(titleEl);

      if (note.pinned) {
        const pinChip = document.createElement("span");
        pinChip.className = "pin-chip";
        pinChip.textContent = "Pinned";
        header.appendChild(pinChip);
      }
      card.appendChild(header);
    }

    const body = document.createElement("p");
    body.className = "note-body";
    body.textContent = note.content;
    card.appendChild(body);

    const footer = document.createElement("div");
    footer.className = "note-footer";

    const time = document.createElement("span");
    time.className = "note-time";
    const timeLabel = note.updated_at !== note.created_at ? "Edited" : "Saved";
    time.textContent = `${timeLabel} ${formatTimestamp(note.updated_at)}`;
    footer.appendChild(time);

    const actions = document.createElement("div");
    actions.className = "note-actions";

    const pinBtn = document.createElement("button");
    pinBtn.type = "button";
    pinBtn.className = "icon-btn";
    pinBtn.textContent = note.pinned ? "Unpin" : "Pin";
    pinBtn.addEventListener("click", () => togglePin(note));

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "icon-btn";
    editBtn.textContent = "Edit";
    editBtn.addEventListener("click", () => {
      state.editingId = note.id;
      renderNotes();
    });

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "icon-btn is-danger";
    deleteBtn.textContent = "Delete";
    deleteBtn.addEventListener("click", () => removeNote(note.id));

    actions.append(pinBtn, editBtn, deleteBtn);
    footer.appendChild(actions);
    card.appendChild(footer);
  }

  function renderEditCard(card, note) {
    const form = document.createElement("form");
    form.className = "edit-form";

    const titleInput = document.createElement("input");
    titleInput.type = "text";
    titleInput.className = "edit-title";
    titleInput.placeholder = "Title (optional)";
    titleInput.maxLength = 200;
    titleInput.value = note.title || "";

    const contentInput = document.createElement("textarea");
    contentInput.className = "edit-content";
    contentInput.maxLength = 20000;
    contentInput.value = note.content;
    contentInput.required = true;

    const actions = document.createElement("div");
    actions.className = "edit-actions";

    const cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.className = "btn-secondary";
    cancelBtn.textContent = "Cancel";
    cancelBtn.addEventListener("click", () => {
      state.editingId = null;
      renderNotes();
    });

    const saveEditBtn = document.createElement("button");
    saveEditBtn.type = "submit";
    saveEditBtn.className = "btn-primary-sm";
    saveEditBtn.textContent = "Update";

    actions.append(cancelBtn, saveEditBtn);
    form.append(titleInput, contentInput, actions);

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const updatedContent = contentInput.value.trim();
      if (!updatedContent) {
        showToast("Note content cannot be empty.", true);
        contentInput.focus();
        return;
      }

      saveEditBtn.disabled = true;
      try {
        els.syncBadge.textContent = "PATCH /api/notes…";
        await apiRequest(`/api/notes/${note.id}`, {
          method: "PATCH",
          body: JSON.stringify({
            title: titleInput.value,
            content: updatedContent,
          }),
        });
        state.editingId = null;
        els.syncBadge.textContent = "Updated (200 OK)";
        showToast("Note updated in database.");
        await loadNotes();
      } catch (err) {
        showToast(err.message, true);
        saveEditBtn.disabled = false;
      }
    });

    card.appendChild(form);
    setTimeout(() => contentInput.focus(), 0);
  }

  async function loadNotes() {
    const query = state.searchQuery.trim();
    const url = query ? `/api/notes?q=${encodeURIComponent(query)}` : "/api/notes";
    els.syncBadge.textContent = "Loading…";
    try {
      const { status, payload } = await apiRequest(url, { method: "GET" });
      state.notes = payload.notes || [];
      setConnectionStatus(true, "Backend connected");
      els.syncBadge.textContent = `Synced (${status} OK)`;
      renderNotes();
    } catch (err) {
      setConnectionStatus(false, "Backend offline");
      els.syncBadge.textContent = "Sync failed";
      showToast(err.message, true);
    }
  }

  async function handleSaveNote(event) {
    event.preventDefault();
    if (state.isSaving) return;

    const title = els.titleInput.value;
    const content = els.contentInput.value;

    if (!content.trim()) {
      setFeedback("Please write something before saving.", "is-error");
      els.contentInput.focus();
      return;
    }

    state.isSaving = true;
    els.saveBtn.disabled = true;
    els.saveBtn.querySelector(".btn-label").textContent = "Saving…";
    els.syncBadge.textContent = "POST /api/notes…";
    setFeedback("");

    try {
      const { status, payload } = await apiRequest("/api/notes", {
        method: "POST",
        body: JSON.stringify({
          title,
          content,
          color: state.selectedColor,
          pinned: els.pinnedInput.checked,
        }),
      });

      els.titleInput.value = "";
      els.contentInput.value = "";
      els.pinnedInput.checked = false;
      selectColor("default");
      updateCharCount();

      setFeedback(`Saved to database (HTTP ${status} Created).`, "is-success");
      showToast("Note saved to SQLite database.");

      if (state.searchQuery.trim()) {
        state.searchQuery = "";
        els.searchInput.value = "";
      }
      await loadNotes();
      if (payload.note) {
        els.syncBadge.textContent = `Saved #${payload.note.id} (${status})`;
      }
    } catch (err) {
      setFeedback(err.message, "is-error");
      els.syncBadge.textContent = "Save failed";
      showToast(err.message, true);
    } finally {
      state.isSaving = false;
      els.saveBtn.disabled = false;
      els.saveBtn.querySelector(".btn-label").textContent = "Save Note";
    }
  }

  async function togglePin(note) {
    try {
      els.syncBadge.textContent = "PATCH /api/notes…";
      await apiRequest(`/api/notes/${note.id}`, {
        method: "PATCH",
        body: JSON.stringify({ pinned: !note.pinned }),
      });
      await loadNotes();
      showToast(note.pinned ? "Note unpinned." : "Note pinned to top.");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function removeNote(noteId) {
    try {
      els.syncBadge.textContent = "DELETE /api/notes…";
      const { status } = await apiRequest(`/api/notes/${noteId}`, {
        method: "DELETE",
      });
      if (state.editingId === noteId) {
        state.editingId = null;
      }
      await loadNotes();
      els.syncBadge.textContent = `Deleted (${status} OK)`;
      showToast("Note deleted from database.");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function bindEvents() {
    els.form.addEventListener("submit", handleSaveNote);

    els.contentInput.addEventListener("input", () => {
      updateCharCount();
      if (els.formFeedback.classList.contains("is-error")) {
        setFeedback("");
      }
    });

    els.contentInput.addEventListener("keydown", (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
        event.preventDefault();
        els.form.requestSubmit();
      }
    });

    for (const swatch of els.swatches) {
      swatch.addEventListener("click", () => {
        selectColor(swatch.dataset.color || "default");
      });
    }

    els.searchInput.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.searchQuery = els.searchInput.value;
        loadNotes();
      }, 180);
    });
  }

  bindEvents();
  updateCharCount();
  loadNotes();
})();
