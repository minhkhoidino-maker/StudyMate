import {
  Columns2,
  FileText,
  HelpCircle,
  Image,
  Layers,
  Link2,
  Video,
  type LucideIcon,
} from 'lucide-react'

import type { Model } from '../../api/client'

export type Format = Model<'AssetFormat'>

/** Colour and icon of each asset format (prototype FORMAT_META, as tokens). */
export const FORMATS: Record<
  Format,
  { icon: LucideIcon; color: string; bg: string; border: string }
> = {
  text: {
    icon: FileText,
    color: 'var(--sm-accent)',
    bg: 'var(--sm-accent-soft)',
    border: 'var(--sm-accent-line)',
  },
  quiz: {
    icon: HelpCircle,
    color: 'var(--sm-warn)',
    bg: 'var(--sm-warn-soft)',
    border: 'var(--sm-warn)',
  },
  comparison: {
    icon: Columns2,
    color: 'var(--sm-ok)',
    bg: 'var(--sm-ok-soft)',
    border: 'var(--sm-ok)',
  },
  flashcard: {
    icon: Layers,
    color: 'var(--sm-accent-strong)',
    bg: 'var(--sm-accent-soft)',
    border: 'var(--sm-accent-line)',
  },
  image: {
    icon: Image,
    color: 'var(--sm-ink-2)',
    bg: 'var(--sm-surface-3)',
    border: 'var(--sm-line)',
  },
  video: { icon: Video, color: 'var(--sm-bad)', bg: 'var(--sm-bad-soft)', border: 'var(--sm-bad)' },
  links: {
    icon: Link2,
    color: 'var(--sm-ink)',
    bg: 'var(--sm-surface-3)',
    border: 'var(--sm-line)',
  },
}

export const FORMAT_ORDER: Format[] = [
  'text',
  'quiz',
  'comparison',
  'flashcard',
  'image',
  'video',
  'links',
]

/** Empty content of a new asset of each format. */
export function emptyContent(format: Format): Model<'AssetCreate'>['content'] {
  switch (format) {
    case 'text':
      return { format, markdown: '' }
    case 'quiz':
      return { format, items: [{ question: '', answer: '', answer_hidden: true }] }
    case 'comparison':
      return {
        format,
        panels: [
          { title: 'A', image_file_id: null, details: [] },
          { title: 'B', image_file_id: null, details: [] },
        ],
        reference_panel: 0,
      }
    case 'flashcard':
      return { format, cards: [{ front: '', back: '' }] }
    case 'image':
      return {
        format,
        file_id: null,
        ocr_text: '',
        diagram_lines: [],
        image_type: null,
        read_by: null,
        read_confidence: null,
        unreadable: false,
      }
    case 'video':
      return { format, file_id: null, url: '', duration_s: null }
    case 'links':
      return { format, links: [] }
  }
}
