import { ComponentFixture, TestBed } from '@angular/core/testing';
import { UiInput } from './input';

interface UiInputInternals {
  inputState(): 'default' | 'focus' | 'filled' | 'error' | 'disabled';
  inputClasses(): string;
  countryFlag(): string;
}

describe('UiInput', () => {
  let fixture: ComponentFixture<UiInput>;
  let component: UiInputInternals;

  function render(inputs: Record<string, unknown>): HTMLElement {
    fixture = TestBed.createComponent(UiInput);
    for (const [name, value] of Object.entries(inputs)) {
      fixture.componentRef.setInput(name, value);
    }
    fixture.detectChanges();
    component = fixture.componentInstance as unknown as UiInputInternals;
    return fixture.nativeElement as HTMLElement;
  }

  const field = (el: HTMLElement) =>
    el.querySelector<HTMLInputElement | HTMLTextAreaElement>('#ui-input-field')!;

  it('reports what is typed and shows itself filled', () => {
    const el = render({ label: 'Name', optional: true });
    const typed: string[] = [];
    fixture.componentInstance.valueChange.subscribe((v) => typed.push(v));

    field(el).value = 'Ada';
    field(el).dispatchEvent(new Event('input'));

    expect(typed).toEqual(['Ada']);
    expect(component.inputState()).toBe('filled');
    expect(el.querySelector('label')?.textContent).toContain('Name');
  });

  it('follows focus', () => {
    const el = render({});

    field(el).dispatchEvent(new Event('focus'));
    expect(component.inputState()).toBe('focus');

    field(el).dispatchEvent(new Event('blur'));
    expect(component.inputState()).toBe('default');
  });

  it('lets an error outrank focus, and being disabled outrank both', () => {
    render({ error: 'Required' });
    expect(component.inputState()).toBe('error');

    render({ error: 'Required', disabled: true });
    expect(component.inputState()).toBe('disabled');
    expect(component.inputClasses()).toContain('cursor-not-allowed');
  });

  it('renders a textarea with the requested rows', () => {
    const el = render({ type: 'textarea', rows: 6 });

    expect(field(el).tagName).toBe('TEXTAREA');
    expect((field(el) as HTMLTextAreaElement).rows).toBe(6);
  });

  it('prefixes a phone number with its country flag', () => {
    const el = render({ type: 'tel', value: '0600000000' });
    expect(el.textContent).toContain(component.countryFlag());

    render({ type: 'tel', countryCode: 'ZZ' });
    expect(component.countryFlag()).toBe('🏳️');
  });
});
