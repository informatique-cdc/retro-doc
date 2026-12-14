import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { RepoService } from './repo.service';
import { RepoStore } from './repo.store';

describe('RepoStore', () => {
  let store: RepoStore;
  let repoService: {
    getRepos: ReturnType<typeof vi.fn>;
    getRepo: ReturnType<typeof vi.fn>;
    getRepoFiles: ReturnType<typeof vi.fn>;
  };

  beforeEach(() => {
    repoService = {
      getRepos: vi.fn(() => of([])),
      getRepo: vi.fn((id: string) => of({ repo_id: id })),
      getRepoFiles: vi.fn(() => of([])),
    };
    TestBed.configureTestingModule({
      providers: [{ provide: RepoService, useValue: repoService }],
    });
    store = TestBed.inject(RepoStore);
  });

  it('fetches a repository and its files once, however often they are read', () => {
    store.getRepo('a').subscribe();
    store.getRepo('a').subscribe();
    store.getRepoFiles('a').subscribe();
    store.getRepoFiles('a').subscribe();

    expect(repoService.getRepo).toHaveBeenCalledTimes(1);
    expect(repoService.getRepoFiles).toHaveBeenCalledTimes(1);
  });

  it('fetches a repository again once it is invalidated', () => {
    store.getRepo('a').subscribe();
    store.getRepoFiles('a').subscribe();

    store.invalidateRepo('a');
    store.getRepo('a').subscribe();
    store.getRepoFiles('a').subscribe();

    expect(repoService.getRepo).toHaveBeenCalledTimes(2);
    expect(repoService.getRepoFiles).toHaveBeenCalledTimes(2);
  });

  it('reloads the list for its subscribers on each invalidation', () => {
    let emissions = 0;
    store.reposInvalidated$.subscribe(() => emissions++);
    store.getRepos().subscribe();

    store.invalidateRepos();
    store.invalidateRepo('a');

    expect(emissions).toBe(3);
    expect(repoService.getRepos).toHaveBeenCalledTimes(3);
  });
});
