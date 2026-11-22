import { Link } from 'react-router-dom'

// Slim footer for the signed-in app. Sits at the bottom of the page, below the content.
export default function AppFooter() {
  return (
    <footer className="mt-auto border-t border-brand-100 bg-white font-ui">
      <div className="mx-auto flex max-w-[1100px] flex-col items-center justify-between gap-2 px-4 py-4 text-[12px] text-ink/60 sm:flex-row md:px-8">
        <p>© {new Date().getFullYear()} Lakshya. All rights reserved.</p>
        <nav aria-label="Footer" className="flex items-center gap-5">
          <Link to="/" className="hover:text-brand">
            Home
          </Link>
          <Link to="/app/profile" className="hover:text-brand">
            Profile
          </Link>
        </nav>
      </div>
    </footer>
  )
}
