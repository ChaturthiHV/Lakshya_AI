import Badge from '../ui/Badge'
import Icon from '../ui/Icons'

export default function ProjectCard({ project }) {
  return (
    <article className="flex h-full flex-col rounded-2xl border border-brand-100 bg-white p-4 shadow-soft">
      <div className="flex flex-wrap gap-1.5">
        <Badge tone="navy">{project.project_type}</Badge>
        {project.difficulty_level && <Badge tone="amber">{project.difficulty_level}</Badge>}
        {project.min_semester != null && <Badge>Sem {project.min_semester}+</Badge>}
      </div>
      <h3 className="mt-2 text-[14.5px] font-semibold text-navy">{project.title}</h3>
      <p className="mt-1 text-[12.5px] leading-relaxed text-ink/70">{project.description}</p>
      {project.skills?.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {project.skills.map((s) => (
            <Badge key={s.skill_id || s} tone="green">
              {s.name || s}
            </Badge>
          ))}
        </div>
      )}
      {project.reason && <p className="mt-3 text-[11.5px] italic text-ink/60">{project.reason}</p>}
      <div className="mt-auto flex items-center justify-between pt-4 text-[11px] text-ink/50">
        <span>{project.licence ? `Licence: ${project.licence}` : ''}</span>
        {project.repo_url && (
          <a
            href={project.repo_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 text-[12.5px] font-semibold text-brand-600 hover:underline"
          >
            Repository <Icon name="external" className="h-3.5 w-3.5" />
          </a>
        )}
      </div>
    </article>
  )
}
