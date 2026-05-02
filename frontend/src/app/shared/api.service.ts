import { Injectable } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { Observable } from 'rxjs';

@Injectable({
  providedIn: 'root'
})
export class ApiService {
  private baseUrl = window.location.origin;

  constructor(private http: HttpClient) {}

  classify(imageBase64: string): Observable<any> {
    return this.http.post(`${this.baseUrl}/classify`, { image: imageBase64 });
  }

  transcribe(audioBase64: string): Observable<any> {
    return this.http.post(`${this.baseUrl}/transcribe`, { audio: audioBase64 });
  }

  ask(question: string, image?: string | null, cnnResult?: any): Observable<any> {
    return this.http.post(`${this.baseUrl}/ask`, {
      question,
      image: image || null,
      cnn_result: cnnResult || null
    });
  }

  speak(text: string): Observable<Blob> {
    return this.http.post(`${this.baseUrl}/speak`, { text }, { responseType: 'blob' });
  }

  register(username: string, password: string): Observable<any> {
    return this.http.post(`${this.baseUrl}/api/register`, { username, password });
  }

  login(username: string, password: string): Observable<any> {
    return this.http.post(`${this.baseUrl}/api/login`, { username, password });
  }
}
