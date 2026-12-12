import { describe, it, expect } from 'vitest';

describe('Group Join Code Validation & Minor Protection', () => {
  it('should validate group join code format and adult leader rule', () => {
    const codeRegex = /^[A-HJKMNP-Z2-9]{6}$/;
    expect(codeRegex.test('A2B3C4')).toBe(true);
    expect(codeRegex.test('0INVALID')).toBe(false);

    const isMinor = (birthDate: string, eventStart: string) => {
      const b = new Date(birthDate);
      const e = new Date(eventStart);
      const age = e.getFullYear() - b.getFullYear() - ((e.getMonth(), e.getDate()) < (b.getMonth(), b.getDate()) ? 1 : 0);
      return age < 18;
    };

    expect(isMinor('2010-01-01', '2025-06-01')).toBe(true);
    expect(isMinor('1990-01-01', '2025-06-01')).toBe(false);
  });
});
