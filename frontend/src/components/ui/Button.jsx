import { Link } from 'react-router-dom'

const VARIANTS = {
  primary: 'bg-brand text-white shadow-soft hover:bg-brand-600',
  outline: 'border-2 border-navy text-navy hover:bg-navy hover:text-white',
  ghost: 'text-navy hover:bg-brand-50',
  danger: 'bg-red-600 text-white hover:bg-red-700',
}
const SIZES = { sm: 'px-4 py-1.5 text-[12px]', md: 'px-6 py-2.5 text-[13px]' }

export default function Button({ variant = 'primary', size = 'md', to, className = '', ...props }) {
  const cls = `inline-flex items-center justify-center gap-2 rounded-full font-semibold transition disabled:cursor-not-allowed disabled:opacity-60 ${VARIANTS[variant]} ${SIZES[size]} ${className}`
  if (to) return <Link to={to} className={cls} {...props} />
  return <button type="button" className={cls} {...props} />
}
