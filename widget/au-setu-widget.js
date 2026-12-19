(function () {
  "use strict";

  class AUSetuAssistant extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this.history = [];
      this.isOpen = false;
      this.isRecording = false;
      this.selectedLang = "auto";
      this._mediaRecorder = null;
      this.apiBase = this.getAttribute("api-base") ?? (window.AU_SETU_API || "");
      this.brandColor = this.getAttribute("brand-color") || "#521E63";
      this.accentColor = this.getAttribute("accent-color") || "#E2501A";
      this.position = this.getAttribute("position") || "bottom-right";
    }

    connectedCallback() {
      this.render();
      this.bindEvents();
    }

    render() {
      const sideRule = this.position === "bottom-left" ? "left: 20px;" : "right: 20px;";
      const style = `
        :host { all: initial; font-family: "Segoe UI", system-ui, -apple-system, sans-serif; position: fixed; bottom: 20px; ${sideRule} z-index: 999999; color: #0f172a; }
        * { box-sizing: border-box; }
        button:focus-visible, input:focus-visible, select:focus-visible, a:focus-visible { outline: 2.5px solid ${this.accentColor}; outline-offset: 2px; }
        .fab {
          background: linear-gradient(135deg, ${this.brandColor}, #722b87); color: #fff; border: 2px solid ${this.accentColor};
          border-radius: 999px; padding: 12px 20px; font-weight: 700; font-size: 14px;
          cursor: pointer; box-shadow: 0 10px 26px rgba(82, 30, 99, 0.35); display: flex; align-items: center; gap: 8px;
          transition: transform 0.15s ease;
        }
        .fab:hover { transform: translateY(-2px); }
        .panel {
          display: none; width: min(410px, calc(100vw - 24px)); height: min(590px, calc(100vh - 90px)); background: #ffffff;
          border: 1px solid #cbd5e1; border-radius: 16px; overflow: hidden; flex-direction: column;
          box-shadow: 0 24px 48px rgba(15, 23, 42, 0.25); margin-bottom: 12px;
        }
        .panel.open { display: flex; }
        .header {
          background: linear-gradient(135deg, ${this.brandColor}, #3d144b); color: #fff; padding: 12px 14px; display: flex;
          justify-content: space-between; align-items: center; border-bottom: 3px solid ${this.accentColor};
        }
        .title { font-weight: 700; font-size: 14.5px; letter-spacing: 0.2px; }
        .sub { font-size: 11px; color: #f3e8ff; margin-top: 2px; opacity: 0.92; }
        .hdr-actions { display: flex; align-items: center; gap: 6px; }
        .lang-sel {
          background: rgba(255,255,255,0.16); color: #fff; border: 1px solid rgba(255,255,255,0.3);
          border-radius: 6px; font-size: 11px; padding: 3px 6px; cursor: pointer;
        }
        .lang-sel option { color: #0f172a; background: #fff; }
        .icon-btn {
          background: rgba(255,255,255,0.15); color: #fff; border: none; border-radius: 6px;
          padding: 4px 8px; cursor: pointer; font-size: 12px; font-weight: 600;
        }
        .icon-btn:hover { background: rgba(255,255,255,0.28); }
        .msgs { flex: 1; overflow-y: auto; padding: 14px; background: #f8fafc; display: flex; flex-direction: column; gap: 11px; }
        .bubble { padding: 11px 13px; border-radius: 13px; font-size: 13.2px; line-height: 1.48; max-width: 92%; word-wrap: break-word; }
        .user { align-self: flex-end; background: ${this.brandColor}; color: #fff; border-bottom-right-radius: 3px; }
        .bot { align-self: flex-start; background: #fff; color: #1e293b; border: 1px solid #e2e8f0; border-bottom-left-radius: 3px; box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04); }
        .bot p { margin: 0 0 6px 0; }
        .bot p:last-child { margin-bottom: 0; }
        .bot ul { margin: 4px 0 6px 0; padding-left: 16px; }
        .bot li { margin-bottom: 4px; }
        .bot blockquote { margin: 6px 0 0 0; padding: 6px 8px; background: #fff7ed; border-left: 3px solid ${this.accentColor}; font-size: 11.8px; color: #7c2d12; border-radius: 4px; }
        .bot .status-txt { font-size: 11.5px; color: #64748b; font-style: italic; }
        .chips { display: flex; flex-wrap: wrap; gap: 6px; padding: 7px 12px; background: #fff; border-top: 1px solid #e2e8f0; }
        .chip {
          font-size: 11px; background: #fff7ed; color: #9a3412; border: 1px solid #fed7aa;
          border-radius: 999px; padding: 4px 10px; cursor: pointer; transition: background 0.12s;
        }
        .chip:hover { background: #ffedd5; }
        .cites { margin-top: 8px; padding-top: 7px; border-top: 1px dashed #e2e8f0; display: flex; flex-wrap: wrap; gap: 5px; }
        .cite-link {
          font-size: 11px; color: #1d4ed8; background: #eff6ff; border: 1px solid #bfdbfe;
          border-radius: 6px; padding: 3px 7px; text-decoration: none; font-weight: 500;
        }
        .cite-link:hover { background: #dbeafe; }
        .esc { margin-top: 8px; font-size: 11.5px; color: #0f766e; background: #f0fdfa; border: 1px solid #99f6e4; padding: 7px 9px; border-radius: 8px; }
        .meta { margin-top: 6px; font-size: 10.5px; color: #64748b; display: flex; justify-content: space-between; align-items: center; gap: 6px; }
        .listen-btn { font-size: 10.5px; border: 1px solid #cbd5e1; background: #f8fafc; color: #334155; border-radius: 5px; cursor: pointer; padding: 2px 7px; }
        .input-bar { display: flex; gap: 6px; padding: 10px 12px; background: #fff; border-top: 1px solid #e2e8f0; }
        input {
          flex: 1; border: 1px solid #cbd5e1; border-radius: 10px; padding: 9px 11px; font-size: 13px; outline: none;
        }
        input:focus { border-color: ${this.brandColor}; }
        .btn {
          background: ${this.brandColor}; color: #fff; border: none; border-radius: 10px;
          padding: 8px 13px; font-weight: 600; font-size: 12.5px; cursor: pointer;
        }
        .mic { background: #f1f5f9; color: #0f172a; border: 1px solid #cbd5e1; }
        .mic.recording { background: #dc2626; color: #fff; border-color: #991b1b; }
      `;

      this.shadowRoot.innerHTML = `
        <style>${style}</style>
        <div class="panel" id="panel" role="dialog" aria-modal="false" aria-label="AU-Setu Conversational Search">
          <div class="header">
            <div>
              <div class="title">AU-Setu AI Assistant</div>
              <div class="sub">Official au.bank.in • Info Only</div>
            </div>
            <div class="hdr-actions">
              <select class="lang-sel" id="langSel" aria-label="Response Language">
                <option value="auto">Auto Lang</option>
                <option value="en">English</option>
                <option value="hinglish">Hinglish</option>
                <option value="hi">हिंदी</option>
                <option value="mr">मराठी</option>
                <option value="gu">ગુજરાતી</option>
                <option value="ta">தமிழ்</option>
                <option value="bn">বাংলা</option>
              </select>
              <button class="icon-btn" id="resetBtn" title="New Conversation" aria-label="Reset Chat">↺</button>
              <button class="icon-btn" id="closeBtn" title="Close" aria-label="Close Assistant">✕</button>
            </div>
          </div>
          <div class="msgs" id="msgs" aria-live="polite">
            <div class="bubble bot">
              <p><strong>Namaste!</strong> Welcome to AU Bank AI Search.</p>
              <p>Ask me in <strong>English, हिंदी, or Hinglish</strong> about Fixed Deposit rates, Credit Card fees (Zenith+, LIT), Zero Balance Savings, Video KYC, or Branches.</p>
            </div>
          </div>
          <div class="chips" id="chips" aria-label="Suggested banking questions">
            <button class="chip" type="button" data-q="Zenith+ aur LIT card mein cash withdrawal fee kitna hai?">Zenith+ vs LIT Fee</button>
            <button class="chip" type="button" data-q="What is the highest Fixed Deposit interest rate for senior citizens?">Senior Citizen FD</button>
            <button class="chip" type="button" data-q="बचत खाता ब्याज दर क्या है?">बचत खाता ब्याज (HI)</button>
            <button class="chip" type="button" data-q="Documents required to open Digital Savings Account?">Video KYC Docs</button>
          </div>
          <form class="input-bar" id="form">
            <input id="inp" type="text" aria-label="Ask AU Bank search question" placeholder="Ask in English, हिंदी, or Hinglish..." autocomplete="off" />
            <button type="button" class="btn mic" id="micBtn" aria-label="Toggle Voice Input" title="Voice Input">🎙</button>
            <button type="submit" class="btn">Send</button>
          </form>
        </div>
        <button class="fab" id="fab" aria-expanded="false" aria-controls="panel">💬 AU-Setu Search</button>
      `;
    }

    bindEvents() {
      const $ = (id) => this.shadowRoot.getElementById(id);
      const togglePanel = (open) => {
        this.isOpen = open;
        $("panel").classList.toggle("open", this.isOpen);
        $("fab").setAttribute("aria-expanded", String(this.isOpen));
        if (this.isOpen) setTimeout(() => $("inp").focus(), 30);
        else $("fab").focus();
      };

      $("fab").addEventListener("click", () => togglePanel(!this.isOpen));
      $("closeBtn").addEventListener("click", () => togglePanel(false));
      $("resetBtn").addEventListener("click", () => {
        this.history = [];
        $("msgs").innerHTML = `<div class="bubble bot"><p>Started a fresh chat! Ask me anything from <strong>au.bank.in</strong> in English, हिंदी, or Hinglish.</p></div>`;
      });
      $("langSel").addEventListener("change", (e) => {
        this.selectedLang = e.target.value;
      });
      this.shadowRoot.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && this.isOpen) togglePanel(false);
      });
      this._bindChipButtons();
      $("form").addEventListener("submit", (e) => {
        e.preventDefault();
        const val = $("inp").value.trim();
        if (val) {
          $("inp").value = "";
          this.sendQuery(val);
        }
      });
      $("micBtn").addEventListener("click", () => this.startVoice());
    }

    _bindChipButtons() {
      this.shadowRoot.querySelectorAll(".chip").forEach((btn) => {
        btn.addEventListener("click", () => this.sendQuery(btn.getAttribute("data-q")));
      });
    }

    _setFollowUpChips(followUps) {
      if (!Array.isArray(followUps) || !followUps.length) return;
      const box = this.shadowRoot.getElementById("chips");
      box.innerHTML = "";
      followUps.slice(0, 3).forEach((q) => {
        const b = document.createElement("button");
        b.className = "chip";
        b.type = "button";
        b.setAttribute("data-q", q);
        b.textContent = q.length > 42 ? q.slice(0, 39) + "..." : q;
        box.appendChild(b);
      });
      this._bindChipButtons();
    }

    _appendInlineMarkdown(parent, text) {
      const regex = /\*\*(.+?)\*\*/g;
      let last = 0;
      let m;
      while ((m = regex.exec(text)) !== null) {
        if (m.index > last) parent.appendChild(document.createTextNode(text.slice(last, m.index)));
        const strong = document.createElement("strong");
        strong.textContent = m[1];
        parent.appendChild(strong);
        last = regex.lastIndex;
      }
      if (last < text.length) parent.appendChild(document.createTextNode(text.slice(last)));
    }

    _renderSafeMarkdown(container, mdText) {
      container.innerHTML = "";
      const lines = (mdText || "").split("\n");
      let ul = null;
      const flushList = () => {
        if (ul) {
          container.appendChild(ul);
          ul = null;
        }
      };

      for (const rawLine of lines) {
        const line = rawLine.trim();
        if (!line) {
          flushList();
          continue;
        }
        if (line.startsWith("- ") || line.startsWith("• ")) {
          if (!ul) ul = document.createElement("ul");
          const li = document.createElement("li");
          this._appendInlineMarkdown(li, line.slice(2));
          ul.appendChild(li);
        } else if (line.startsWith("> ")) {
          flushList();
          const bq = document.createElement("blockquote");
          this._appendInlineMarkdown(bq, line.slice(2));
          container.appendChild(bq);
        } else {
          flushList();
          const p = document.createElement("p");
          const clean = line.startsWith("_") && line.endsWith("_") ? line.slice(1, -1) : line;
          this._appendInlineMarkdown(p, clean);
          container.appendChild(p);
        }
      }
      flushList();
    }

    async startVoice() {
      const micBtn = this.shadowRoot.getElementById("micBtn");
      if (this.isRecording && this._mediaRecorder) {
        this._mediaRecorder.stop();
        return;
      }
      const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (Rec) {
        const rec = new Rec();
        const bcp = { hi: "hi-IN", mr: "mr-IN", gu: "gu-IN", ta: "ta-IN", bn: "bn-IN" };
        rec.lang = bcp[this.selectedLang] || "en-IN";
        micBtn.classList.add("recording");
        micBtn.textContent = "Listening";
        rec.onresult = (ev) => {
          const text = ev.results[0][0].transcript;
          this.sendQuery(text, true);
        };
        rec.onend = () => {
          micBtn.classList.remove("recording");
          micBtn.textContent = "🎙";
        };
        rec.start();
        return;
      }

      if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder) {
        try {
          const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
          const chunks = [];
          const recorder = new MediaRecorder(stream);
          this._mediaRecorder = recorder;
          this.isRecording = true;
          micBtn.classList.add("recording");
          micBtn.textContent = "Stop";
          recorder.ondataavailable = (e) => { if (e.data.size > 0) chunks.push(e.data); };
          recorder.onstop = async () => {
            this.isRecording = false;
            micBtn.classList.remove("recording");
            micBtn.textContent = "🎙";
            stream.getTracks().forEach((t) => t.stop());
            const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
            const reader = new FileReader();
            reader.onloadend = () => this.sendAudioClip(reader.result, blob.type);
            reader.readAsDataURL(blob);
          };
          recorder.start();
          return;
        } catch (err) {}
      }
      this.appendBot({ answer: "Microphone is unavailable here — please type your query in English, हिंदी, or Hinglish.", route: "info" });
    }

    async sendAudioClip(dataUrl, mimeType) {
      this.appendUser("[Voice Audio Clip]");
      try {
        const langArg = this.selectedLang === "auto" ? null : this.selectedLang;
        const res = await fetch(`${this.apiBase}/v1/voice`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ audio_base64: dataUrl, mime_type: mimeType || "audio/webm", history: this.history, language: langArg }),
        });
        const data = await res.json();
        if (!res.ok) {
          this.appendBot({ answer: "Audio upload requires GROQ_API_KEY, or use Chrome Web Speech API / typing.", route: "info" });
          return;
        }
        this.history.push({ role: "user", content: data.transcript || "[voice]" });
        this.history.push({ role: "assistant", content: data.answer || "" });
        this.appendBot(data, true);
      } catch (err) {
        this.appendBot({ answer: "Could not upload voice clip to AU-Setu API.", route: "error" });
      }
    }

    async sendQuery(query, isVoice = false) {
      this.appendUser(query);
      const langArg = this.selectedLang === "auto" ? null : this.selectedLang;
      if (isVoice) {
        return this._sendJsonFallback("/v1/voice", { transcript: query, history: this.history, language: langArg }, query, true);
      }

      const msgs = this.shadowRoot.getElementById("msgs");
      const bubble = document.createElement("div");
      bubble.className = "bubble bot";
      const statusEl = document.createElement("div");
      statusEl.className = "status-txt";
      statusEl.textContent = "Searching official AU Bank sources...";
      const bodyEl = document.createElement("div");
      bubble.appendChild(statusEl);
      bubble.appendChild(bodyEl);
      msgs.appendChild(bubble);
      msgs.scrollTop = msgs.scrollHeight;

      try {
        const res = await fetch(`${this.apiBase}/v1/chat/stream`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: query, history: this.history, language: langArg }),
        });
        const ctype = (res.headers.get("content-type") || "").toLowerCase();
        if (!res.ok || !res.body || !ctype.includes("text/event-stream")) {
          bubble.remove();
          return this._sendJsonFallback("/v1/chat", { query: query, history: this.history, language: langArg }, query, false);
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";
        let streamedText = "";
        let finalPayload = null;

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const frames = buffer.split("\n\n");
          buffer = frames.pop() || "";

          for (const frame of frames) {
            let evType = "message";
            let dataLine = "";
            for (const line of frame.split("\n")) {
              if (line.startsWith("event:")) evType = line.slice(6).trim();
              else if (line.startsWith("data:")) dataLine += line.slice(5).trim();
            }
            if (!dataLine) continue;
            const parsed = JSON.parse(dataLine);
            if (evType === "status") {
              statusEl.textContent = parsed.label || "Searching...";
            } else if (evType === "token") {
              streamedText += parsed.text || "";
              this._renderSafeMarkdown(bodyEl, streamedText);
              msgs.scrollTop = msgs.scrollHeight;
            } else if (evType === "done") {
              finalPayload = parsed;
            }
          }
        }

        if (finalPayload) {
          bubble.remove();
          this.history.push({ role: "user", content: query });
          this.history.push({ role: "assistant", content: finalPayload.answer || streamedText });
          this.appendBot(finalPayload, false);
        }
      } catch (err) {
        bubble.remove();
        return this._sendJsonFallback("/v1/chat", { query: query, history: this.history, language: langArg }, query, false);
      }
    }

    async _sendJsonFallback(endpoint, payload, query, speakOut = false) {
      try {
        const res = await fetch(`${this.apiBase}${endpoint}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        this.history.push({ role: "user", content: query });
        this.history.push({ role: "assistant", content: data.answer || "" });
        this.appendBot(data, speakOut);
      } catch (err) {
        this.appendBot({ answer: "Could not reach AU-Setu API. Please check the server or call 1800 1200 1200.", route: "error" });
      }
    }

    appendUser(text) {
      const div = document.createElement("div");
      div.className = "bubble user";
      div.textContent = text;
      const msgs = this.shadowRoot.getElementById("msgs");
      msgs.appendChild(div);
      msgs.scrollTop = msgs.scrollHeight;
    }

    appendBot(data, speakOut = false) {
      const div = document.createElement("div");
      div.className = "bubble bot";
      const body = document.createElement("div");
      this._renderSafeMarkdown(body, data.answer || "");
      div.appendChild(body);

      if (Array.isArray(data.citations) && data.citations.length) {
        const cites = document.createElement("div");
        cites.className = "cites";
        data.citations.forEach((c) => {
          const a = document.createElement("a");
          a.className = "cite-link";
          a.href = c.url;
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.textContent = `[${c.id}] ${c.title.slice(0, 34)}${c.effective_date ? " • " + c.effective_date : ""}`;
          cites.appendChild(a);
        });
        div.appendChild(cites);
      }

      if (Array.isArray(data.escalation_options) && data.escalation_options.length && data.route !== "grounded_answer") {
        const esc = document.createElement("div");
        esc.className = "esc";
        esc.textContent = "Official Support: " + data.escalation_options.map((e) => `${e.label} (${e.detail})`).join(" • ");
        div.appendChild(esc);
      }

      if (data.answer && data.route !== "info" && data.route !== "error") {
        const meta = document.createElement("div");
        meta.className = "meta";
        const badge = document.createElement("span");
        const langNames = { hi: "हिंदी", mr: "मराठी", gu: "ગુજરાતી", ta: "தமிழ்", bn: "বাংলা", hinglish: "Hinglish", en: "English" };
        const bcp = { hi: "hi-IN", mr: "mr-IN", gu: "gu-IN", ta: "ta-IN", bn: "bn-IN" };
        const langLabel = langNames[data.language] || "English";
        const fPct = Math.round(((data.faithfulness_score ?? 1.0)) * 100);
        const faithText = data.route === "grounded_answer" ? `${fPct}% Grounded` : data.route;
        badge.textContent = `✓ ${faithText} • ${langLabel}${data.cache_hit && data.cache_hit !== "none" ? " • Instant" : ""}`;
        meta.appendChild(badge);
        if ("speechSynthesis" in window) {
          const spk = document.createElement("button");
          spk.type = "button";
          spk.className = "listen-btn";
          spk.textContent = "🔊 Listen";
          spk.addEventListener("click", () => {
            window.speechSynthesis.cancel();
            const cleanSpeech = (data.answer || "").replace(/[*_`>#]/g, "").replace(/\[\d+\]/g, "");
            const u = new SpeechSynthesisUtterance(cleanSpeech);
            u.lang = bcp[data.language] || "en-IN";
            window.speechSynthesis.speak(u);
          });
          meta.appendChild(spk);
        }
        div.appendChild(meta);
      }

      if (Array.isArray(data.follow_ups) && data.follow_ups.length) {
        this._setFollowUpChips(data.follow_ups);
      }

      if (speakOut && "speechSynthesis" in window && data.answer) {
        try {
          window.speechSynthesis.cancel();
          const bcp = { hi: "hi-IN", mr: "mr-IN", gu: "gu-IN", ta: "ta-IN", bn: "bn-IN" };
          const u = new SpeechSynthesisUtterance(data.answer.replace(/[*_`>#]/g, "").replace(/\[\d+\]/g, ""));
          u.lang = bcp[data.language] || "en-IN";
          window.speechSynthesis.speak(u);
        } catch (e) {}
      }

      const msgs = this.shadowRoot.getElementById("msgs");
      msgs.appendChild(div);
      msgs.scrollTop = msgs.scrollHeight;
    }
  }

  if (!customElements.get("au-setu-assistant")) {
    customElements.define("au-setu-assistant", AUSetuAssistant);
  }

  const scriptEl = document.currentScript;
  if (scriptEl && scriptEl.getAttribute("data-auto-mount") !== "false") {
    window.addEventListener("DOMContentLoaded", () => {
      if (!document.querySelector("au-setu-assistant")) {
        const el = document.createElement("au-setu-assistant");
        if (scriptEl.getAttribute("data-api") !== null) el.setAttribute("api-base", scriptEl.getAttribute("data-api"));
        if (scriptEl.getAttribute("data-position")) el.setAttribute("position", scriptEl.getAttribute("data-position"));
        if (scriptEl.getAttribute("data-brand-color")) el.setAttribute("brand-color", scriptEl.getAttribute("data-brand-color"));
        if (scriptEl.getAttribute("data-accent-color")) el.setAttribute("accent-color", scriptEl.getAttribute("data-accent-color"));
        document.body.appendChild(el);
      }
    });
  }
})();
