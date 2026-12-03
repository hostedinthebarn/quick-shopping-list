import { HaPanelBase, html, css } from "./vendor/ha-panel-base.js";

class QuickShoppingListPanel extends HaPanelBase {
  static properties = {
    _data: { state: true },
    _form: { state: true },
    _filter: { state: true },
    _showPurchased: { state: true },
    _showSnoozed: { state: true },
    _grouped: { state: true },
    _editing: { state: true },
    _cands: { state: true },
    _busy: { state: true },
    _error: { state: true },
    _loaded: { state: true },
  };

  static styles = [
    HaPanelBase.topbarStyles,
    css`
      *,
      *::before,
      *::after {
        box-sizing: border-box;
      }

      :host {
        display: block;
        min-height: 100%;
        background: radial-gradient(circle at top left, rgba(var(--rgb-primary-color), 0.1), transparent 30%),
          var(--lovelace-background, var(--primary-background-color));
        color: var(--primary-text-color);
      }

      .shell {
        max-width: 680px;
        margin: 0 auto;
        padding: 12px 16px 80px;
      }

      /* ── Topbar ─────────────────────────────────────── */
      .topbar-row {
        position: sticky;
        top: 0;
        z-index: 10;
        display: flex;
        align-items: center;
        gap: 8px;
        padding: 5px 8px;
        margin-bottom: 14px;
        border-radius: 999px;
        background: color-mix(in srgb, var(--card-background-color, #fff) 90%, rgba(var(--rgb-primary-color), 0.08) 10%);
        border: 1px solid rgba(var(--rgb-primary-text-color), 0.1);
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.08);
        backdrop-filter: blur(12px);
      }
      .topbar-row > .hpk-topbar {
        flex: 1;
        align-items: center;
        min-width: 0;
      }
      .topbar-row .hpk-hero-copy h1 {
        font-size: 1rem;
        font-weight: 700;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
      }
      .nav-btn {
        width: 36px;
        height: 36px;
        padding: 0;
        border: 0;
        border-radius: 999px;
        background: transparent;
        color: var(--primary-text-color);
        cursor: pointer;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex: 0 0 auto;
        opacity: 0.72;
        transition: opacity 0.12s, background 0.12s;
      }
      .nav-btn:hover {
        opacity: 1;
        background: rgba(var(--rgb-primary-text-color), 0.08);
      }
      .nav-btn:disabled {
        opacity: 0.4;
        cursor: wait;
      }
      .nav-btn ha-icon {
        width: 20px;
        height: 20px;
      }

      /* ── Filter pills ───────────────────────────────── */
      .filter-strip {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        padding: 0 2px 12px;
      }

      .filter-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 7px 14px;
        border-radius: 999px;
        border: 1.5px solid rgba(var(--rgb-primary-text-color), 0.14);
        background: var(--card-background-color);
        color: var(--primary-text-color);
        font: inherit;
        font-weight: 600;
        font-size: 0.88rem;
        cursor: pointer;
        white-space: nowrap;
        flex: 0 0 auto;
        transition: border-color 0.12s, background 0.12s, color 0.12s;
      }
      .filter-pill:hover {
        border-color: var(--primary-color);
      }
      .filter-pill.pill-active {
        background: var(--primary-color);
        border-color: var(--primary-color);
        color: white;
      }
      .pill-count {
        font-size: 0.76rem;
        font-weight: 700;
        opacity: 0.8;
        min-width: 16px;
        text-align: center;
      }

      /* ── Add bar ────────────────────────────────────── */
      .add-bar {
        display: grid;
        grid-template-columns: 72px 1fr 112px 66px;
        gap: 8px;
        margin-bottom: 16px;
      }
      .add-input {
        width: 100%;
        padding: 10px 14px;
        border-radius: 999px;
        border: 1.5px solid rgba(var(--rgb-primary-text-color), 0.14);
        background: var(--card-background-color);
        color: var(--primary-text-color);
        font: inherit;
        font-size: 0.94rem;
        transition: border-color 0.12s;
      }
      .add-input:focus {
        outline: none;
        border-color: var(--primary-color);
      }
      .add-input::placeholder {
        color: var(--secondary-text-color);
        opacity: 0.7;
      }
      .add-input:disabled {
        opacity: 0.5;
        cursor: wait;
      }

      .add-btn {
        padding: 10px 14px;
        border-radius: 999px;
        border: 0;
        background: var(--primary-color);
        color: white;
        font: inherit;
        font-weight: 700;
        font-size: 0.94rem;
        cursor: pointer;
        white-space: nowrap;
        transition: opacity 0.12s;
      }
      .add-btn:disabled {
        opacity: 0.5;
        cursor: wait;
      }

      /* ── Item rows ──────────────────────────────────── */
      .item-list {
        display: flex;
        flex-direction: column;
        gap: 8px;
        margin-bottom: 4px;
      }

      .item-row {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 15px 16px;
        border-radius: 18px;
        border: 1px solid rgba(var(--rgb-primary-text-color), 0.08);
        background: var(--card-background-color);
        box-shadow: 0 1px 4px rgba(0, 0, 0, 0.06);
        text-align: left;
        width: 100%;
        color: var(--primary-text-color);
        font: inherit;
      }

      button.item-row {
        cursor: pointer;
        transition: background 0.12s;
      }

      .active-row:hover {
        background: color-mix(in srgb, var(--card-background-color) 82%, var(--primary-color) 18%);
      }
      .active-row:disabled {
        opacity: 0.55;
        cursor: wait;
      }

      .purchased-row {
        opacity: 0.7;
        cursor: default;
      }

      .item-content {
        flex: 1;
        display: flex;
        align-items: center;
        gap: 8px;
        flex-wrap: wrap;
        min-width: 0;
      }

      .item-name {
        font-size: 1rem;
        font-weight: 500;
        min-width: 0;
        word-break: break-word;
      }

      .struck .item-name {
        text-decoration: line-through;
        opacity: 0.65;
      }

      .check-icon {
        flex: 0 0 auto;
        opacity: 0.28;
        display: inline-flex;
        align-items: center;
        transition: opacity 0.12s, color 0.12s;
      }
      .check-icon ha-icon {
        width: 22px;
        height: 22px;
      }
      .active-row:hover .check-icon {
        opacity: 0.8;
        color: var(--primary-color);
      }

      /* ── Item pictures ──────────────────────────────── */
      /* A fixed box whatever the picture's shape, so the names stay in one
         column and the list can be scanned down the left edge. */
      .item-thumb {
        flex: 0 0 auto;
        width: 44px;
        height: 44px;
        border-radius: 12px;
        object-fit: cover;
        background: var(--secondary-background-color);
        border: 1px solid rgba(var(--rgb-primary-text-color), 0.08);
      }
      .thumb-empty {
        flex: 0 0 auto;
        width: 44px;
        height: 44px;
        border-radius: 12px;
        background: var(--secondary-background-color);
        border: 1px dashed rgba(var(--rgb-primary-text-color), 0.14);
        display: inline-flex;
        align-items: center;
        justify-content: center;
        color: var(--secondary-text-color);
        opacity: 0.55;
      }
      .thumb-empty ha-icon {
        width: 20px;
        height: 20px;
      }

      .img-picker {
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        align-items: center;
        padding: 0 2px 10px;
      }
      .img-btn {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 6px 12px;
        border-radius: 999px;
        border: 1.5px solid rgba(var(--rgb-primary-text-color), 0.14);
        background: var(--card-background-color);
        color: var(--primary-text-color);
        font: inherit;
        font-size: 0.85rem;
        cursor: pointer;
      }
      .img-btn:hover { border-color: var(--primary-color); }
      .img-btn:disabled { opacity: 0.45; cursor: wait; }
      .img-btn ha-icon { width: 16px; height: 16px; }
      .img-hint {
        font-size: 0.8rem;
        color: var(--secondary-text-color);
      }
      .cand-grid {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(76px, 1fr));
        gap: 8px;
        padding: 0 2px 12px;
      }
      .cand {
        padding: 4px;
        border-radius: 14px;
        border: 1.5px solid rgba(var(--rgb-primary-text-color), 0.12);
        background: var(--card-background-color);
        cursor: pointer;
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 4px;
      }
      .cand:hover { border-color: var(--primary-color); }
      .cand img {
        width: 100%;
        aspect-ratio: 1;
        object-fit: contain;
        border-radius: 10px;
        background: white;
      }
      .cand span {
        font-size: 0.68rem;
        line-height: 1.15;
        color: var(--secondary-text-color);
        text-align: center;
        max-height: 2.3em;
        overflow: hidden;
      }

      /* ── Badges ─────────────────────────────────────── */
      .badge {
        display: inline-flex;
        align-items: center;
        padding: 3px 9px;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        white-space: nowrap;
        flex: 0 0 auto;
      }
      .qty-badge {
        background: rgba(var(--rgb-primary-color), 0.13);
        color: var(--primary-color);
      }
      .store-badge {
        background: rgba(var(--rgb-primary-text-color), 0.07);
        color: var(--secondary-text-color);
      }

      /* ── Undo / delete ──────────────────────────────── */
      .undo-btn,
      .del-btn {
        flex: 0 0 auto;
        width: 36px;
        height: 36px;
        padding: 0;
        border: 0;
        border-radius: 999px;
        cursor: pointer;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        font: inherit;
        transition: opacity 0.12s;
      }
      .undo-btn {
        background: rgba(var(--rgb-primary-color), 0.1);
        color: var(--primary-color);
      }
      .del-btn {
        background: rgba(198, 40, 40, 0.1);
        color: #c62828;
      }
      .undo-btn:disabled,
      .del-btn:disabled {
        opacity: 0.4;
        cursor: wait;
      }
      .undo-btn ha-icon,
      .del-btn ha-icon {
        width: 18px;
        height: 18px;
      }

      /* ── Purchased section ──────────────────────────── */
      .when-badge {
        opacity: 0.65;
        font-variant-numeric: tabular-nums;
      }
      .dept-group { margin-bottom: 14px; }
      .dept-head {
        display: flex; align-items: center; gap: 6px;
        font-size: 0.78rem; font-weight: 600; text-transform: uppercase;
        letter-spacing: 0.06em; color: var(--secondary-text-color);
        padding: 4px 2px 6px; border-bottom: 1px solid var(--divider-color);
        margin-bottom: 6px;
      }
      .dept-head-unsorted { color: var(--warning-color, #b58b00); }
      .active-wrap { display: flex; align-items: stretch; gap: 4px; }
      .active-wrap .item-row { flex: 1; min-width: 0; }
      .dept-btn {
        flex: 0 0 auto; background: none; border: none; cursor: pointer;
        color: var(--secondary-text-color); padding: 0 6px; border-radius: 8px;
      }
      .dept-btn:hover { background: var(--secondary-background-color); }
      .dept-picker {
        display: flex; gap: 6px; align-items: center; padding: 6px 2px 10px;
      }
      .qty-edit {
        flex: 0 0 64px;
        width: 64px;
        padding: 6px 8px;
        border-radius: 8px;
        border: 1px solid var(--divider-color);
        background: var(--card-background-color);
        color: var(--primary-text-color);
        font-size: 0.9rem;
      }
      .dept-picker select {
        flex: 1; min-width: 0; padding: 6px 8px; border-radius: 8px;
        border: 1px solid var(--divider-color);
        background: var(--card-background-color);
        color: var(--primary-text-color); font-size: 0.9rem;
      }
      .dept-close {
        border: none; background: var(--secondary-background-color);
        color: var(--primary-text-color); border-radius: 8px;
        padding: 6px 10px; cursor: pointer; font-size: 0.85rem;
      }
      .purchased-section {
        margin-top: 14px;
      }

      .purchased-head {
        display: flex;
        align-items: center;
        gap: 10px;
        margin-bottom: 10px;
      }

      .purchased-toggle {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 8px 14px;
        border-radius: 999px;
        border: 1.5px solid rgba(var(--rgb-primary-text-color), 0.14);
        background: transparent;
        color: var(--secondary-text-color);
        font: inherit;
        font-size: 0.88rem;
        cursor: pointer;
        transition: border-color 0.12s;
      }
      .purchased-toggle:hover {
        border-color: var(--primary-color);
        color: var(--primary-text-color);
      }
      .purchased-toggle ha-icon {
        width: 18px;
        height: 18px;
      }

      .clear-btn {
        padding: 8px 16px;
        border-radius: 999px;
        border: 0;
        background: rgba(198, 40, 40, 0.1);
        color: #c62828;
        font: inherit;
        font-size: 0.88rem;
        font-weight: 600;
        cursor: pointer;
        transition: opacity 0.12s;
      }
      .clear-btn:disabled {
        opacity: 0.45;
        cursor: wait;
      }

      .purchased-list {
        opacity: 0.85;
      }

      /* ── Empty / error ──────────────────────────────── */
      .empty-state {
        padding: 32px 20px;
        text-align: center;
        color: var(--secondary-text-color);
        border-radius: 18px;
        border: 1.5px dashed rgba(var(--rgb-primary-text-color), 0.14);
        font-size: 0.96rem;
      }

      .error-bar {
        margin-bottom: 10px;
        padding: 10px 14px;
        border-radius: 12px;
        background: rgba(198, 40, 40, 0.12);
        color: #c62828;
        font-size: 0.9rem;
      }

      /* ── Mobile ─────────────────────────────────────── */
      @media (max-width: 500px) {
        .shell {
          padding: 10px 12px 60px;
        }

        .add-bar {
          grid-template-columns: 60px 1fr 64px;
          grid-template-rows: auto auto;
        }
        .name-input {
          grid-column: 1 / -1;
          grid-row: 1;
        }
        .qty-input {
          grid-column: 1;
          grid-row: 2;
        }
        .tag-input {
          grid-column: 2;
          grid-row: 2;
        }
        .add-btn {
          grid-column: 3;
          grid-row: 2;
        }

        .item-row {
          padding: 14px;
          border-radius: 16px;
        }
        .item-name {
          font-size: 0.96rem;
        }
      }
    `,
  ];

  constructor() {
    super();
    this._data = { active_items: [], snoozed_items: [], purchased_items: [], available_tags: [],
                   departments: [], walk_orders: {}, grouped: {},
                   purchased_rollup: [], summary: {} };
    this._form = { quantity: "", name: "", tag: "" };
    this._filter = "All";
    this._showPurchased = false;
    this._showSnoozed = false;
    this._wakeTimer = null;
    this._grouped = true;
    this._editing = null;   // item_id whose department picker is open
    // Open Food Facts candidates for the item whose picker is open.
    this._cands = { itemId: null, loading: false, list: [], error: "" };
    this._busy = false;
    this._error = "";
    this._loaded = false;
  }

  updated(changedProperties) {
    if (changedProperties.has("hass") && this.hass && !this._loaded) {
      this._loaded = true;
      this.load();
    }
  }

  async load() {
    if (!this.hass) return;
    try {
      this._data = await this.hass.callWS({ type: "quick_shopping_list/get_dashboard" });
      const tags = this._data.available_tags || [];
      if (this._filter !== "All" && !tags.includes(this._filter)) {
        this._filter = "All";
      }
      this._error = "";
      this._scheduleWake();
    } catch (err) {
      this._error = err?.message || String(err);
    }
  }

  // A snoozed item comes back on its own server-side, but this panel only
  // re-reads when asked - and the kitchen tablet stays open for days. One
  // timer, set for the earliest expiry, puts it back on screen unprompted.
  _scheduleWake() {
    window.clearTimeout(this._wakeTimer);
    this._wakeTimer = null;
    const next = Date.parse(this._data?.next_unsnooze || "");
    if (Number.isNaN(next)) return;
    const ms = Math.min(Math.max(next - Date.now() + 1000, 1000), 2 ** 31 - 1);
    this._wakeTimer = window.setTimeout(() => this.load(), ms);
  }

  connectedCallback() {
    super.connectedCallback();
    // Coming back to the panel: the timer was cleared on the way out.
    if (this._loaded) this.load();
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    window.clearTimeout(this._wakeTimer);
    this._wakeTimer = null;
  }

  async snoozeItem(itemId) {
    this._busy = true;
    try {
      await this.hass.callWS({ type: "quick_shopping_list/snooze_item", item_id: itemId });
      if (this._editing === itemId) this._editing = null;
      this._error = "";
      await this.load();
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
    }
  }

  async unsnoozeItem(itemId) {
    this._busy = true;
    try {
      await this.hass.callWS({ type: "quick_shopping_list/unsnooze_item", item_id: itemId });
      this._error = "";
      await this.load();
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
    }
  }

  snoozedFiltered() {
    const items = this._data?.snoozed_items || [];
    if (this._filter === "All") return items;
    return items.filter((i) => (i.tags || []).includes(this._filter));
  }

  _backAt(iso) {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "soon";
    const time = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    if (d.toDateString() === new Date().toDateString()) return `back at ${time}`;
    return `back ${d.toLocaleDateString([], { weekday: "short" })} ${time}`;
  }

  async addItem() {
    const name = (this._form.name || "").trim();
    if (!name) {
      this._error = "Item name is required.";
      return;
    }
    const tag = (this._form.tag || "").trim();
    this._busy = true;
    try {
      await this.hass.callWS({
        type: "quick_shopping_list/add_item",
        name,
        quantity: (this._form.quantity || "").trim(),
        tags: tag ? [tag] : [],
      });
      this._form = { quantity: "", name: "", tag: this._form.tag };
      this._error = "";
      await this.load();
      // The picture lookup runs in the background so the add stays instant;
      // one delayed re-read is what puts the thumbnail on screen.
      window.setTimeout(() => this.load(), 2500);
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
    }
  }

  async markItem(itemId, status) {
    this._busy = true;
    try {
      await this.hass.callWS({ type: "quick_shopping_list/update_item", item_id: itemId, status });
      await this.load();
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
    }
  }

  async deleteItem(itemId) {
    this._busy = true;
    try {
      await this.hass.callWS({ type: "quick_shopping_list/delete_item", item_id: itemId });
      await this.load();
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
    }
  }

  async clearPurchased() {
    const count = this._data?.purchased_items?.length || 0;
    if (!count) return;
    if (!window.confirm(`Clear ${count} purchased item${count === 1 ? "" : "s"}?`)) return;
    this._busy = true;
    try {
      await this.hass.callWS({ type: "quick_shopping_list/clear_purchased" });
      this._showPurchased = false;
      this._error = "";
      await this.load();
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
    }
  }

  setFilter(tag) {
    this._filter = tag;
    if (tag !== "All") this._form = { ...this._form, tag };
  }

  // Grouping is done SERVER-SIDE and arrives in the payload, already in walk
  // order with Unsorted last. This used to be a second implementation here,
  // duplicating tested Python that nothing called - so the version doing the
  // work was the one with no tests. Do not reintroduce it: if grouping needs
  // to change, change group_active_items in coordinator.py.
  groupedActive() {
    const grouped = this._data?.grouped || {};
    return grouped[this._filter] || grouped.All || [];
  }

  activeFiltered() {
    const items = this._data?.active_items || [];
    if (this._filter === "All") return items;
    return items.filter((i) => (i.tags || []).includes(this._filter));
  }

  _onField(field, e) {
    this._form = { ...this._form, [field]: e.target.value };
  }

  _onFieldKeydown(e) {
    if (e.key === "Enter") this.addItem();
  }

  // The picture is display only, inside the row button - tapping anywhere on
  // the row still means "bought it". Managing the picture lives behind the
  // pencil, with the other edits.
  renderThumb(item) {
    if (item.image_url) {
      return html`<img class="item-thumb" src=${item.image_url} alt="" loading="lazy" />`;
    }
    return html`<span class="thumb-empty"><ha-icon icon="mdi:image-outline"></ha-icon></span>`;
  }

  renderPicturePicker(item) {
    const open = this._cands.itemId === item.item_id;
    return html`
      <div class="img-picker">
        <button class="img-btn" ?disabled=${this._busy} @click=${() => this.findPictures(item)}>
          <ha-icon icon="mdi:image-search-outline"></ha-icon>
          ${open ? "Search again" : "Find picture"}
        </button>
        <button class="img-btn" ?disabled=${this._busy} @click=${() =>
          this.renderRoot.querySelector(`#photo-${item.item_id}`)?.click()}>
          <ha-icon icon="mdi:camera-outline"></ha-icon>Take photo
        </button>
        ${item.image_url
          ? html`<button class="img-btn" ?disabled=${this._busy} @click=${() => this.clearPicture(item)}>
              <ha-icon icon="mdi:image-off-outline"></ha-icon>Remove
            </button>`
          : ""}
        <input
          id="photo-${item.item_id}"
          type="file"
          accept="image/*"
          capture="environment"
          hidden
          @change=${(e) => this.uploadPhoto(item, e.target.files?.[0])}
        />
        ${this._cands.loading && open ? html`<span class="img-hint">Searching…</span>` : ""}
        ${open && this._cands.error ? html`<span class="img-hint">${this._cands.error}</span>` : ""}
        ${open && !this._cands.loading && !this._cands.error && !this._cands.list.length
          ? html`<span class="img-hint">Nothing found — take a photo instead.</span>`
          : ""}
      </div>
      ${open && this._cands.list.length
        ? html`<div class="cand-grid">
            ${this._cands.list.map(
              (c) => html`
                <button class="cand" title=${c.label} ?disabled=${this._busy} @click=${() => this.choosePicture(item, c)}>
                  <img src=${c.thumb_url} alt="" loading="lazy" />
                  <span>${c.label}</span>
                </button>
              `
            )}
          </div>`
        : ""}
    `;
  }

  async findPictures(item) {
    this._cands = { itemId: item.item_id, loading: true, list: [], error: "" };
    try {
      const res = await this.hass.callWS({
        type: "quick_shopping_list/image_candidates",
        item_id: item.item_id,
      });
      this._cands = { itemId: item.item_id, loading: false,
                      list: res.candidates || [], error: "" };
    } catch (err) {
      this._cands = { itemId: item.item_id, loading: false, list: [],
                      error: err?.message || String(err) };
    }
  }

  async choosePicture(item, candidate) {
    this._busy = true;
    try {
      await this.hass.callWS({
        type: "quick_shopping_list/set_image",
        item_id: item.item_id,
        image_url: candidate.thumb_url,
        label: candidate.label || "",
      });
      this._cands = { itemId: null, loading: false, list: [], error: "" };
      this._error = "";
      await this.load();
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
    }
  }

  async clearPicture(item) {
    this._busy = true;
    try {
      await this.hass.callWS({ type: "quick_shopping_list/clear_image", item_id: item.item_id });
      this._error = "";
      await this.load();
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
    }
  }

  // The photo goes over HTTP rather than the websocket: base64 in a JSON
  // message would be a third larger for no gain, and `fetch` will take the
  // File object as the body untouched.
  async uploadPhoto(item, file) {
    if (!file) return;
    this._busy = true;
    try {
      const response = await fetch(
        `/api/quick_shopping_list/image?item_id=${encodeURIComponent(item.item_id)}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${this.hass.auth.data.access_token}`,
            "Content-Type": file.type || "image/jpeg",
          },
          body: file,
        }
      );
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.message || `Upload failed (${response.status})`);
      }
      this._cands = { itemId: null, loading: false, list: [], error: "" };
      this._error = "";
      await this.load();
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
    }
  }

  renderItemRow(item, purchased) {
    const tags = item.tags || [];
    const showTagPill = tags.length && this._filter === "All";

    if (purchased) {
      return html`
        <div class="item-row purchased-row">
          <button class="undo-btn" title="Put back" ?disabled=${this._busy} @click=${() => this.markItem(item.item_id, "active")}>
            <ha-icon icon="mdi:undo-variant"></ha-icon>
          </button>
          ${this.renderThumb(item)}
          <div class="item-content struck">
            ${item.quantity ? html`<span class="badge qty-badge">${item.quantity}</span>` : ""}
            <span class="item-name">${item.name}</span>
            ${showTagPill ? html`<span class="badge store-badge">${tags[0]}</span>` : ""}
          </div>
          <button class="del-btn" title="Delete" ?disabled=${this._busy} @click=${() => this.deleteItem(item.item_id)}>
            <ha-icon icon="mdi:trash-can-outline"></ha-icon>
          </button>
        </div>
      `;
    }

    return html`
      <div class="active-wrap">
        <button class="item-row active-row" ?disabled=${this._busy} @click=${() => this.markItem(item.item_id, "purchased")}>
          ${this.renderThumb(item)}
          <div class="item-content">
            ${item.quantity ? html`<span class="badge qty-badge">${item.quantity}</span>` : ""}
            <span class="item-name">${item.name}</span>
            ${showTagPill ? html`<span class="badge store-badge">${tags[0]}</span>` : ""}
          </div>
          <span class="check-icon"><ha-icon icon="mdi:check-circle-outline"></ha-icon></span>
        </button>
        <button
          class="dept-btn"
          title="Not today - snooze for 24 hours"
          ?disabled=${this._busy}
          @click=${() => this.snoozeItem(item.item_id)}
        >
          <ha-icon icon="mdi:alarm-snooze"></ha-icon>
        </button>
        <button
          class="dept-btn"
          title="Edit quantity and department"
          ?disabled=${this._busy}
          @click=${() => (this._editing = this._editing === item.item_id ? null : item.item_id)}
        >
          <ha-icon icon="mdi:pencil-outline"></ha-icon>
        </button>
      </div>
      ${this._editing === item.item_id ? this.renderEditRow(item) : ""}
    `;
  }

  // Still active, only hidden - so it is not struck through. The one action is
  // to bring it back early; buying it means bringing it back first, on purpose.
  renderSnoozedRow(item) {
    const tags = item.tags || [];
    const showTagPill = tags.length && this._filter === "All";
    return html`
      <div class="item-row purchased-row">
        <button class="undo-btn" title="Put back on the list now" ?disabled=${this._busy} @click=${() => this.unsnoozeItem(item.item_id)}>
          <ha-icon icon="mdi:alarm-off"></ha-icon>
        </button>
        ${this.renderThumb(item)}
        <div class="item-content">
          ${item.quantity ? html`<span class="badge qty-badge">${item.quantity}</span>` : ""}
          <span class="item-name">${item.name}</span>
          ${showTagPill ? html`<span class="badge store-badge">${tags[0]}</span>` : ""}
          <span class="badge when-badge">${this._backAt(item.snoozed_until)}</span>
        </div>
      </div>
    `;
  }

  // Inline edit row. Quantity used to be settable only at ADD time and then
  // frozen - the badge was display-only and the sole way to change it was an
  // update_item service call, which is a poor answer for something this
  // ordinary. Department already had a picker here, so quantity joined it.
  renderEditRow(item) {
    const departments = this._data?.departments || [];
    return html`
      <div class="dept-picker">
        <input
          class="qty-edit"
          id="qty-${item.item_id}"
          placeholder="Qty"
          .value=${item.quantity || ""}
          ?disabled=${this._busy}
          @keydown=${(e) => {
            if (e.key === "Enter") this.saveEdit(item);
          }}
        />
        <select
          id="dept-${item.item_id}"
          ?disabled=${this._busy}
          @change=${() => this.saveEdit(item)}
        >
          <option value="" ?selected=${!item.department}>Unsorted</option>
          ${departments.map(
            (d) => html`<option value=${d.slug} ?selected=${d.slug === item.department}>${d.label}</option>`
          )}
        </select>
        <button class="dept-close" ?disabled=${this._busy} @click=${() => this.saveEdit(item)}>
          Save
        </button>
      </div>
      ${this.renderPicturePicker(item)}
    `;
  }

  async saveEdit(item) {
    const root = this.renderRoot;
    const quantity = (root.querySelector(`#qty-${item.item_id}`)?.value || "").trim();
    const department = root.querySelector(`#dept-${item.item_id}`)?.value ?? item.department;
    if (quantity === (item.quantity || "") && department === (item.department || "")) {
      this._editing = null;
      return;
    }
    this._busy = true;
    try {
      await this.hass.callWS({
        type: "quick_shopping_list/update_item",
        item_id: item.item_id,
        quantity,
        department,
      });
      this._editing = null;
      this._error = "";
      await this.load();
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
    }
  }

  // One line per item, however many times it was bought. The rows behind it
  // are NOT merged in storage - see rollup_key in coordinator.py.
  renderPurchasedGroup(g) {
    const when = (g.last_purchased || "").slice(0, 10);
    return html`
      <div class="item-row purchased-row">
        <button
          class="undo-btn"
          title="Put the most recent one back"
          ?disabled=${this._busy}
          @click=${() => this.markItem(g.item_ids[0], "active")}
        >
          <ha-icon icon="mdi:undo-variant"></ha-icon>
        </button>
        ${this.renderThumb(g)}
        <div class="item-content struck">
          <span class="item-name">${g.name}</span>
          ${g.count > 1 ? html`<span class="badge qty-badge">&times;${g.count}</span>` : ""}
          ${when ? html`<span class="badge when-badge">${when}</span>` : ""}
        </div>
        <button
          class="del-btn"
          title=${g.count > 1 ? `Delete all ${g.count}` : "Delete"}
          ?disabled=${this._busy}
          @click=${() => this.deleteGroup(g)}
        >
          <ha-icon icon="mdi:trash-can-outline"></ha-icon>
        </button>
      </div>
    `;
  }

  async deleteGroup(g) {
    if (g.count > 1 &&
        !window.confirm(`Delete all ${g.count} purchases of "${g.name}"?`)) return;
    this._busy = true;
    try {
      for (const id of g.item_ids) {
        await this.hass.callWS({ type: "quick_shopping_list/delete_item", item_id: id });
      }
      this._error = "";
      await this.load();
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
    }
  }

  render() {
    const activeAll = this._data?.active_items || [];
    const purchased = this._data?.purchased_items || [];
    const purchasedGroups = this._data?.purchased_rollup || [];
    const tags = this._data?.available_tags || [];
    const filtered = this.activeFiltered();
    const snoozed = this.snoozedFiltered();

    return html`
      <div class="shell">
        <datalist id="qsl-tags">
          ${tags.map((t) => html`<option value=${t}></option>`)}
        </datalist>

        <div class="topbar-row">
          ${this.renderTopbar("Shopping")}
          <button
            class="nav-btn"
            title=${this._grouped ? "Show as one list" : "Group by department"}
            ?disabled=${this._busy}
            @click=${() => (this._grouped = !this._grouped)}
          >
            <ha-icon icon="mdi:${this._grouped ? "format-list-group" : "format-list-bulleted"}"></ha-icon>
          </button>
          <button class="nav-btn" title="Refresh" ?disabled=${this._busy} @click=${() => this.load()}>
            <ha-icon icon="mdi:refresh"></ha-icon>
          </button>
        </div>

        ${tags.length
          ? html`
              <div class="filter-strip">
                ${["All", ...tags].map((tag) => {
                  const count =
                    tag === "All" ? activeAll.length : activeAll.filter((i) => (i.tags || []).includes(tag)).length;
                  if (tag !== "All" && count === 0) return "";
                  return html`
                    <button
                      class="filter-pill ${this._filter === tag ? "pill-active" : ""}"
                      ?disabled=${this._busy}
                      @click=${() => this.setFilter(tag)}
                    >
                      ${tag}<span class="pill-count">${count}</span>
                    </button>
                  `;
                })}
              </div>
            `
          : ""}

        ${this._error ? html`<div class="error-bar">${this._error}</div>` : ""}

        <div class="add-bar">
          <input
            class="add-input qty-input"
            placeholder="Qty"
            .value=${this._form.quantity}
            ?disabled=${this._busy}
            @input=${(e) => this._onField("quantity", e)}
            @keydown=${(e) => this._onFieldKeydown(e)}
          />
          <input
            class="add-input name-input"
            placeholder="Add item…"
            .value=${this._form.name}
            ?disabled=${this._busy}
            @input=${(e) => this._onField("name", e)}
            @keydown=${(e) => this._onFieldKeydown(e)}
          />
          <input
            class="add-input tag-input"
            placeholder="Store"
            list="qsl-tags"
            autocomplete="off"
            .value=${this._form.tag}
            ?disabled=${this._busy}
            @input=${(e) => this._onField("tag", e)}
            @keydown=${(e) => this._onFieldKeydown(e)}
          />
          <button class="add-btn" ?disabled=${this._busy} @click=${() => this.addItem()}>Add</button>
        </div>

        <div class="active-section">
          ${!filtered.length
            ? html`<div class="empty-state">${snoozed.length
                ? `Nothing for today - ${snoozed.length} snoozed.`
                : this._filter !== "All" ? `No active ${this._filter} items.` : "Your list is clear!"}</div>`
            : this._grouped
            ? html`${this.groupedActive().map(
                (g) => html`
                  <div class="dept-group">
                    <div class="dept-head ${g.department ? "" : "dept-head-unsorted"}">
                      ${g.label}<span class="pill-count">${g.items.length}</span>
                    </div>
                    <div class="item-list">
                      ${g.items.map((i) => this.renderItemRow(i, false))}
                    </div>
                  </div>
                `
              )}`
            : html`<div class="item-list">${filtered.map((i) => this.renderItemRow(i, false))}</div>`}
        </div>

        ${snoozed.length
          ? html`
              <div class="purchased-section">
                <div class="purchased-head">
                  <button class="purchased-toggle" @click=${() => (this._showSnoozed = !this._showSnoozed)}>
                    <ha-icon icon="mdi:${this._showSnoozed ? "chevron-down" : "chevron-right"}"></ha-icon>
                    ${snoozed.length} snoozed
                  </button>
                </div>
                ${this._showSnoozed
                  ? html`<div class="item-list purchased-list">${snoozed.map((i) => this.renderSnoozedRow(i))}</div>`
                  : ""}
              </div>
            `
          : ""}

        ${purchased.length
          ? html`
              <div class="purchased-section">
                <div class="purchased-head">
                  <button class="purchased-toggle" @click=${() => (this._showPurchased = !this._showPurchased)}>
                    <ha-icon icon="mdi:${this._showPurchased ? "chevron-down" : "chevron-right"}"></ha-icon>
                    ${purchasedGroups.length} purchased${purchasedGroups.length !==
                      purchased.length ? html` <span class="pill-count">${purchased.length} buys</span>` : ""}
                  </button>
                  ${this._showPurchased
                    ? html`<button class="clear-btn" ?disabled=${this._busy} @click=${() => this.clearPurchased()}>Clear all</button>`
                    : ""}
                </div>
                ${this._showPurchased
                  ? html`<div class="item-list purchased-list">${purchasedGroups.map((g) => this.renderPurchasedGroup(g))}</div>`
                  : ""}
              </div>
            `
          : ""}
      </div>
    `;
  }
}

customElements.define("quick-shopping-list-panel", QuickShoppingListPanel);
