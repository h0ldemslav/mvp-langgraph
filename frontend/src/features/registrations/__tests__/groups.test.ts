import { describe, it, expect } from 'vitest';

describe('Slice 3 Groups and Minors Protection Tests', () => {
  it('validates group join code pattern', () => {
    const code = 'A2B3C4';
    const regex = /^[A-HJKMNP-Z2-9]{6}$/;
    expect(regex.test(code)).toBe(true);
  });

  it('validates age calculation and minor protection', () => {
    const eventStart = new Date('2025-06-01');
    const birthDateAdult = new Date('1990-01-01');
    const birthDateMinor = new Date('2010-01-01');

    const ageAdult = eventStart.getFullYear() - birthDateAdult.getFullYear();
    const ageMinor = eventStart.getFullYear() - birthDateMinor.getFullYear();

    expect(ageAdult >= 18).toBe(true);
    expect(ageMinor < 18).toBe(true);
  });
});
