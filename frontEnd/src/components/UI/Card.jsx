import { motion } from 'framer-motion'

function Card({ children }) {
  return (
    <motion.div
      className="rounded-lg border border-app-border bg-app-hover p-4 text-left shadow-soft transition hover:border-app-accent/40"
      whileHover={{ y: -2 }}
      transition={{ type: 'spring', stiffness: 200, damping: 18 }}
    >
      {children}
    </motion.div>
  )
}

export default Card
