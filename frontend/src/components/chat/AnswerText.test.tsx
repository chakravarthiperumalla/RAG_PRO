import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { AnswerText } from './AnswerText';
import type { Source } from '../../types/api';

const SOURCE: Source = {
  index: 1, document_id: 10, filename: 'resume.pdf', page: 2, section: 'Skills',
  chunk_id: '10:0', similarity: 0.8123, content: 'Java, Spring Boot, MySQL',
};

describe('AnswerText', () => {
  it('renders a citation marker as a button', () => {
    render(<AnswerText answer="You know Java [1]." sources={[SOURCE]} onCite={vi.fn()} />);
    expect(screen.getByRole('button', { name: /Show source 1: resume.pdf, Skills/ })).toBeInTheDocument();
  });

  it('calls onCite with the matching source', async () => {
    const onCite = vi.fn();
    render(<AnswerText answer="You know Java [1]." sources={[SOURCE]} onCite={onCite} />);
    await userEvent.click(screen.getByRole('button', { name: /Show source 1/ }));
    expect(onCite).toHaveBeenCalledWith(SOURCE);
  });

  it('leaves an unmatched marker as plain text', () => {
    render(<AnswerText answer="Claim [9]." sources={[SOURCE]} onCite={vi.fn()} />);
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    expect(screen.getByText(/\[9\]/)).toBeInTheDocument();
  });

  it('keeps the surrounding prose intact', () => {
    render(<AnswerText answer="Before [1] after." sources={[SOURCE]} onCite={vi.fn()} />);
    expect(screen.getByText(/Before/)).toBeInTheDocument();
    expect(screen.getByText(/after\./)).toBeInTheDocument();
  });

  it('handles an answer with no markers', () => {
    render(<AnswerText answer="Plain answer." sources={[]} onCite={vi.fn()} />);
    expect(screen.getByText('Plain answer.')).toBeInTheDocument();
  });
});
