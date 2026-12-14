import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideTranslateService } from '@ngx-translate/core';
import { SessionExpiredDialog } from './session-expired-dialog';

interface SessionExpiredDialogInternals {
  countdown(): number;
  progressPercent(): number;
  reconnectNow(): void;
  onKeydown(event: KeyboardEvent): void;
}

describe('SessionExpiredDialog', () => {
  let fixture: ComponentFixture<SessionExpiredDialog>;
  let component: SessionExpiredDialogInternals;
  let reload: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({ providers: [provideTranslateService({})] });
    fixture = TestBed.createComponent(SessionExpiredDialog);
    // jsdom cannot reload, and the real document still has to render the dialog,
    // so only the component's own handle on it is swapped.
    reload = vi.fn();
    (fixture.componentInstance as unknown as { document: unknown }).document = {
      defaultView: { location: { reload } },
    };
    component = fixture.componentInstance as unknown as SessionExpiredDialogInternals;
    fixture.detectChanges();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('counts down and drains the progress bar', () => {
    vi.advanceTimersByTime(3000);

    expect(component.countdown()).toBe(7);
    expect(component.progressPercent()).toBe(70);
    expect(reload).not.toHaveBeenCalled();
  });

  it('reloads once, when the countdown runs out', () => {
    vi.advanceTimersByTime(15_000);

    expect(component.countdown()).toBe(0);
    expect(component.progressPercent()).toBe(0);
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it('reloads at once on request and stops counting', () => {
    component.reconnectNow();
    vi.advanceTimersByTime(15_000);

    expect(reload).toHaveBeenCalledTimes(1);
    expect(component.countdown()).toBe(10);
  });

  it('cannot be dismissed with Escape', () => {
    const escape = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true });
    const enter = new KeyboardEvent('keydown', { key: 'Enter', cancelable: true });

    component.onKeydown(escape);
    component.onKeydown(enter);

    expect(escape.defaultPrevented).toBe(true);
    expect(enter.defaultPrevented).toBe(false);
  });

  it('stops counting once destroyed', () => {
    fixture.destroy();
    vi.advanceTimersByTime(15_000);

    expect(reload).not.toHaveBeenCalled();
  });
});
