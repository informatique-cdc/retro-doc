import { ComponentFixture, TestBed } from '@angular/core/testing';
import { signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { ActivatedRoute, Router, convertToParamMap } from '@angular/router';
import { provideTranslateService } from '@ngx-translate/core';
import { Observable, of, throwError } from 'rxjs';
import { Project, LanguageBreakdown } from './project';
import {
  PipelineStatus,
  PipelineStatusResponse,
  RepoDetail,
  RepoService,
  RepoStore,
} from '../../core/api';
import { LanguageService } from '../../core/i18n';
import { BreadcrumbService } from '../../shared/breadcrumb.service';
import { aRepo } from '../../../testing/fixtures';

interface ProjectInternals {
  noPipelineRun(): boolean;
  isAnalyzing(): boolean;
  analysisFailed(): boolean;
  previousAttempts(): { status: string; superseded: boolean; step: string | null }[];
  canRelaunch(): boolean;
  repoDescription(): string;
  fileCount(): number;
  isZipUpload(): boolean;
  languages(): LanguageBreakdown[];
  displayLanguages(): LanguageBreakdown[];
  linkCopied(): boolean;
  editingRepo(): unknown;
  relaunchReason(): string | null;
  shareProject(): Promise<void>;
  openEditDialog(): void;
  onRepoSaved(): void;
  onRepoDeleted(): void;
  openRelaunchDialog(reason: string): void;
  onRelaunched(result: { repo_id: string; status: string }): void;
  startAnalysis(): void;
  addedAt(): string;
  renew(): void;
}

function pipeline(status: PipelineStatus): PipelineStatusResponse {
  return {
    repo_id: 'repo-1',
    status,
    meta: null,
    attempts: [
      {
        status,
        started_at: '2026-01-02T00:00:00Z',
        finished_at: null,
        retried_at: null,
        meta: null,
      },
      {
        status: 'failed',
        started_at: '2026-01-01T00:00:00Z',
        finished_at: '2026-01-01T01:00:00Z',
        retried_at: '2026-01-02T00:00:00Z',
        meta: { message: 'boom', step: 'parse' },
      },
    ],
  };
}

describe('Project', () => {
  let fixture: ComponentFixture<Project>;
  let component: ProjectInternals;
  let repo: RepoDetail;
  let pipelineReads: Observable<PipelineStatusResponse>[];
  let repoService: {
    getPipelineStatus: ReturnType<typeof vi.fn>;
    renewRepo: ReturnType<typeof vi.fn>;
  };
  let repoStore: { invalidateRepo: ReturnType<typeof vi.fn> };
  let router: { navigate: ReturnType<typeof vi.fn> };

  function setup(): void {
    fixture = TestBed.createComponent(Project);
    fixture.detectChanges();
    component = fixture.componentInstance as unknown as ProjectInternals;
  }

  beforeEach(() => {
    repo = { ...aRepo({ stale: true }), content: null, stats: null };
    // Each pipeline read takes the next answer; the last one repeats.
    pipelineReads = [of(pipeline('completed'))];
    repoService = {
      getPipelineStatus: vi.fn(() =>
        pipelineReads.length > 1 ? pipelineReads.shift()! : pipelineReads[0],
      ),
      renewRepo: vi.fn(() => of(null)),
    };
    repoStore = { invalidateRepo: vi.fn() };
    router = { navigate: vi.fn() };

    TestBed.configureTestingModule({
      providers: [
        provideTranslateService({}),
        { provide: RepoService, useValue: repoService },
        {
          provide: RepoStore,
          useValue: {
            getRepo: () => of(repo),
            getRepoFiles: () => of([{ file_id: 'f1', path: 'A.java' }]),
            invalidateRepo: repoStore.invalidateRepo,
          },
        },
        { provide: Router, useValue: router },
        { provide: LanguageService, useValue: { currentLang: signal('en') } },
        {
          provide: ActivatedRoute,
          useValue: { paramMap: of(convertToParamMap({ id: 'repo-1' })) },
        },
      ],
    });
    // The page is under test, not markdown, mermaid or the dialogs it hosts.
    TestBed.overrideComponent(Project, { set: { template: '' } });
  });

  it('names the repository in the breadcrumb', () => {
    setup();

    expect(TestBed.inject(BreadcrumbService).items()).toEqual([
      { label: 'common.dashboard', route: '/' },
      { label: 'Billing' },
    ]);
  });

  it('describes the repository and its files', () => {
    setup();

    expect(component.repoDescription()).toBe('project.repository');
    expect(component.fileCount()).toBe(1);
    expect(component.isZipUpload()).toBe(true);
  });

  it('tells when the repository was added and renews its link', () => {
    setup();

    expect(component.addedAt()).not.toBe('');

    component.renew();
    expect(repoService.renewRepo).toHaveBeenCalledWith('repo-1');
    expect(repoStore.invalidateRepo).toHaveBeenCalledWith('repo-1');
  });

  it('describes a repository with no detected language generically', () => {
    repo.languages = [];
    setup();

    expect(component.repoDescription()).toBe('project.repositoryGeneric');
  });

  it('breaks the files down by language, merging extensions of one language', () => {
    repo.stats = {
      files_by_extension: { '.ts': 2, tsx: 2, java: 3, xyz: 1, md: 0 },
    } as unknown as RepoDetail['stats'];
    setup();

    expect(component.languages().map((l) => [l.name, l.percentage])).toEqual([
      ['TypeScript', 50],
      ['Java', 38],
      ['project.otherLanguages', 13],
    ]);
    expect(component.displayLanguages()).toBe(component.languages());
  });

  it('shows placeholder languages until stats exist', () => {
    setup();

    expect(component.languages()).toEqual([]);
    expect(component.displayLanguages().length).toBeGreaterThan(0);
  });

  it('lists the earlier attempts without repeating the latest', () => {
    setup();

    expect(component.previousAttempts()).toEqual([
      { status: 'failed', when: expect.any(String), superseded: true, step: 'parse' },
    ]);
  });

  it('offers a relaunch for a stale repository once nothing runs', () => {
    setup();

    expect(component.isAnalyzing()).toBe(false);
    expect(component.canRelaunch()).toBe(true);
  });

  it('offers a retry instead of a relaunch after a failed run', () => {
    pipelineReads = [of(pipeline('failed'))];
    setup();

    expect(component.analysisFailed()).toBe(true);
    expect(component.canRelaunch()).toBe(false);
  });

  it('reads a 404 as a repository nothing has run for yet', () => {
    pipelineReads = [throwError(() => new HttpErrorResponse({ status: 404 }))];
    setup();

    expect(component.noPipelineRun()).toBe(true);
  });

  describe('while an analysis runs', () => {
    beforeEach(() => {
      vi.useFakeTimers();
    });

    afterEach(() => {
      vi.useRealTimers();
    });

    it('polls until the run settles, then reloads the repository', () => {
      pipelineReads = [
        of(pipeline('running')),
        of(pipeline('running')),
        // A failed read is skipped rather than shown.
        throwError(() => new HttpErrorResponse({ status: 500 })),
        of(pipeline('completed')),
      ];
      setup();
      // The poll publishes from its first tick, not from the initial read.
      vi.advanceTimersByTime(0);
      expect(component.isAnalyzing()).toBe(true);

      vi.advanceTimersByTime(20_000);
      fixture.detectChanges();

      expect(repoService.getPipelineStatus).toHaveBeenCalledTimes(4);
      expect(component.isAnalyzing()).toBe(false);
      expect(repoStore.invalidateRepo).toHaveBeenCalledWith('repo-1');
    });

    it('does not open the analysis of a running repository', () => {
      pipelineReads = [of(pipeline('running'))];
      setup();
      vi.advanceTimersByTime(0);

      component.startAnalysis();

      expect(router.navigate).not.toHaveBeenCalled();
    });
  });

  it('opens the analysis of a settled repository', () => {
    setup();

    component.startAnalysis();

    expect(router.navigate).toHaveBeenCalledWith(['/project', 'repo-1', 'analysis']);
  });

  it('copies a link that imports the repository', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    setup();

    await component.shareProject();

    expect(writeText).toHaveBeenCalledWith(`${location.origin}/import?repo=repo-1`);
    expect(component.linkCopied()).toBe(true);
  });

  it('refreshes the repository after an edit and leaves after a delete', () => {
    setup();

    component.openEditDialog();
    expect(component.editingRepo()).toBe(repo);

    component.onRepoSaved();
    expect(component.editingRepo()).toBeNull();
    expect(repoStore.invalidateRepo).toHaveBeenCalledWith('repo-1');

    component.onRepoDeleted();
    expect(router.navigate).toHaveBeenCalledWith(['/']);
  });

  it('moves to the repository a relaunch landed on', () => {
    setup();
    component.openRelaunchDialog('stale');

    component.onRelaunched({ repo_id: 'repo-2', status: 'pending' });

    expect(component.relaunchReason()).toBeNull();
    expect(router.navigate).toHaveBeenCalledWith(['/project', 'repo-2']);
  });

  it('follows a retry in place by reading the pipeline again', () => {
    setup();
    const reads = repoService.getPipelineStatus.mock.calls.length;

    component.onRelaunched({ repo_id: 'repo-1', status: 'pending' });

    expect(router.navigate).not.toHaveBeenCalled();
    expect(repoStore.invalidateRepo).toHaveBeenCalledWith('repo-1');
    expect(repoService.getPipelineStatus.mock.calls.length).toBe(reads + 1);
  });
});
