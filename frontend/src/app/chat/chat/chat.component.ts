import { Component, OnInit, ViewChild, ElementRef } from '@angular/core';
import { ApiService } from '../../shared/api.service';
import { AudioService } from '../../shared/audio.service';
import { AuthService } from '../../auth/auth.service';

interface ChatMessage {
  text: string;
  isUser: boolean;
  imageUrl?: string;
}

@Component({
  selector: 'app-chat',
  templateUrl: './chat.component.html',
  styleUrls: ['./chat.component.css']
})
export class ChatComponent implements OnInit {
  @ViewChild('chatContainer') chatContainer!: ElementRef;
  @ViewChild('videoElement') videoElement!: ElementRef<HTMLVideoElement>;
  @ViewChild('canvasElement') canvasElement!: ElementRef<HTMLCanvasElement>;

  messages: ChatMessage[] = [];
  isRecording = false;
  cameraOpen = false;
  currentImageBase64: string | null = null;
  currentCnnResult: any = null;
  previewUrl: string | null = null;
  username = '';

  constructor(
    private api: ApiService,
    private audioService: AudioService,
    private auth: AuthService
  ) {}

  ngOnInit(): void {
    this.username = this.auth.getUsername() || '';
    this.messages.push({
      text: `أهلاً بيك ${this.username}! خوذ تصويرة للورقة المريضة وبعد اسألني شنوة تحب.`,
      isUser: false
    });
  }

  // --- Voice ---
  async toggleRecording(): Promise<void> {
    if (!this.isRecording) {
      try {
        await this.audioService.startRecording();
        this.isRecording = true;
      } catch {
        alert('لازم تعطي الصلاحية للمايكروفون باش تنجم تتكلم.');
      }
    } else {
      this.isRecording = false;
      const base64Audio = await this.audioService.stopRecording();
      this.processVoice(base64Audio);
    }
  }

  private async processVoice(base64Audio: string): Promise<void> {
    const imageToSend = this.currentImageBase64;
    const cnnToSend = this.currentCnnResult;
    const imgUrl = this.previewUrl;
    this.clearImage();

    this.addMessage('جارٍ التعرف على الصوت...', true, imgUrl || undefined);

    // 1. Transcribe
    this.api.transcribe(base64Audio).subscribe({
      next: (transRes) => {
        const text = transRes.text;
        if (!text) return;
        this.messages[this.messages.length - 1].text = text;

        // 2. Ask
        this.api.ask(text, imageToSend, cnnToSend).subscribe({
          next: (askRes) => {
            this.addMessage(askRes.answer, false);
            if (askRes.source) this.addMessage(`المصدر: ${askRes.source}`, false);

            // 3. Speak
            this.api.speak(askRes.answer).subscribe(blob => {
              this.audioService.playAudio(blob);
            });
          }
        });
      }
    });
  }

  // --- Camera ---
  openCamera(): void {
    this.cameraOpen = true;
    setTimeout(() => {
      navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
        .then(stream => {
          this.videoElement.nativeElement.srcObject = stream;
        })
        .catch(() => alert('لازم تعطي الصلاحية للكاميرا.'));
    }, 100);
  }

  closeCamera(): void {
    const video = this.videoElement?.nativeElement;
    if (video?.srcObject) {
      (video.srcObject as MediaStream).getTracks().forEach(t => t.stop());
    }
    this.cameraOpen = false;
  }

  capturePhoto(): void {
    const video = this.videoElement.nativeElement;
    const canvas = this.canvasElement.nativeElement;
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext('2d')!.drawImage(video, 0, 0);
    const base64 = canvas.toDataURL('image/jpeg').split(',')[1];
    this.closeCamera();
    this.setImage(base64, `data:image/jpeg;base64,${base64}`);
  }

  // --- File Upload ---
  onFileSelected(event: Event): void {
    const file = (event.target as HTMLInputElement).files?.[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = (e) => {
      const result = e.target?.result as string;
      const base64 = result.split(',')[1];
      this.setImage(base64, result);
    };
    reader.readAsDataURL(file);

    // Reset input
    (event.target as HTMLInputElement).value = '';
  }

  private setImage(base64: string, previewUrl: string): void {
    this.currentImageBase64 = base64;
    this.previewUrl = previewUrl;
    this.api.classify(base64).subscribe({
      next: (res) => { this.currentCnnResult = res; },
      error: () => {}
    });
  }

  // --- Send Image Only ---
  sendImage(): void {
    if (!this.currentImageBase64) return;

    const imageToSend = this.currentImageBase64;
    const cnnToSend = this.currentCnnResult;
    const imgUrl = this.previewUrl;
    this.clearImage();

    this.addMessage('جارٍ تحليل الصورة...', true, imgUrl || undefined);

    this.api.ask('شنوة هاذي المرض اللي في التصويرة؟', imageToSend, cnnToSend).subscribe({
      next: (askRes) => {
        this.addMessage(askRes.answer, false);
        if (askRes.source) this.addMessage(`المصدر: ${askRes.source}`, false);
        this.api.speak(askRes.answer).subscribe(blob => {
          this.audioService.playAudio(blob);
        });
      },
      error: () => this.addMessage('المعذرة، ما نجمتش نحلل التصويرة توا.', false)
    });
  }

  clearImage(): void {
    this.currentImageBase64 = null;
    this.currentCnnResult = null;
    this.previewUrl = null;
  }

  logout(): void {
    this.auth.logout();
  }

  private addMessage(text: string, isUser: boolean, imageUrl?: string): void {
    this.messages.push({ text, isUser, imageUrl });
    setTimeout(() => this.scrollToBottom(), 50);
  }

  private scrollToBottom(): void {
    if (this.chatContainer) {
      this.chatContainer.nativeElement.scrollTop = this.chatContainer.nativeElement.scrollHeight;
    }
  }
}
