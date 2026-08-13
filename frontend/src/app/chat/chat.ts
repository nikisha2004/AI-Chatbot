import {
  Component,
  ElementRef,
  ViewChild,
  OnInit,
  ChangeDetectorRef
} from '@angular/core';
import { marked } from 'marked';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';

interface Message {
  sender: 'user' | 'bot';
  text?: string;
  fileName?: string;
  fileType?: string;
}

@Component({
  selector: 'app-chat',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './chat.html',
  styleUrls: ['./chat.css']
})
export class ChatComponent implements OnInit {

  @ViewChild('scrollContainer') private scrollContainer!: ElementRef;

  userInput = '';
  loading = false;
  sidebarVisible = true;

  // ── NEW: staged file (selected but not yet uploaded) ──────────────
  pendingFile: File | null = null;

  chats: Message[][] = [];
  chatTitles: string[] = [];
  sessionIds: string[] = [];
  currentChatIndex = 0;

  constructor(private cdr: ChangeDetectorRef) {}

  toggleSidebar(): void {
    this.sidebarVisible = !this.sidebarVisible;
    this.cdr.detectChanges();
  }

  // Replace your existing formatMessage() method with this one in chat.component.ts

formatMessage(text?: string): string {
  const renderer = new marked.Renderer();

  // Render links as source pills
  renderer.link = ({ href, tokens }) => {
    let domain = href;
    try { domain = new URL(href).hostname.replace('www.', ''); } catch {}
    return `<a href="${href}" target="_blank" class="source-pill">🌐 ${domain}</a>`;
  };

  let html = marked.parse(text || '', { renderer }) as string;

  // Post-process: find any <ul> or <p> that contains ONLY source-pill links
  // and wrap them in a styled .sources-section div
  const parser = new DOMParser();
  const doc = parser.parseFromString(html, 'text/html');

  // Find <p> or <ul>/<ol> blocks whose text content is just links (sources)
  const candidates = doc.querySelectorAll('ul, ol, p');
  candidates.forEach(el => {
    const links = el.querySelectorAll('a.source-pill');
    if (links.length === 0) return;

    // Check that non-link text is minimal (just "Sources:" label or whitespace)
    const textContent = el.textContent?.replace(/sources?:?/i, '').trim() || '';
    const linkText = Array.from(links).map(l => l.textContent).join('');
    const nonLinkText = textContent.replace(linkText, '').trim();

    if (nonLinkText.length < 5) {
      // Build the sources section
      const section = doc.createElement('div');
      section.className = 'sources-section';

      const label = doc.createElement('span');
      label.className = 'sources-label';
      label.textContent = '🔗 Sources';
      section.appendChild(label);

      const pills = doc.createElement('div');
      pills.className = 'sources-pills';
      links.forEach(link => pills.appendChild(link.cloneNode(true)));
      section.appendChild(pills);

      el.replaceWith(section);
    }
  });

  // Also remove any leftover "Sources:" paragraph that's now empty
  doc.querySelectorAll('p').forEach(p => {
    if (/^sources?:?$/i.test(p.textContent?.trim() || '')) p.remove();
  });

  return doc.body.innerHTML;
}

  async ngOnInit(): Promise<void> {
    marked.setOptions({ gfm: true, breaks: true });
    await this.loadSessions();
  }

  async loadSessions(): Promise<void> {
    try {
      const response = await fetch('http://localhost:8000/sessions');
      const data = await response.json();

      if (!data || data.length === 0) {
        await this.newChat();
        return;
      }

      this.sessionIds = data.map((s: any) => s.session_id);
      this.chatTitles = data.map((s: any) => s.title);
      this.chats = this.sessionIds.map(() => []);

      this.cdr.detectChanges();
      await this.openChat(0);
    } catch (error) {
      console.error('Error loading sessions:', error);
    }
  }

  get threadId(): string | null {
    return this.sessionIds[this.currentChatIndex] || null;
  }

  get messages(): Message[] {
    return this.chats[this.currentChatIndex] || [];
  }

  async newChat(): Promise<void> {
    const response = await fetch('http://localhost:8000/create-session', { method: 'POST' });
    const data = await response.json();

    this.sessionIds.push(data.session_id);
    this.chatTitles.push('New Chat');
    this.chats.push([]);
    this.currentChatIndex = this.sessionIds.length - 1;

    this.cdr.detectChanges();
    this.scrollToBottom();
  }

  async openChat(index: number): Promise<void> {
    this.currentChatIndex = index;
    const sessionId = this.sessionIds[index];
    if (!sessionId) return;

    try {
      const response = await fetch(`http://localhost:8000/history/${sessionId}`);
      const data = await response.json();
      this.chats[index] = data.messages || [];

      this.cdr.detectChanges();
      this.scrollToBottom();
    } catch (error) {
      console.error('Error loading chat:', error);
    }
  }

  async renameChat(index: number): Promise<void> {
    const newTitle = prompt('Enter new chat name:');
    if (!newTitle) return;

    const sessionId = this.sessionIds[index];
    const formData = new FormData();
    formData.append('title', newTitle);

    await fetch(`http://localhost:8000/sessions/${sessionId}`, { method: 'PUT', body: formData });

    this.chatTitles[index] = newTitle;
    this.cdr.detectChanges();
  }

  async deleteChat(index: number): Promise<void> {
    if (!confirm('Delete this chat?')) return;

    const sessionId = this.sessionIds[index];
    await fetch(`http://localhost:8000/sessions/${sessionId}`, { method: 'DELETE' });

    this.sessionIds.splice(index, 1);
    this.chatTitles.splice(index, 1);
    this.chats.splice(index, 1);

    if (this.sessionIds.length === 0) {
      await this.newChat();
    } else {
      this.currentChatIndex = 0;
      await this.openChat(0);
    }

    this.cdr.detectChanges();
  }

  /* =========================
     AUTO-NAME
  ========================= */
  async autoNameChat(index: number, firstMessage: string): Promise<void> {
    if (this.chatTitles[index] !== 'New Chat') return;

    try {
      const sessionId = this.sessionIds[index];
      const formData = new FormData();
      formData.append('message', firstMessage);

      const response = await fetch(
        `http://localhost:8000/auto-name/${sessionId}`,
        { method: 'POST', body: formData }
      );

      const data = await response.json();

      if (data.title) {
        this.chatTitles[index] = data.title;
        this.cdr.detectChanges();
      }
    } catch (error) {
      console.error('Auto-name failed:', error);
      this.chatTitles[index] = firstMessage.length > 28
        ? firstMessage.substring(0, 28).trim() + '...'
        : firstMessage.trim();
      this.cdr.detectChanges();
    }
  }

  /* =========================
     STAGE FILE
     Selecting a file no longer uploads immediately —
     it just stores the File object until send() is called.
  ========================= */
  stageFile(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (input.files && input.files[0]) {
      this.pendingFile = input.files[0];
      input.value = ''; // reset so the same file can be re-selected if needed
      this.cdr.detectChanges();
    }
  }

  /* Remove the staged attachment before sending */
  removePendingFile(): void {
    this.pendingFile = null;
    this.cdr.detectChanges();
  }

  /* Human-readable file size for the attachment chip */
  getFileSize(file: File): string {
    const kb = file.size / 1024;
    if (kb < 1024) return `${Math.round(kb)} KB`;
    return `${(kb / 1024).toFixed(1)} MB`;
  }

  /* =========================
     SEND
     Uploads the staged file first (if any), then sends
     the chat message. File + text appear as a single
     combined bubble in the UI.
  ========================= */
  async send(): Promise<void> {
    const text = this.userInput.trim();
    const file = this.pendingFile;

    if (!text && !file) return;
    if (!this.threadId || this.loading) return;

    this.loading = true;
    this.userInput = '';
    this.pendingFile = null;

    const chatIndex = this.currentChatIndex;
    const isFirstMessage = this.chats[chatIndex].filter(m => m.sender === 'user').length === 0;

    // ── Show user message in UI immediately ──────────────────────
    if (file && text) {
      // Combo: file chip + text in one bubble
      this.messages.push({
        sender: 'user',
        fileName: file.name,
        fileType: file.name.split('.').pop() || 'file',
        text,
      });
    } else if (file) {
      // File only (no message typed)
      this.messages.push({
        sender: 'user',
        fileName: file.name,
        fileType: file.name.split('.').pop() || 'file',
      });
    } else {
      // Text only
      this.messages.push({ sender: 'user', text });
    }

    // Typing indicator placeholder
    this.messages.push({ sender: 'bot', text: '' });
    const botIndex = this.messages.length - 1;

    this.cdr.detectChanges();
    this.scrollToBottom();

    // Auto-name session from first user message
    if (isFirstMessage) {
      this.autoNameChat(chatIndex, text || file!.name);
    }

    try {
      // 1. Upload file if staged
      if (file) {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('session_id', this.threadId!);
        await fetch('http://localhost:8000/upload', { method: 'POST', body: formData });
      }

      // 2. Send chat message (fall back to a default prompt if no text)
      const messageToSend = text || `I've uploaded "${file!.name}". Please summarize it.`;

      const response = await fetch('http://localhost:8000/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: messageToSend, thread_id: this.threadId })
      });

      if (!response.body) throw new Error('Streaming not supported');

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let botText = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        botText += decoder.decode(value, { stream: true });
        this.chats[this.currentChatIndex][botIndex].text = botText;

        this.cdr.detectChanges();
        this.scrollToBottom();
      }

    } catch (error) {
      console.error(error);
      this.chats[this.currentChatIndex][botIndex].text = '❌ Error getting response.';
    }

    this.loading = false;
    this.cdr.detectChanges();
  }

  
  handleKeydown(event: KeyboardEvent): void {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      this.send();
    }
  }

  scrollToBottom(): void {
    requestAnimationFrame(() => {
      if (this.scrollContainer?.nativeElement) {
        this.scrollContainer.nativeElement.scrollTo({
          top: this.scrollContainer.nativeElement.scrollHeight,
          behavior: 'smooth'
        });
      }
    });
  }
}