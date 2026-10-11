const Page = ({ title, children }) => <article className="max-w-3xl mx-auto px-4 py-12"><h1 className="text-3xl lg:text-4xl mb-2">{title}</h1>
  <p className="text-sm bg-warn-bg text-warn rounded-ctl p-3 mb-6">Draft written for a student project. Have it reviewed before a public launch.</p><div className="space-y-4 text-ink-soft leading-7">{children}</div></article>
export const Terms = () => <Page title="Terms of use">
  <p>Lakshya AI is a study-planning tool for engineering students. It suggests a schedule from the subjects, dates and skills you enter. It does not guarantee exam results or job offers.</p>
  <p>You are responsible for the accuracy of what you enter and for keeping your password safe. Do not share your account.</p>
  <p>Learning links and subject lists come from public sources and may change. Check official VTU documents for your batch.</p>
  <p>This is early software. Features can change or stop working, and the service is provided as it is.</p></Page>
export const Privacy = () => <Page title="Privacy policy">
  <p><b className="text-ink">What we store.</b> Your name, email and a hashed password. Your plan data: chosen subjects, difficulty, exam dates, attendance numbers, task status and chosen skills. We never store your password in readable form.</p>
  <p><b className="text-ink">Optional AI help.</b> Copilot can use Gemini only if you tick the consent box on that page. It then receives your task titles and progress. It never receives your name, email or USN. Free-tier AI providers may use submitted content to improve their products. Leave the box unticked to keep everything on our server. The planner works the same either way.</p>
  <p><b className="text-ink">Google sign-in.</b> If you continue with Google, we receive your name and verified email address from Google. Nothing else.</p>
  <p><b className="text-ink">Your choices.</b> Account deletion and data export are not built yet. Until they are, ask the project team to remove your data.</p></Page>
