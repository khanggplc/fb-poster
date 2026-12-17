import { Component, OnDestroy, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  ApiService,
  AppSettings,
  GroupItem,
  HistoryItem,
  ImageItem,
  PostItem,
  WorkerStatus,
} from './api.service';

type TabKey = 'dashboard' | 'groups' | 'posts' | 'images' | 'settings';

@Component({
  selector: 'app-root',
  imports: [FormsModule],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App implements OnInit, OnDestroy {
  private api = inject(ApiService);
  private pollTimer: ReturnType<typeof setInterval> | null = null;

  activeTab = signal<TabKey>('dashboard');
  backendOnline = signal(true);
  notice = signal('');

  status = signal<WorkerStatus>({
    status: 'idle',
    current_group: '',
    progress: '0/0',
    logs: [],
    profile_exists: false,
  });

  groups = signal<GroupItem[]>([]);
  posts = signal<PostItem[]>([]);
  images = signal<ImageItem[]>([]);
  history = signal<HistoryItem[]>([]);

  settings = signal<AppSettings>({
    min_delay_seconds: 120,
    max_delay_seconds: 240,
    max_groups_per_run: 10,
    dry_run: true,
    use_installed_chrome: true,
  });

  newGroupName = '';
  newGroupUrl = '';

  editingPostId: number | null = null;
  postTitle = '';
  postContent = '';
  postEnabled = true;

  ngOnInit(): void {
    this.refreshAll();
    this.pollTimer = setInterval(() => this.fetchStatus(), 2000);
  }

  ngOnDestroy(): void {
    if (this.pollTimer) {
      clearInterval(this.pollTimer);
    }
  }

  showNotice(msg: string): void {
    this.notice.set(msg);
    setTimeout(() => {
      if (this.notice() === msg) this.notice.set('');
    }, 3500);
  }

  refreshAll(): void {
    this.fetchStatus();
    this.api.getGroups().subscribe({
      next: (data) => this.groups.set(data),
      error: () => this.backendOnline.set(false),
    });
    this.api.getPosts().subscribe({
      next: (data) => this.posts.set(data),
    });
    this.api.getImages().subscribe({
      next: (data) => this.images.set(data),
    });
    this.api.getSettings().subscribe({
      next: (data) => this.settings.set(data),
    });
    this.api.getHistory().subscribe({
      next: (data) => this.history.set(data),
    });
  }

  fetchStatus(): void {
    this.api.getStatus().subscribe({
      next: (st) => {
        this.backendOnline.set(true);
        this.status.set(st);
      },
      error: () => this.backendOnline.set(false),
    });
  }

  startLogin(): void {
    this.api.startLogin().subscribe({
      next: () => {
        this.fetchStatus();
        this.showNotice('Đang mở Chrome để bạn đăng nhập Facebook.');
      },
      error: (err) => this.showNotice(err?.error?.detail || 'Không thể mở đăng nhập.'),
    });
  }

  startRun(): void {
    this.api.startRun().subscribe({
      next: () => {
        this.fetchStatus();
        this.showNotice('Đã bắt đầu phiên chạy.');
      },
      error: (err) => this.showNotice(err?.error?.detail || 'Không thể bắt đầu.'),
    });
  }

  stopRun(): void {
    this.api.stopRun().subscribe({
      next: () => {
        this.fetchStatus();
        this.showNotice('Đã gửi lệnh dừng.');
      },
    });
  }

  addGroup(): void {
    if (!this.newGroupUrl.trim()) return;
    this.api.addGroup(this.newGroupName, this.newGroupUrl).subscribe({
      next: () => {
        this.newGroupName = '';
        this.newGroupUrl = '';
        this.api.getGroups().subscribe((d) => this.groups.set(d));
        this.showNotice('Đã thêm nhóm mới.');
      },
      error: (err) => this.showNotice(err?.error?.detail || 'Lỗi khi thêm nhóm.'),
    });
  }

  toggleGroup(g: GroupItem): void {
    this.api.toggleGroup(g.id, !g.enabled).subscribe(() => {
      this.api.getGroups().subscribe((d) => this.groups.set(d));
    });
  }

  deleteGroup(id: number): void {
    this.api.deleteGroup(id).subscribe(() => {
      this.api.getGroups().subscribe((d) => this.groups.set(d));
    });
  }

  savePost(): void {
    if (!this.postContent.trim()) return;
    if (this.editingPostId !== null) {
      this.api
        .updatePost(this.editingPostId, this.postTitle, this.postContent, this.postEnabled)
        .subscribe(() => {
          this.resetPostForm();
          this.api.getPosts().subscribe((d) => this.posts.set(d));
          this.showNotice('Đã cập nhật mẫu bài viết.');
        });
    } else {
      this.api.addPost(this.postTitle || 'Mẫu mới', this.postContent).subscribe(() => {
        this.resetPostForm();
        this.api.getPosts().subscribe((d) => this.posts.set(d));
        this.showNotice('Đã thêm mẫu bài viết.');
      });
    }
  }

  editPost(p: PostItem): void {
    this.editingPostId = p.id;
    this.postTitle = p.title;
    this.postContent = p.content;
    this.postEnabled = p.enabled;
  }

  togglePost(p: PostItem): void {
    this.api.updatePost(p.id, p.title, p.content, !p.enabled).subscribe(() => {
      this.api.getPosts().subscribe((d) => this.posts.set(d));
    });
  }

  deletePost(id: number): void {
    this.api.deletePost(id).subscribe(() => {
      this.api.getPosts().subscribe((d) => this.posts.set(d));
    });
  }

  resetPostForm(): void {
    this.editingPostId = null;
    this.postTitle = '';
    this.postContent = '';
    this.postEnabled = true;
  }

  onFilesSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (!input.files || input.files.length === 0) return;
    this.api.uploadImages(input.files).subscribe((res) => {
      input.value = '';
      this.api.getImages().subscribe((d) => this.images.set(d));
      this.showNotice(`Đã tải lên ${res.uploaded.length} ảnh.`);
    });
  }

  deleteImage(name: string): void {
    this.api.deleteImage(name).subscribe(() => {
      this.api.getImages().subscribe((d) => this.images.set(d));
    });
  }

  saveSettings(): void {
    this.api.saveSettings(this.settings()).subscribe((saved) => {
      this.settings.set(saved);
      this.showNotice('Đã lưu cấu hình.');
    });
  }

  loadHistory(): void {
    this.api.getHistory().subscribe((d) => this.history.set(d));
  }
}
