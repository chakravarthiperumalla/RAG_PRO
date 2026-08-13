const QUESTIONS = [
  'Am I a good match for this job?',
  'Which requirements from the job description are missing from my resume?',
  'Which projects from my resume are most relevant to this role?',
  'What should I improve before applying?',
];

export function SuggestedQuestions({ onPick }: { onPick: (question: string) => void }) {
  return (
    <div className="flex flex-wrap gap-2">
      {QUESTIONS.map((question) => (
        <button
          key={question}
          type="button"
          onClick={() => onPick(question)}
          className="rounded-full border border-rule px-3 py-1.5 text-left text-sm text-ink-muted transition-colors hover:border-pen hover:text-pen"
        >
          {question}
        </button>
      ))}
    </div>
  );
}
