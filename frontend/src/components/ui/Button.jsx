import { Link } from 'react-router-dom'

const VARIANTS = {
  primary: 'bg-lk-btn text-white shadow-soft hover:bg-lk-deep active:scale-[.98]',
  outline: 'border-2 border-lk-btn text-lk-btn hover:bg-lk-btn hover:text-white',
  ghost: 'text-lk-btn hover:bg-brand-50',
  danger: 'bg-red-600 text-white hover:bg-red-700',
}
const SIZES = { sm: 'px-4 py-1.5 text-[12px]', md: 'px-6 py-2.5 text-[13px]' }

export default function Button({ variant = 'primary', size = 'md', to, className = '', ...props }) {
  const cls = `inline-flex items-center justify-center gap-2 rounded-full font-semibold transition duration-200 disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:translate-y-0 ${VARIANTS[variant]} ${SIZES[size]} ${className}`
  if (to) return <Link to={to} className={cls} {...props} />
  return <button type="button" className={cls} {...props} />
}
