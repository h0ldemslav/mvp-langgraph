import { describe, it, expect, vi } from 'vitest';
import { ProgramsView } from './ProgramsView';

vi.mock('../../api/programs', () => ({
  getPrograms: vi.fn(),
  signupProgram: vi.fn(),
  unsignupProgram: vi.fn(),
  getMySchedule: vi.fn(),
}));

describe('ProgramsView Component', () => {
  it('defines ProgramsView component successfully', () => {
    expect(ProgramsView).toBeDefined();
  });
});
