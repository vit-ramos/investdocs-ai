import type { ReactNode } from "react";

interface PageSectionProps {
  id?: string;
  eyebrow?: string;
  title?: string;
  description?: string;
  children: ReactNode;
  className?: string;
  headingLevel?: "h1" | "h2";
}

/**
 * Reusable page section container providing consistent spacing,
 * width constraints and editorial heading hierarchy across pages.
 */
export function PageSection({
  id,
  eyebrow,
  title,
  description,
  children,
  className = "",
  headingLevel = "h2",
}: PageSectionProps) {
  const HeadingTag = headingLevel;
  const headingId = id ? `${id}-heading` : undefined;

  return (
    <section
      id={id}
      aria-labelledby={title && headingId ? headingId : undefined}
      className={`mx-auto w-full max-w-5xl px-4 sm:px-6 ${className}`.trim()}
    >
      {(eyebrow || title || description) && (
        <div className="mb-5 sm:mb-6">
          {eyebrow && (
            <p className="mb-1.5 text-xs font-semibold tracking-wider text-accent-text uppercase">
              {eyebrow}
            </p>
          )}
          {title && (
            <HeadingTag
              id={headingId}
              className={
                headingLevel === "h1"
                  ? "text-2xl font-bold tracking-tight text-ink sm:text-4xl"
                  : "text-lg font-semibold tracking-tight text-ink sm:text-xl"
              }
            >
              {title}
            </HeadingTag>
          )}
          {description && (
            <p className="mt-2 max-w-3xl text-sm leading-relaxed text-ink-muted sm:text-base">
              {description}
            </p>
          )}
        </div>
      )}
      {children}
    </section>
  );
}
