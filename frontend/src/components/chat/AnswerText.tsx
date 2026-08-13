import { Fragment, type ReactNode } from 'react';
import type { Source } from '../../types/api';

const CITATION = /\[(\d{1,2})\]/g;

/**
 * Render an answer with its [n] markers turned into buttons.
 *
 * A marker with no matching source is left as plain text rather than rendered
 * as a dead control, so a model that cites [9] against five sources cannot
 * produce a citation that goes nowhere.
 */
export function AnswerText({
  answer, sources, onCite,
}: {
  answer: string;
  sources: Source[];
  onCite: (source: Source) => void;
}) {
  const byIndex = new Map(sources.map((source) => [source.index, source]));
  const parts: ReactNode[] = [];
  let cursor = 0;
  let key = 0;

  for (const match of answer.matchAll(CITATION)) {
    const start = match.index ?? 0;
    if (start > cursor) parts.push(<Fragment key={key++}>{answer.slice(cursor, start)}</Fragment>);

    const source = byIndex.get(Number(match[1]));
    if (source) {
      parts.push(
        <button
          key={key++}
          type="button"
          onClick={() => onCite(source)}
          aria-label={`Show source ${source.index}: ${source.filename}${source.section ? `, ${source.section}` : ''}`}
          className="mx-0.5 inline-flex min-w-[1.35rem] items-center justify-center rounded-[3px] border border-pen/40 bg-pen-soft px-1 align-baseline font-mono text-[11px] font-medium text-pen hover:bg-pen hover:text-white"
        >
          {source.index}
        </button>,
      );
    } else {
      parts.push(<Fragment key={key++}>{match[0]}</Fragment>);
    }
    cursor = start + match[0].length;
  }

  if (cursor < answer.length) parts.push(<Fragment key={key++}>{answer.slice(cursor)}</Fragment>);

  return <p className="whitespace-pre-wrap text-[15px] leading-relaxed text-ink">{parts}</p>;
}
