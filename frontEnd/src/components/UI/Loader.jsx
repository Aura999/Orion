function Loader() {
  return (
    <div className="flex items-center gap-1">
      <span className="h-2 w-2 animate-bounce rounded-full bg-app-accent" />
      <span className="h-2 w-2 animate-bounce rounded-full bg-app-accent" style={{ animationDelay: '120ms' }} />
      <span className="h-2 w-2 animate-bounce rounded-full bg-app-accent" style={{ animationDelay: '240ms' }} />
    </div>
  )
}

export default Loader
