import { ExternalLink } from "lucide-react";
import { githubFileUrl } from "@/content/architecture";

interface GithubFileLinkProps {
  path: string;
  label?: string;
  className?: string;
}

export function GithubFileLink({
  path,
  label,
  className = "",
}: GithubFileLinkProps) {
  return (
    <a
      href={githubFileUrl(path)}
      target="_blank"
      rel="noopener noreferrer"
      className={`inline-flex items-center gap-1 rounded-md border border-line bg-surface-muted/70 px-2 py-0.5 font-mono text-xs text-ink-muted transition-colors hover:border-line-strong hover:text-accent-text ${className}`.trim()}
    >
      <span>{label ?? path}</span>
      <ExternalLink className="h-3 w-3 shrink-0" aria-hidden="true" />
    </a>
  );
}
