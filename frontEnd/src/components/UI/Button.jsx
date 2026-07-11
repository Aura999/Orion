import { motion } from 'framer-motion'

function Button({ children, className = '', type = 'button', ...props }) {
  return (
    <motion.button
      type={type}
      className={`rounded-lg border border-app-border bg-app-hover px-3 py-2 text-xs text-app-muted transition hover:text-app-text ${className}`}
      whileTap={{ scale: 0.96 }}
      {...props}
    >
      {children}
    </motion.button>
  )
}

export default Button
