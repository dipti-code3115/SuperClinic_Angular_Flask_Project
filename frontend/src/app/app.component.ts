import { CommonModule } from '@angular/common';
import { Component, ElementRef, ViewChild, AfterViewChecked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { HttpClient } from '@angular/common/http';

interface ChatMessage {
  role: 'assistant' | 'user';
  text: string;
  time: string;
}

interface Doctor {
  id: number;
  name: string;
  specialty: string;
}

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './app.component.html'
})
export class AppComponent implements AfterViewChecked {
  @ViewChild('messageList') messageList?: ElementRef<HTMLDivElement>;

  private readonly apiUrl = 'http://localhost:5000/api';
  messageText = '';
  sending = false;
  error = '';
  doctors: Doctor[] = [];
  messages: ChatMessage[] = [
    {
      role: 'assistant',
      text: 'Hello and welcome to Super Clinic! I’m your virtual receptionist. I can help you find a doctor, check appointment availability and book a visit.',
      time: this.clock()
    }
  ];

  constructor(private http: HttpClient) {
    this.loadDoctors();
  }

  ngAfterViewChecked(): void {
    const el = this.messageList?.nativeElement;
    if (el) el.scrollTop = el.scrollHeight;
  }

  private clock(): string {
    return new Intl.DateTimeFormat('en-IN', {
      hour: '2-digit', minute: '2-digit', hour12: true
    }).format(new Date());
  }

  loadDoctors(): void {
    this.http.get<Doctor[]>(`${this.apiUrl}/doctors`).subscribe({
      next: (items) => this.doctors = items,
      error: () => this.error = 'Could not load the doctor list. Check Flask and MySQL.'
    });
  }

  sendMessage(): void {
    const text = this.messageText.trim();
    if (!text || this.sending) return;

    this.messages.push({ role: 'user', text, time: this.clock() });
    this.messageText = '';
    this.sending = true;
    this.error = '';

    this.http.post<{reply: string}>(`${this.apiUrl}/chat`, { message: text }, {
      withCredentials: true
    }).subscribe({
      next: (result) => {
        this.messages.push({
          role: 'assistant',
          text: result.reply || 'I’m sorry, I could not prepare a response.',
          time: this.clock()
        });
        this.sending = false;
      },
      error: (err) => {
        this.error = err.error?.error || 'Unable to contact the assistant. Please check the backend.';
        this.sending = false;
      }
    });
  }

  resetChat(): void {
    this.http.post(`${this.apiUrl}/chat/reset`, {}, { withCredentials: true }).subscribe({
      next: () => {
        this.messages = [{
          role: 'assistant',
          text: 'Hello and welcome to Super Clinic! How can I help you today?',
          time: this.clock()
        }];
        this.error = '';
      },
      error: () => this.error = 'Could not reset the chat session.'
    });
  }

  useSuggestion(text: string): void {
    this.messageText = text;
  }

  trackMessage(index: number): number {
    return index;
  }
}
