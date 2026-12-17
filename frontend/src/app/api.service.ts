import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface GroupItem {
  id: number;
  name: string;
  url: string;
  enabled: boolean;
  created_at: string;
}

export interface PostItem {
  id: number;
  title: string;
  content: string;
  enabled: boolean;
  created_at: string;
}

export interface ImageItem {
  name: string;
  url: string;
  size: number;
}

export interface AppSettings {
  min_delay_seconds: number;
  max_delay_seconds: number;
  max_groups_per_run: number;
  dry_run: boolean;
  use_installed_chrome: boolean;
}

export interface WorkerStatus {
  status: 'idle' | 'running' | 'login' | 'stopping';
  current_group: string;
  progress: string;
  logs: string[];
  profile_exists: boolean;
}

export interface HistoryItem {
  id: number;
  group_url: string;
  post_title: string;
  status: string;
  message: string;
  created_at: string;
}

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  private base = 'http://localhost:8000/api';

  getStatus(): Observable<WorkerStatus> {
    return this.http.get<WorkerStatus>(`${this.base}/status`);
  }

  startLogin(): Observable<{ ok: boolean }> {
    return this.http.post<{ ok: boolean }>(`${this.base}/login`, {});
  }

  startRun(): Observable<{ ok: boolean }> {
    return this.http.post<{ ok: boolean }>(`${this.base}/run`, {});
  }

  stopRun(): Observable<{ ok: boolean }> {
    return this.http.post<{ ok: boolean }>(`${this.base}/stop`, {});
  }

  getGroups(): Observable<GroupItem[]> {
    return this.http.get<GroupItem[]>(`${this.base}/groups`);
  }

  addGroup(name: string, url: string): Observable<GroupItem> {
    return this.http.post<GroupItem>(`${this.base}/groups`, { name, url });
  }

  toggleGroup(id: number, enabled: boolean): Observable<{ ok: boolean }> {
    return this.http.patch<{ ok: boolean }>(`${this.base}/groups/${id}`, { enabled });
  }

  deleteGroup(id: number): Observable<{ ok: boolean }> {
    return this.http.delete<{ ok: boolean }>(`${this.base}/groups/${id}`);
  }

  getPosts(): Observable<PostItem[]> {
    return this.http.get<PostItem[]>(`${this.base}/posts`);
  }

  addPost(title: string, content: string): Observable<PostItem> {
    return this.http.post<PostItem>(`${this.base}/posts`, { title, content });
  }

  updatePost(id: number, title: string, content: string, enabled: boolean): Observable<{ ok: boolean }> {
    return this.http.put<{ ok: boolean }>(`${this.base}/posts/${id}`, { title, content, enabled });
  }

  deletePost(id: number): Observable<{ ok: boolean }> {
    return this.http.delete<{ ok: boolean }>(`${this.base}/posts/${id}`);
  }

  getImages(): Observable<ImageItem[]> {
    return this.http.get<ImageItem[]>(`${this.base}/images`);
  }

  uploadImages(files: FileList): Observable<{ uploaded: string[] }> {
    const form = new FormData();
    Array.from(files).forEach((f) => form.append('files', f));
    return this.http.post<{ uploaded: string[] }>(`${this.base}/images`, form);
  }

  deleteImage(name: string): Observable<{ ok: boolean }> {
    return this.http.delete<{ ok: boolean }>(`${this.base}/images/${encodeURIComponent(name)}`);
  }

  getSettings(): Observable<AppSettings> {
    return this.http.get<AppSettings>(`${this.base}/settings`);
  }

  saveSettings(payload: AppSettings): Observable<AppSettings> {
    return this.http.put<AppSettings>(`${this.base}/settings`, payload);
  }

  getHistory(): Observable<HistoryItem[]> {
    return this.http.get<HistoryItem[]>(`${this.base}/history`);
  }
}
