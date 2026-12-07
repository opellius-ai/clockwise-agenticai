import type { Lang } from "@/lib/i18n/context";
import showcaseEn from "./showcase.en.md?raw";
import showcaseFr from "./showcase.fr.md?raw";

export type ShowcaseMilestone = {
  title: string;
  brief: string;
  delivered: string[];
};

// A section body as paragraphs and bullet lists, in order.
export type ShowcaseBlock = { type: "p"; text: string } | { type: "ul"; items: string[] };

export type ShowcaseContent = {
  eyebrow: string;
  title: string;
  intro: string;
  brief: {
    title: string;
    paragraphs: string[];
  };
  product: {
    title: string;
    intro: string;
    scope: {
      title: string;
      intro: string;
      canDoTitle: string;
      canDo: string[];
      cannotDoTitle: string;
      cannotDo: string[];
    };
    example: {
      title: string;
      intro: string;
      customerLabel: string;
      prompt: string;
      replyLabel: string;
      reply: string;
      toolNote: string;
    };
    debugMode: {
      title: string;
      blocks: ShowcaseBlock[];
    };
    limits?: {
      title: string;
      blocks: ShowcaseBlock[];
    };
    escalation?: {
      title: string;
      blocks: ShowcaseBlock[];
    };
    // Guardrails at Work: real exchanges, each a customer prompt and a caption;
    // the debug data for each case id lives in pages/showcase.tsx.
    guardrailExamples?: {
      title: string;
      intro: string;
      cases: Array<{ id: string; prompt: string; caption: string }>;
    };
  };
  behind: {
    title: string;
    purpose: {
      title: string;
      body: string;
      blocks: ShowcaseBlock[];   // paragraphs and lists (the design principles)
    };
    // Optional sections rendered as paragraphs and lists: product decisions (after Purpose),
    // what would be measured in production and what's next (after the milestones).
    decisions?: { title: string; blocks: ShowcaseBlock[] };
    measure?: { title: string; blocks: ShowcaseBlock[] };
    next?: { title: string; blocks: ShowcaseBlock[] };
    architecture: {
      title: string;
      rows: Array<{ layer: string; tech: string }>;
    };
    justification: {
      title: string;
      retrievalTitle: string;
      paragraphs: string[];
    };
    build: {
      title: string;
      intro: string;
      milestones: ShowcaseMilestone[];
    };
  };
  cta: {
    title: string;
    body: string;
    tryDemo: string;
    viewSource: string;
  };
};

type MarkdownSection = {
  id: string;
  title: string;
  body: string;
};

function parseFrontmatter(raw: string): {
  metadata: Record<string, string>;
  markdown: string;
} {
  const normalized = raw.replace(/\r\n/g, "\n");
  if (!normalized.startsWith("---\n")) {
    throw new Error("Showcase Markdown must begin with frontmatter");
  }

  const closingMarker = normalized.indexOf("\n---\n", 4);
  if (closingMarker === -1) {
    throw new Error("Showcase Markdown frontmatter is not closed");
  }

  const metadata = Object.fromEntries(
    normalized
      .slice(4, closingMarker)
      .split("\n")
      .filter(Boolean)
      .map((line) => {
        const separator = line.indexOf(":");
        if (separator === -1) {
          throw new Error(`Invalid showcase frontmatter line: ${line}`);
        }
        return [
          line.slice(0, separator).trim(),
          line.slice(separator + 1).trim(),
        ];
      }),
  );

  return {
    metadata,
    markdown: normalized.slice(closingMarker + 5).trim(),
  };
}

function requiredMetadata(
  metadata: Record<string, string>,
  key: string,
): string {
  const value = metadata[key]?.trim();
  if (!value) {
    throw new Error(`Missing showcase frontmatter value: ${key}`);
  }
  return value;
}

function extractSection(
  source: string,
  id: string,
  level: number,
): MarkdownSection {
  const hashes = "#".repeat(level);
  const heading = new RegExp(
    `^${hashes}\\s+(.+?)\\s+\\{#${id}\\}\\s*$`,
    "m",
  ).exec(source);

  if (!heading || heading.index === undefined) {
    throw new Error(`Missing level ${level} showcase section: ${id}`);
  }

  const bodyStart = heading.index + heading[0].length;
  const remaining = source.slice(bodyStart);
  const nextHeading = new RegExp(`^#{1,${level}}\\s+`, "m").exec(remaining);
  const bodyEnd = nextHeading?.index ?? remaining.length;

  return {
    id,
    title: heading[1].trim(),
    body: remaining.slice(0, bodyEnd).trim(),
  };
}

function extractSectionsAtLevel(
  source: string,
  level: number,
): MarkdownSection[] {
  const hashes = "#".repeat(level);
  const headingPattern = new RegExp(
    `^${hashes}\\s+(.+?)\\s+\\{#([a-z0-9-]+)\\}\\s*$`,
    "gm",
  );
  const matches = [...source.matchAll(headingPattern)];

  return matches.map((match, index) => {
    const bodyStart = (match.index ?? 0) + match[0].length;
    const nextMatch = matches[index + 1];
    const bodyEnd = nextMatch?.index ?? source.length;

    return {
      id: match[2],
      title: match[1].trim(),
      body: source.slice(bodyStart, bodyEnd).trim(),
    };
  });
}

function contentBeforeHeading(source: string, level: number): string {
  const nextHeading = new RegExp(`^${"#".repeat(level)}\\s+`, "m").exec(source);
  return source.slice(0, nextHeading?.index ?? source.length).trim();
}

function parseBlocks(source: string): ShowcaseBlock[] {
  const blocks: ShowcaseBlock[] = [];
  for (const chunk of source.split(/\n\s*\n/)) {
    const lines = chunk.split("\n").map((line) => line.trim()).filter(Boolean);
    if (lines.length === 0 || lines[0].startsWith("#")) continue;
    if (lines.every((line) => /^[-*]\s+/.test(line))) {
      blocks.push({ type: "ul", items: lines.map((line) => line.replace(/^[-*]\s+/, "")) });
    } else {
      blocks.push({ type: "p", text: lines.map((line) => line.replace(/^>\s?/, "")).join(" ") });
    }
  }
  return blocks;
}

function optionalSection(source: string, id: string, level: number): MarkdownSection | undefined {
  try {
    return extractSection(source, id, level);
  } catch {
    return undefined;
  }
}

function parseParagraphs(source: string): string[] {
  return source
    .split(/\n\s*\n/)
    .map((paragraph) =>
      paragraph
        .split("\n")
        .map((line) => line.trim().replace(/^>\s?/, ""))
        .join(" ")
        .trim(),
    )
    .filter((paragraph) => paragraph && !paragraph.startsWith("#"));
}

function firstParagraph(source: string, label: string): string {
  const paragraph = parseParagraphs(source)[0];
  if (!paragraph) {
    throw new Error(`Missing showcase paragraph: ${label}`);
  }
  return paragraph;
}

function parseList(source: string, label: string): string[] {
  const items = source
    .split("\n")
    .map((line) => /^\s*[-*]\s+(.+?)\s*$/.exec(line)?.[1])
    .filter((item): item is string => Boolean(item));

  if (items.length === 0) {
    throw new Error(`Missing showcase list: ${label}`);
  }
  return items;
}

function parseTable(source: string): Array<{ layer: string; tech: string }> {
  const rows = source
    .split("\n")
    .filter((line) => line.trim().startsWith("|"))
    .map((line) =>
      line
        .trim()
        .replace(/^\||\|$/g, "")
        .split("|")
        .map((cell) => cell.trim()),
    )
    .filter(
      (cells) =>
        cells.length >= 2 && !cells.every((cell) => /^:?-{3,}:?$/.test(cell)),
    );

  const dataRows = rows.slice(1).map(([layer, tech]) => ({ layer, tech }));
  if (
    dataRows.length === 0 ||
    dataRows.some(({ layer, tech }) => !layer || !tech)
  ) {
    throw new Error("Showcase technical stack table is empty or invalid");
  }
  return dataRows;
}

function parseShowcase(raw: string): ShowcaseContent {
  const { metadata, markdown } = parseFrontmatter(raw);
  const titleMatch = /^#\s+(.+?)\s*$/m.exec(markdown);
  if (!titleMatch || titleMatch.index === undefined) {
    throw new Error("Showcase Markdown requires a level 1 title");
  }

  const afterTitle = markdown.slice(titleMatch.index + titleMatch[0].length);
  const brief = extractSection(markdown, "brief", 2);
  const product = extractSection(markdown, "product", 2);
  const behind = extractSection(markdown, "behind", 2);
  const cta = extractSection(markdown, "cta", 2);

  const scope = extractSection(product.body, "scope", 3);
  const canDo = extractSection(scope.body, "can-do", 4);
  const cannotDo = extractSection(scope.body, "cannot-do", 4);
  const debugMode = extractSection(product.body, "debug-mode", 3);
  const limits = optionalSection(product.body, "limits", 3);
  const escalation = optionalSection(product.body, "escalation", 3);
  const guardrailExamples = optionalSection(product.body, "guardrail-examples", 3);
  const example = extractSection(product.body, "example", 3);
  const customerPrompt = extractSection(example.body, "customer-prompt", 4);
  const exampleReply = extractSection(example.body, "reply", 4);
  const toolResponse = extractSection(example.body, "tool-response", 4);

  const purpose = extractSection(behind.body, "purpose", 3);
  const decisions = optionalSection(behind.body, "decisions", 3);
  const measure = optionalSection(behind.body, "measure", 3);
  const next = optionalSection(behind.body, "next", 3);
  const architecture = extractSection(behind.body, "architecture", 3);
  const justification = extractSection(behind.body, "justification", 3);
  const retrieval = extractSection(justification.body, "retrieval", 4);
  const build = extractSection(behind.body, "build", 3);
  const milestones = extractSectionsAtLevel(build.body, 4)
    .filter(({ id }) => id.startsWith("milestone-"))
    .map((milestone) => ({
      title: milestone.title,
      brief: firstParagraph(milestone.body, `${milestone.id} brief`),
      delivered: parseList(milestone.body, `${milestone.id} delivered items`),
    }));

  if (milestones.length === 0) {
    throw new Error("Showcase Markdown requires at least one milestone");
  }

  return {
    eyebrow: requiredMetadata(metadata, "eyebrow"),
    title: titleMatch[1].trim(),
    intro: firstParagraph(contentBeforeHeading(afterTitle, 2), "introduction"),
    brief: {
      title: brief.title,
      paragraphs: parseParagraphs(brief.body),
    },
    product: {
      title: product.title,
      intro: firstParagraph(
        contentBeforeHeading(product.body, 3),
        "product introduction",
      ),
      scope: {
        title: scope.title,
        intro: firstParagraph(
          contentBeforeHeading(scope.body, 4),
          "scope introduction",
        ),
        canDoTitle: canDo.title,
        canDo: parseList(canDo.body, "can do"),
        cannotDoTitle: cannotDo.title,
        cannotDo: parseList(cannotDo.body, "cannot do"),
      },
      debugMode: {
        title: debugMode.title,
        blocks: parseBlocks(debugMode.body),
      },
      limits: limits ? { title: limits.title, blocks: parseBlocks(limits.body) } : undefined,
      escalation: escalation ? { title: escalation.title, blocks: parseBlocks(escalation.body) } : undefined,
      guardrailExamples: guardrailExamples
        ? {
            title: guardrailExamples.title,
            intro: firstParagraph(contentBeforeHeading(guardrailExamples.body, 4), "guardrail examples introduction"),
            cases: extractSectionsAtLevel(guardrailExamples.body, 4).map((c) => ({
              id: c.id,
              prompt: c.title.replace(/^[“«"]\s*|\s*[”»"]$/g, ""),
              caption: firstParagraph(c.body, `${c.id} caption`),
            })),
          }
        : undefined,
      example: {
        title: example.title,
        intro: firstParagraph(
          contentBeforeHeading(example.body, 4),
          "example introduction",
        ),
        customerLabel: customerPrompt.title,
        prompt: firstParagraph(customerPrompt.body, "customer prompt"),
        replyLabel: exampleReply.title,
        reply: firstParagraph(exampleReply.body, "concierge reply"),
        toolNote: firstParagraph(toolResponse.body, "tool trace note"),
      },
    },
    behind: {
      title: behind.title,
      purpose: {
        title: purpose.title,
        body: firstParagraph(purpose.body, "purpose"),
        blocks: parseBlocks(purpose.body),
      },
      decisions: decisions ? { title: decisions.title, blocks: parseBlocks(decisions.body) } : undefined,
      measure: measure ? { title: measure.title, blocks: parseBlocks(measure.body) } : undefined,
      next: next ? { title: next.title, blocks: parseBlocks(next.body) } : undefined,
      architecture: {
        title: architecture.title,
        rows: parseTable(architecture.body),
      },
      justification: {
        title: justification.title,
        retrievalTitle: retrieval.title,
        paragraphs: parseParagraphs(retrieval.body),
      },
      build: {
        title: build.title,
        intro: firstParagraph(
          contentBeforeHeading(build.body, 4),
          "build introduction",
        ),
        milestones,
      },
    },
    cta: {
      title: cta.title,
      body: firstParagraph(cta.body, "call to action"),
      tryDemo: requiredMetadata(metadata, "tryDemo"),
      viewSource: requiredMetadata(metadata, "viewSource"),
    },
  };
}

const SHOWCASE_CONTENT: Record<Lang, ShowcaseContent> = {
  en: parseShowcase(showcaseEn),
  fr: parseShowcase(showcaseFr),
};

export function getShowcaseContent(lang: Lang): ShowcaseContent {
  return SHOWCASE_CONTENT[lang];
}
