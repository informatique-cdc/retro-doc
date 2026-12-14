import { TranslateService } from '@ngx-translate/core';
import { timeAgo } from './time-ago';

describe('timeAgo', () => {
  // Echo the key and value so each assertion reads as the message picked.
  const translate = {
    instant: (key: string, params?: { value: number }) => (params ? `${key}:${params.value}` : key),
  } as TranslateService;

  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-10-28T12:00:00Z'));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it.each([
    ['2026-10-28T11:59:58Z', 'timeAgo.justNow'],
    ['2026-10-28T11:59:30Z', 'timeAgo.secondsAgo_plural:30'],
    ['2026-10-28T11:59:00Z', 'timeAgo.minutesAgo:1'],
    ['2026-10-28T09:00:00Z', 'timeAgo.hoursAgo_plural:3'],
    ['2026-10-27T12:00:00Z', 'timeAgo.daysAgo:1'],
    ['2026-10-14T12:00:00Z', 'timeAgo.weeksAgo_plural:2'],
    ['2026-08-28T12:00:00Z', 'timeAgo.monthsAgo_plural:2'],
    ['2024-10-28T12:00:00Z', 'timeAgo.yearsAgo_plural:2'],
  ])('describes %s as %s', (iso, expected) => {
    expect(timeAgo(iso, translate)).toBe(expected);
  });

  it('reads a date without an offset as UTC', () => {
    expect(timeAgo('2026-10-28T11:00:00', translate)).toBe('timeAgo.hoursAgo:1');
  });

  it('honours an explicit offset', () => {
    expect(timeAgo('2026-10-28T13:00:00+02:00', translate)).toBe('timeAgo.hoursAgo:1');
  });
});
