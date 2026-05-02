import { Component } from '@angular/core';
import { Router } from '@angular/router';
import { ApiService } from '../../shared/api.service';
import { AuthService } from '../auth.service';

@Component({
  selector: 'app-login',
  templateUrl: './login.component.html',
  styleUrls: ['./login.component.css']
})
export class LoginComponent {
  username = '';
  password = '';
  isRegister = false;
  errorMessage = '';
  loading = false;

  constructor(
    private api: ApiService,
    private auth: AuthService,
    private router: Router
  ) {}

  toggleMode(): void {
    this.isRegister = !this.isRegister;
    this.errorMessage = '';
  }

  submit(): void {
    if (!this.username || !this.password) {
      this.errorMessage = 'يرجى ملء جميع الحقول';
      return;
    }

    this.loading = true;
    this.errorMessage = '';

    const request = this.isRegister
      ? this.api.register(this.username, this.password)
      : this.api.login(this.username, this.password);

    request.subscribe({
      next: (res) => {
        this.auth.saveToken(res.access_token, res.username);
        this.router.navigate(['/chat']);
      },
      error: (err) => {
        this.loading = false;
        this.errorMessage = err.error?.detail || 'حصل خطأ. عاود حاول.';
      }
    });
  }
}
