import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';
import { provideTranslateService } from '@ngx-translate/core';
import { Subject, of } from 'rxjs';
import { Dashboard } from './dashboard';
import { Repo, RepoService, RepoStore } from '../../core/api';
import { BreadcrumbService } from '../../shared/breadcrumb.service';
import { aRepo } from '../../../testing/fixtures';

interface DashboardInternals {
  searchQuery: { set(value: string): void };
  filteredRepos(): Repo[] | undefined;
  loading(): boolean;
  searching(): boolean;
  editingRepo(): Repo | null;
  languageLabel(repo: Repo): string;
  timeAgo(iso: string): string;
  iconColors(repo: Repo): { fill: string; bg: string };
  openEditDialog(repo: Repo, event: Event): void;
  closeEditDialog(): void;
  onRepoSaved(): void;
  onRepoDeleted(): void;
  navigateToProject(repo: Repo): void;
}

describe('Dashboard', () => {
  let fixture: ComponentFixture<Dashboard>;
  let component: DashboardInternals;
  let getRepos: ReturnType<typeof vi.fn>;
  let invalidated: Subject<void>;
  let router: { navigate: ReturnType<typeof vi.fn> };

  /** Let the search debounce elapse and the page take in the answer. */
  function settle(): void {
    fixture.detectChanges();
    vi.advanceTimersByTime(300);
    fixture.detectChanges();
  }

  beforeEach(() => {
    vi.useFakeTimers();
    getRepos = vi.fn(() => of([aRepo()]));
    invalidated = new Subject<void>();
    router = { navigate: vi.fn() };

    TestBed.configureTestingModule({
      providers: [
        provideTranslateService({}),
        { provide: RepoService, useValue: { getRepos } },
        { provide: RepoStore, useValue: { reposInvalidated$: invalidated } },
        { provide: Router, useValue: router },
      ],
    });
    TestBed.overrideComponent(Dashboard, { set: { template: '' } });

    fixture = TestBed.createComponent(Dashboard);
    component = fixture.componentInstance as unknown as DashboardInternals;
    invalidated.next();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('marks the dashboard as the current page', () => {
    expect(TestBed.inject(BreadcrumbService).items()).toEqual([{ label: 'common.dashboard' }]);
  });

  it('loads every repository once the debounce has elapsed', () => {
    expect(component.loading()).toBe(true);

    settle();

    expect(getRepos).toHaveBeenCalledWith(undefined);
    expect(component.filteredRepos()).toEqual([aRepo()]);
    expect(component.loading()).toBe(false);
    expect(component.searching()).toBe(false);
  });

  it('searches with the trimmed query', () => {
    settle();

    component.searchQuery.set('  bill ');
    settle();

    expect(getRepos).toHaveBeenLastCalledWith('bill');
  });

  it('reloads the list when it is invalidated', () => {
    settle();

    invalidated.next();

    expect(getRepos).toHaveBeenCalledTimes(2);
  });

  it('lists the languages by name', () => {
    expect(component.languageLabel(aRepo({ languages: ['java', 'cobol'] }))).toBe('Java, COBOL');
  });

  it('tells how long ago a repository changed', () => {
    vi.setSystemTime(new Date('2026-01-01T00:00:01Z'));

    expect(component.timeAgo('2026-01-01T00:00:00Z')).toBe('timeAgo.justNow');
  });

  it('colours a repository icon by its own colour, then by language', () => {
    expect(component.iconColors(aRepo({ color: '#000000' }))).toEqual({
      fill: '#000000',
      bg: '#d9d9d9',
    });
    expect(component.iconColors(aRepo())).toEqual({ fill: '#EF4444', bg: '#FEF2F2' });
    expect(component.iconColors(aRepo({ languages: [] }))).toEqual({
      fill: '#6B7280',
      bg: '#F3F4F6',
    });
  });

  it('edits a repository without opening it', () => {
    const event = new Event('click');
    const stopPropagation = vi.spyOn(event, 'stopPropagation');

    component.openEditDialog(aRepo(), event);
    expect(stopPropagation).toHaveBeenCalled();
    expect(component.editingRepo()).toEqual(aRepo());

    component.onRepoSaved();
    expect(component.editingRepo()).toBeNull();

    component.openEditDialog(aRepo(), event);
    component.onRepoDeleted();
    expect(component.editingRepo()).toBeNull();

    component.openEditDialog(aRepo(), event);
    component.closeEditDialog();
    expect(component.editingRepo()).toBeNull();
  });

  it('opens a repository', () => {
    component.navigateToProject(aRepo());

    expect(router.navigate).toHaveBeenCalledWith(['/project', 'repo-1']);
  });
});
