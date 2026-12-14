import { TestBed } from '@angular/core/testing';
import { HttpErrorResponse } from '@angular/common/http';
import { provideTranslateService } from '@ngx-translate/core';
import { Observable, of, throwError } from 'rxjs';
import { AnalyzeDialog } from './analyze-dialog';
import { AnalyzeGitRequest, RepoService, RepoStore } from '../../../core/api';

/** The protected members these tests drive, typed instead of reached through `any`. */
interface AnalyzeDialogInternals {
  nameError(): string;
  languageError(): string;
  fileError(): string;
  gitUrlError(): string;
  gitCommitError(): string;
  canSubmit(): boolean;
  loading(): boolean;
  serverError(): string | null;
  selectedLanguages(): string[];
  dropzoneFiles(): { name: string }[];
  languageLabel(code: string): string;
  setUploadMethod(method: 'git' | 'zip'): void;
  onNameInput(value: string): void;
  onGitUrlInput(value: string): void;
  onGitBranchInput(value: string): void;
  onGitCommitInput(value: string): void;
  onGitTokenInput(value: string): void;
  toggleAutoDetect(): void;
  toggleLanguage(code: string): void;
  isLanguageSelected(code: string): boolean;
  selectColor(color: string): void;
  onFileAdd(files: File[]): void;
  onSubmit(): void;
  onBackdropClick(event: MouseEvent): void;
}

describe('AnalyzeDialog', () => {
  let component: AnalyzeDialogInternals;
  let dialog: HTMLDialogElement;
  let repoService: {
    getSupportedLanguages: () => Observable<string[]>;
    analyzeGit: ReturnType<typeof vi.fn>;
    analyzeFile: ReturnType<typeof vi.fn>;
  };
  let repoStore: { invalidateRepos: ReturnType<typeof vi.fn> };
  let created: string[];
  let closed: number;

  const zip = new File(['zip'], 'repo.zip');
  const httpError = (status: number) => throwError(() => new HttpErrorResponse({ status }));

  beforeEach(() => {
    repoService = {
      getSupportedLanguages: () => of(['java', 'go']),
      analyzeGit: vi.fn(() => of({ repo_id: 'git-repo', status: 'pending', joined: false })),
      analyzeFile: vi.fn(() => of({ repo_id: 'zip-repo', status: 'pending' })),
    };
    repoStore = { invalidateRepos: vi.fn() };

    TestBed.configureTestingModule({
      providers: [
        provideTranslateService({}),
        { provide: RepoService, useValue: repoService },
        { provide: RepoStore, useValue: repoStore },
      ],
    });

    const fixture = TestBed.createComponent(AnalyzeDialog);
    created = [];
    closed = 0;
    fixture.componentInstance.created.subscribe((id) => created.push(id));
    fixture.componentInstance.closed.subscribe(() => closed++);
    fixture.detectChanges();

    component = fixture.componentInstance as unknown as AnalyzeDialogInternals;
    dialog = (fixture.nativeElement as HTMLElement).querySelector('dialog')!;
  });

  it('opens as a modal', () => {
    expect(dialog.open).toBe(true);
  });

  it('closes on a click on the backdrop only', () => {
    component.onBackdropClick({ target: dialog.firstElementChild } as unknown as MouseEvent);
    expect(closed).toBe(0);

    component.onBackdropClick({ target: dialog } as unknown as MouseEvent);
    expect(closed).toBe(1);
  });

  it('names a language it has no label for after its code', () => {
    expect(component.languageLabel('java')).toBe('Java');
    expect(component.languageLabel('go')).toBe('Go');
  });

  describe('from a zip', () => {
    it('shows no errors before the first submit', () => {
      expect(component.nameError()).toBe('');
      expect(component.fileError()).toBe('');
    });

    it('asks for a name and an archive', () => {
      component.onSubmit();

      expect(component.nameError()).toBe('analyzeDialog.nameRequired');
      expect(component.fileError()).toBe('analyzeDialog.fileRequired');
      expect(repoService.analyzeFile).not.toHaveBeenCalled();
    });

    it('asks for a language once auto-detection is turned off', () => {
      component.toggleAutoDetect();
      component.onSubmit();
      expect(component.languageError()).toBe('analyzeDialog.langRequired');

      component.toggleLanguage('java');
      expect(component.isLanguageSelected('java')).toBe(true);
      expect(component.languageError()).toBe('');
    });

    it('forgets the picked languages when auto-detection is turned back on', () => {
      component.toggleAutoDetect();
      component.toggleLanguage('java');
      component.toggleLanguage('go');
      component.toggleLanguage('go');
      expect(component.selectedLanguages()).toEqual(['java']);

      component.toggleAutoDetect();
      expect(component.selectedLanguages()).toEqual([]);
    });

    it('keeps only the first dropped file', () => {
      component.onFileAdd([]);
      expect(component.dropzoneFiles()).toEqual([]);

      component.onFileAdd([zip, new File([''], 'other.zip')]);
      expect(component.dropzoneFiles().map((f) => f.name)).toEqual(['repo.zip']);
    });

    it('uploads the archive with the chosen languages and colour', () => {
      component.onNameInput('  Repo  ');
      component.toggleAutoDetect();
      component.toggleLanguage('java');
      component.selectColor('#EF4444');
      component.onFileAdd([zip]);

      component.onSubmit();

      expect(repoService.analyzeFile).toHaveBeenCalledWith(zip, 'Repo', ['java'], '#EF4444');
      expect(repoStore.invalidateRepos).toHaveBeenCalled();
      expect(created).toEqual(['zip-repo']);
      expect(closed).toBe(1);
    });

    it('lets the backend detect the languages by sending none', () => {
      component.onNameInput('Repo');
      component.onFileAdd([zip]);

      component.onSubmit();

      expect(repoService.analyzeFile).toHaveBeenCalledWith(zip, 'Repo', [], '#3B82F6');
    });

    it.each([
      [400, 'analyzeDialog.zipRequired'],
      [500, 'analyzeDialog.uploadFailed'],
    ])('explains a %s answer', (status, message) => {
      repoService.analyzeFile.mockReturnValue(httpError(status));
      component.onNameInput('Repo');
      component.onFileAdd([zip]);

      component.onSubmit();

      expect(component.serverError()).toBe(message);
      expect(component.loading()).toBe(false);
      expect(created).toEqual([]);
    });
  });

  describe('from git', () => {
    beforeEach(() => {
      component.setUploadMethod('git');
      component.onNameInput('Repo');
    });

    it('asks for a remote, then for an http(s) one', () => {
      component.onSubmit();
      expect(component.gitUrlError()).toBe('analyzeDialog.gitUrlRequired');

      component.onGitUrlInput('git@host:x.git');
      expect(component.gitUrlError()).toBe('analyzeDialog.gitUrlInvalid');
      expect(component.canSubmit()).toBe(false);

      component.onGitUrlInput('https://host/x.git');
      expect(component.gitUrlError()).toBe('');
      expect(component.canSubmit()).toBe(true);
    });

    it('rejects a commit that is not a hash', () => {
      component.onGitUrlInput('https://host/x.git');
      component.onGitCommitInput('main');
      component.onSubmit();

      expect(component.gitCommitError()).toBe('analyzeDialog.gitCommitInvalid');
      expect(repoService.analyzeGit).not.toHaveBeenCalled();
    });

    it('sends the remote and drops the optional fields left blank', () => {
      component.onGitUrlInput(' https://host/x.git ');
      component.onGitBranchInput('  ');
      component.onGitCommitInput('abc1234');
      component.onGitTokenInput('secret');

      component.onSubmit();

      expect(repoService.analyzeGit).toHaveBeenCalledWith({
        repo_url: 'https://host/x.git',
        name: 'Repo',
        color: '#3B82F6',
        branch: undefined,
        commit: 'abc1234',
        token: 'secret',
      } satisfies AnalyzeGitRequest);
      expect(created).toEqual(['git-repo']);
    });

    it.each([
      [409, 'analyzeDialog.gitAlreadyAdded'],
      [422, 'analyzeDialog.gitUnresolved'],
      [502, 'analyzeDialog.gitUnreachable'],
      [500, 'analyzeDialog.uploadFailed'],
    ])('explains a %s answer', (status, message) => {
      repoService.analyzeGit.mockReturnValue(httpError(status));
      component.onGitUrlInput('https://host/x.git');

      component.onSubmit();

      expect(component.serverError()).toBe(message);
    });

    it('clears a previous error when switching back to a zip', () => {
      repoService.analyzeGit.mockReturnValue(httpError(500));
      component.onGitUrlInput('https://host/x.git');
      component.onSubmit();

      component.setUploadMethod('zip');

      expect(component.serverError()).toBeNull();
      expect(component.nameError()).toBe('');
    });
  });
});
