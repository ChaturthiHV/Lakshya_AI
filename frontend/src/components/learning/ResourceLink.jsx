import Badge from '../ui/Badge'
import Icon from '../ui/Icons'

export default function ResourceLink({ link }) {
  return (
    <li className="flex items-start justify-between gap-3 rounded-xl border border-slate-100 bg-white px-4 py-3">
      <div className="min-w-0">
        <a
          href={link.url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 text-[13.5px] font-semibold text-navy hover:text-brand"
        >
          {link.title} <Icon name="external" className="h-3.5 w-3.5" />
        </a>
        <p className="mt-0.5 text-[11.5px] text-ink/60">
          {[link.provider_or_channel, link.language, link.duration_min != null && `${link.duration_min} min`]
            .filter(Boolean)
            .join(' · ')}
        </p>
      </div>
      <div className="flex shrink-0 flex-wrap justify-end gap-1.5">
        {link.official && <Badge tone="navy">Official VTU</Badge>}
        {link.link_type && <Badge tone="blue">{link.link_type}</Badge>}
        {link.level && <Badge tone="green">{link.level}</Badge>}
      </div>
    </li>
  )
}
