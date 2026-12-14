import { TestBed } from '@angular/core/testing';
import { TranslateService } from '@ngx-translate/core';
import { Subject } from 'rxjs';
import { LanguageService } from './language.service';

describe('LanguageService', () => {
  let loaded: Subject<void>;
  let translate: { setDefaultLang: ReturnType<typeof vi.fn>; use: ReturnType<typeof vi.fn> };

  /** The stored language is read when the service is built, so store it first. */
  function create(stored: string | null): LanguageService {
    localStorage.clear();
    if (stored !== null) localStorage.setItem('app-lang', stored);
    return TestBed.inject(LanguageService);
  }

  beforeEach(() => {
    loaded = new Subject<void>();
    translate = { setDefaultLang: vi.fn(), use: vi.fn(() => loaded) };
    TestBed.configureTestingModule({
      providers: [{ provide: TranslateService, useValue: translate }],
    });
  });

  afterEach(() => {
    localStorage.clear();
  });

  it('starts in the stored language', () => {
    expect(create('en').currentLang()).toBe('en');
  });

  it('falls back to French for a missing or unknown stored language', () => {
    const service = create('de');

    expect(service.currentLang()).toBe('fr');
    expect(service.isFrench()).toBe(true);
  });

  it('loads the translations of the current language on start', async () => {
    const service = create('en');

    const ready = service.init();
    loaded.next();
    await ready;

    expect(translate.setDefaultLang).toHaveBeenCalledWith('fr');
    expect(translate.use).toHaveBeenCalledWith('en');
    expect(document.documentElement.lang).toBe('en');
  });

  it('remembers a switch and applies it once its translations are in', () => {
    const service = create('fr');

    service.setLanguage('en');
    expect(localStorage.getItem('app-lang')).toBe('en');
    expect(service.currentLang()).toBe('fr');

    loaded.next();
    expect(service.currentLang()).toBe('en');
  });
});
