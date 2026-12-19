import type { ReactNode } from "react";
import { GithubFileLink } from "./GithubFileLink";

type CodeLanguage = "python" | "sql" | "yaml" | "bash";

interface CodeBlockProps {
  code: string;
  language: CodeLanguage;
  title?: string;
  filePath?: string;
}

const KEYWORDS: Record<CodeLanguage, Set<string>> = {
  python: new Set([
    "def",
    "return",
    "for",
    "in",
    "if",
    "not",
    "or",
    "and",
    "None",
    "True",
    "False",
    "async",
    "await",
    "continue",
    "from",
    "import",
    "class",
  ]),
  sql: new Set([
    "SELECT",
    "FROM",
    "JOIN",
    "ON",
    "WHERE",
    "ORDER",
    "BY",
    "LIMIT",
    "CREATE",
    "INDEX",
    "USING",
    "GENERATED",
    "ALWAYS",
    "AS",
    "STORED",
  ]),
  yaml: new Set(["true", "false", "null"]),
  bash: new Set(["export", "exec", "if", "then", "fi"]),
};

const TOKEN_RE =
  /(#.*$|--.*$)|("""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(\b\d+(?:\.\d+)?\b)|(\b[A-Za-z_][A-Za-z0-9_]*\b)/gm;

function highlightLine(line: string, language: CodeLanguage): ReactNode[] {
  const parts: ReactNode[] = [];
  let lastIndex = 0;
  const kw = KEYWORDS[language];
  TOKEN_RE.lastIndex = 0;

  let match: RegExpExecArray | null;
  while ((match = TOKEN_RE.exec(line)) !== null) {
    if (match.index > lastIndex) {
      parts.push(line.slice(lastIndex, match.index));
    }
    const [full, comment, str, num, ident] = match;
    const key = `${match.index}-${full}`;
    if (comment) {
      parts.push(
        <span key={key} className="text-ink-muted italic">
          {comment}
        </span>,
      );
    } else if (str) {
      parts.push(
        <span key={key} className="text-accent-text">
          {str}
        </span>,
      );
    } else if (num) {
      parts.push(
        <span key={key} className="text-warn-text">
          {num}
        </span>,
      );
    } else if (ident && kw.has(ident)) {
      parts.push(
        <span key={key} className="font-semibold text-ink">
          {ident}
        </span>,
      );
    } else {
      parts.push(full);
    }
    lastIndex = match.index + full.length;
  }

  if (lastIndex < line.length) {
    parts.push(line.slice(lastIndex));
  }
  return parts.length > 0 ? parts : ["\u00A0"];
}

export function CodeBlock({
  code,
  language,
  title,
  filePath,
}: CodeBlockProps) {
  const lines = code.trimEnd().split("\n");

  return (
    <div className="overflow-hidden rounded-xl border border-line bg-surface">
      {(title || filePath) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-surface-muted/70 px-3.5 py-2">
          <div className="flex items-center gap-2">
            <span className="rounded bg-surface px-1.5 py-0.5 font-mono text-[11px] font-medium text-ink-muted uppercase">
              {language}
            </span>
            {title && (
              <span className="text-xs font-medium text-ink">{title}</span>
            )}
          </div>
          {filePath && <GithubFileLink path={filePath} />}
        </div>
      )}
      <pre className="overflow-x-auto p-3.5 font-mono text-xs leading-relaxed text-ink-muted sm:text-[13px]">
        <code>
          {lines.map((line, index) => (
            <span key={index} className="block">
              <span
                className="mr-4 inline-block w-5 select-none text-right text-[11px] text-ink-muted/50"
                aria-hidden="true"
              >
                {index + 1}
              </span>
              {highlightLine(line, language)}
            </span>
          ))}
        </code>
      </pre>
    </div>
  );
}
